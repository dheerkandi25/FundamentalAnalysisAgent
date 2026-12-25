"""Natural-language company discovery with grounded evidence and bounded child research."""

from dataclasses import asdict
import json
import re
from urllib.parse import urlparse

from .agents.runtime import ADKRuntime
from .budget import Budget, BudgetExceeded
from .companies import requested_company
from .errors import public_error
from .models import DiscoveryRequest, ResearchRequest, utc_now
from .providers.sec import DIRECTORY_URL, SECProvider
from .workflow import Workflow


def grounding_evidence(search: dict) -> tuple[list[dict], list[dict]]:
    """Only expose model text segments linked by provider metadata to actual web sources."""
    if search.get('annotations'):
        return openrouter_evidence(search)
    metadata = search.get('grounding', {})
    sources = []
    chunks = metadata.get('grounding_chunks', [])
    for index, chunk in enumerate(chunks):
        web = chunk.get('web', {})
        url = web.get('uri', '')
        parsed = urlparse(url)
        if parsed.scheme == 'https' and parsed.hostname and not parsed.username and not parsed.password:
            sources.append({'id': f'web:{index}', 'title': web.get('title', parsed.hostname), 'url': url})
    valid = {item['id'] for item in sources}
    evidence = []
    for support in metadata.get('grounding_supports', [])[:80]:
        segment = support.get('segment', {})
        text = segment.get('text', '').strip()
        if not text:
            start, end = segment.get('start_index', 0), segment.get('end_index', 0)
            if isinstance(start, int) and isinstance(end, int) and 0 <= start < end <= len(search.get('text', '')):
                text = search['text'][start:end]
        ids = [f'web:{i}' for i in support.get('grounding_chunk_indices', []) if f'web:{i}' in valid]
        if text and ids:
            evidence.append({'id': f'discovery:{len(evidence) + 1}', 'text': text[:2400], 'source_ids': ids})
    if not evidence:
        raise ValueError('Discovery returned no source-linked search evidence. No memory-only shortlist will be created. Check web-search access or try a more specific description.')
    return sources, evidence


def openrouter_evidence(search):
    sources, evidence, urls = [], [], {}
    text = search.get('text', '')
    for annotation in search.get('annotations', [])[:80]:
        if annotation.get('type') != 'url_citation':
            continue
        citation = annotation.get('url_citation') or {}
        url = citation.get('url', '')
        if not isinstance(url, str):
            continue
        parsed = urlparse(url)
        if parsed.scheme != 'https' or not parsed.hostname or parsed.username or parsed.password:
            continue
        content = citation.get('content', '')
        if not isinstance(content, str) or not content.strip():
            start, end = citation.get('start_index'), citation.get('end_index')
            if not isinstance(start, int) or not isinstance(end, int) or not 0 <= start < end <= len(text):
                continue
            content = text[start:end]
            if content.strip() in (url, f'({url})'):
                continue
        if url not in urls:
            source_id = f'web:{len(sources)}'
            urls[url] = source_id
            sources.append({'id': source_id, 'title': citation.get('title') or parsed.hostname, 'url': url})
        evidence.append({'id': f'discovery:{len(evidence) + 1}', 'text': content.strip()[:2400],
            'source_ids': [urls[url]], 'provenance': f'{search.get("provider", "openrouter")} provider citation or executed search result; excerpt when provided, otherwise cited response span'})
    if not evidence:
        raise ValueError('Discovery returned no source-linked search evidence with usable provider citation content. No memory-only shortlist will be created.')
    return sources, evidence


def verify_candidates(selection, evidence, sources, directory, limit):
    """Verify identities and citation presence; business fit remains an underwriting hypothesis."""
    evidence_by_id = {item['id']: item for item in evidence}
    source_by_id = {item['id']: item for item in sources}
    by_ticker = {item['ticker'].upper(): item for item in directory.values()}
    legal_words = {'inc', 'incorporated', 'corp', 'corporation', 'co', 'company', 'limited', 'ltd', 'plc', 'the'}
    def company_key(name):
        return ' '.join(word for word in re.findall(r'[a-z0-9]+', name.lower()) if word not in legal_words)
    by_name = {}
    for item in directory.values():
        by_name.setdefault(company_key(item['title']), []).append(item)
    accepted, excluded, seen = [], [], set()
    for candidate in selection['candidates']:
        ticker = candidate['ticker'].strip().upper()
        reason = None
        ids = candidate['evidence_ids']
        entry = by_ticker.get(ticker)
        resolved_from_name = False
        if not ticker and candidate.get('company') and ids and all(eid in evidence_by_id for eid in ids):
            matches = by_name.get(company_key(candidate['company']), [])
            cited_ciks = set()
            for eid in ids:
                for sid in evidence_by_id[eid]['source_ids']:
                    source_url = urlparse(source_by_id[sid]['url'])
                    match = re.match(r'/Archives/edgar/data/(\d+)/', source_url.path)
                    if source_url.scheme == 'https' and source_url.hostname in ('sec.gov', 'www.sec.gov') and match:
                        cited_ciks.add(int(match[1]))
            if cited_ciks:
                matches = [item for item in matches if int(item['cik_str']) in cited_ciks]
            # Multiple share classes may belong to one issuer; never guess between issuers.
            if matches and len({str(item['cik_str']) for item in matches}) == 1:
                text = ' '.join(evidence_by_id[eid]['text'] for eid in ids)
                if int(matches[0]['cik_str']) in cited_ciks or company_key(candidate['company']) in company_key(text):
                    entry = sorted(matches, key=lambda item: (len(item['ticker']), item['ticker']))[0]
                    ticker = entry['ticker'].upper()
                    resolved_from_name = True
        if not re.fullmatch(r'[A-Z][A-Z0-9.-]{0,9}', ticker) or not entry:
            reason = 'Ticker is not present in the SEC company directory.'
        elif not ids or any(eid not in evidence_by_id for eid in ids):
            reason = 'Candidate cites missing or unknown grounded evidence.'
        elif str(entry['cik_str']) in seen:
            reason = 'Duplicate issuer/share class.'
        else:
            text = ' '.join(evidence_by_id[eid]['text'] + ' ' + ' '.join(source_by_id[sid]['title'] for sid in evidence_by_id[eid]['source_ids']) for eid in ids).lower()
            tokens = set(re.findall(r'[a-z]{4,}', entry['title'].lower())) - {'corporation', 'corp', 'incorporated', 'holdings', 'company', 'limited', 'class', 'common', 'stock'}
            if not re.search(r'\b' + re.escape(ticker.lower()) + r'\b', text) and not (tokens & set(re.findall(r'[a-z]{4,}', text))):
                reason = 'Cited grounded evidence does not identify the SEC issuer.'
        if reason:
            excluded.append({'ticker': ticker, 'reason': reason})
            continue
        seen.add(str(entry['cik_str']))
        accepted.append(candidate | {'ticker': ticker, 'company': entry['title'], 'cik': str(entry['cik_str']).zfill(10),
            'identity_verified': True, 'ticker_resolution': 'SEC directory exact company name' if resolved_from_name else 'SEC directory ticker',
            'fit_status': 'hypothesis_requires_fundamental_review'})
        if len(accepted) >= limit:
            break
    return accepted, excluded


class DiscoveryWorkflow:
    def __init__(self, settings, store):
        self.settings, self.store = settings, store

    def submit(self, request: DiscoveryRequest) -> str:
        if request.mode == 'live':
            self.settings.require_live()
        return self.store.create(asdict(request))

    def _select(self, request, model, budget, report, event):
        if request.mode == 'live':
            sec = SECProvider(self.settings, self.store, budget.checkpoint)
            directory = sec.fetch(DIRECTORY_URL)
            report['snapshots'] += sec.snapshots
            entry = requested_company(request.description, directory)
            if entry:
                ticker, company = entry['ticker'], entry['title']
                event('discovery_selector', f'Found {company} ({ticker}) in the SEC directory.')
                report['direct_match'] = True
                report['limitations'] = ['The SEC directory verifies identity only. The linked company report evaluates the business.']
                report['sources'] = [{'id': 'sec:directory', 'url': DIRECTORY_URL, 'title': 'SEC company directory'}]
                report['evidence'] = [{'id': 'identity:1', 'source_ids': ['sec:directory'],
                                       'text': f'{company} ({ticker}), CIK {entry["cik_str"]}'}]
                return directory, {'summary': f'Your request matched {company} ({ticker}).',
                    'criteria': [request.description], 'limitations': [],
                    'candidates': [{'ticker': ticker, 'company': company, 'reason': 'Requested company matched in the SEC directory.',
                                    'evidence_ids': ['identity:1'], 'unverified_criteria': []}]}
            if len(request.description) < 15:
                raise ValueError('No exact SEC match. Check the ticker or legal name, or describe the businesses in at least 15 characters.')
        else:
            directory = {'demo': {'ticker': 'ACME', 'title': 'ACME Precision Components (fictional)', 'cik_str': '0'}}
        event('discovery_search', 'Searching for businesses matching your description.' if request.mode == 'live' else 'Running the fixed fictional discovery demo. No live search is performed.')
        search = model.search_companies({'description': request.description, 'max_candidates': min(6, request.max_companies + 2), 'market': 'US public operating companies'})
        report['search_text'] = search['text']
        report['search_widget'] = search.get('grounding', {}).get('search_entry_point', {}).get('rendered_content', '')
        sources, evidence = grounding_evidence(search)
        report.update({'sources': sources, 'evidence': evidence})
        report['snapshots'].append(self.store.snapshot(json.dumps(search).encode(), 'discovery://grounded-search', 'application/json'))
        event('discovery_search', f'Found {len(evidence)} source-linked discovery passages.', {'source_count': len(sources)})
        return directory, model.select_companies({'description': request.description, 'max_candidates': request.max_companies,
                                                  'evidence': evidence[:40], 'sources': sources})

    def execute(self, run_id: str) -> dict:
        run = self.store.get(run_id)
        if run['status'] != 'queued':
            raise ValueError('Only queued discovery runs may execute.')
        request = DiscoveryRequest.parse(run['request'])
        budget = Budget(self.settings)
        model = ADKRuntime(request.mode, self.settings, budget)
        event = lambda agent, message, payload=None: self.store.event(run_id, agent, message, payload)
        report = {'kind': 'discovery', 'run_id': run_id, 'created_at': utc_now(), 'request': asdict(request),
            'provider': self.settings.provider if request.mode == 'live' else 'demo',
            'summary': '', 'criteria': [], 'candidates': [], 'excluded': [], 'sources': [], 'evidence': [],
            'children': [], 'snapshots': [], 'complete': False, 'usage': {},
            'limitations': ['Search yields a bounded shortlist, not an exhaustive market screen.',
                'Company matching is a hypothesis. Each report must verify the requested criteria from filings.',
                'Research-only reports need no share price and make no price-based investment conclusion.']}
        try:
            self.store.update(run_id, 'discovering', report)
            directory, selection = self._select(request, model, budget, report, event)
            report['selection'] = selection
            report.update({'summary': selection['summary'], 'criteria': selection['criteria']})
            report['limitations'] += selection['limitations']
            candidates, excluded = verify_candidates(selection, report['evidence'], report['sources'], directory, request.max_companies)
            report.update({'candidates': candidates, 'excluded': excluded})
            if not candidates:
                report['summary'] = 'No sourced candidates passed identity checks. Refine the description; no company reports were started.'
                report['usage'] = budget.usage()
                self.store.update(run_id, 'incomplete', report)
                event('discovery_selector', report['summary'])
                return self.store.get(run_id)
            event('discovery_selector', f'Verified {len(candidates)} candidate identities. Starting fundamental research.', {'tickers': [item['ticker'] for item in candidates]})
            self.store.update(run_id, 'researching', report)
            workflow = Workflow(self.settings, self.store)
            for candidate in candidates:
                budget.checkpoint()
                # One shared budget covers discovery and every child; limits are never reset per company.
                budget.check_capacity()
                child_input = {'ticker': candidate['ticker'], 'mode': request.mode, 'research_only': True,
                               'web_research': request.web_research, 'discovery_id': run_id}
                if not report.get('direct_match'):
                    child_input.update(mandate=request.description,
                        question=('Evaluate how this company matches the requested business characteristics. '
                            'Separate verified matches, mismatches and criteria that remain unknown. Discovery hypothesis: '
                            + candidate['reason'])[:2000])
                child_request = ResearchRequest.parse(child_input)
                child_id = workflow.submit(child_request)
                child_record = {'run_id': child_id, 'ticker': candidate['ticker'], 'company': candidate['company'], 'status': 'queued'}
                report['children'].append(child_record)
                self.store.update(run_id, 'researching', report)
                event('researcher', f'Researching {candidate["ticker"]} against your description.', {'child_id': child_id})
                child = workflow.execute(child_id, budget=budget)
                child_report = child['report'] or {}
                child_record.update({'status': child['status'], 'decision': child_report.get('decision', 'insufficient_evidence'),
                    'summary': child_report.get('client', {}).get('summary') or child_report.get('lead', {}).get('summary') or child.get('error') or 'Research did not finish.',
                    'latest_period': child_report.get('financials', {}).get('latest_period'),
                    'error': child.get('error')})
                self.store.update(run_id, 'researching', report)
            report['complete'] = bool(report['children']) and all(child['status'] == 'completed' for child in report['children'])
            report['usage'] = budget.usage() | {'model': model.name, 'provider': report['provider']}
            self.store.update(run_id, 'completed' if report['complete'] else 'incomplete', report)
            event('client', f'Company discovery finished. {sum(c["status"] == "completed" for c in report["children"])} of {len(candidates)} fundamental reports completed. Review each report for confirmed fit and remaining gaps.')
        except Exception as exc:
            error = public_error(exc, self.settings.api_key, self.settings.provider)
            report.update({'error': error, 'usage': budget.usage()})
            self.store.update(run_id, 'incomplete' if isinstance(exc, BudgetExceeded) else 'failed', report, error)
            event('orchestrator', error)
        return self.store.get(run_id)
