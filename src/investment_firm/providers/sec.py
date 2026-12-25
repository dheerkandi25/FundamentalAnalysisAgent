"""Bounded SEC ingestion, annual US-GAAP normalization, and passage retrieval."""

from datetime import date
from hashlib import sha256
from html.parser import HTMLParser
import json
import re
import threading
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen

from ..models import utc_now
from ..budget import BudgetExceeded
from .filings import ExhibitIndex, next_filing

TAGS = {
    'revenue': ['RevenueFromContractWithCustomerExcludingAssessedTax', 'Revenues', 'SalesRevenueNet'],
    'operating_income': ['OperatingIncomeLoss'],
    'net_income': ['NetIncomeLoss', 'ProfitLoss'],
    'operating_cash_flow': ['NetCashProvidedByUsedInOperatingActivities'],
    'capex': ['PaymentsToAcquirePropertyPlantAndEquipment', 'PaymentsToAcquireProductiveAssets'],
    'stock_compensation': ['ShareBasedCompensation'],
    'diluted_shares': ['WeightedAverageNumberOfDilutedSharesOutstanding'],
    'assets': ['Assets'],
    'equity': ['StockholdersEquity'],
    'cash': ['CashAndCashEquivalentsAtCarryingValue'],
    'long_term_debt': ['LongTermDebtNoncurrent', 'LongTermDebt'],
    'current_debt': ['LongTermDebtCurrent'],
}
INSTANT = {'assets', 'equity', 'cash', 'long_term_debt', 'current_debt'}
DIRECTORY_URL = 'https://www.sec.gov/files/company_tickers.json'
FILING_LIMITS = {'10-K': {'10-K': 2, '10-Q': 1, 'DEF 14A': 1}, '20-F': {'20-F': 2, '6-K': 1}}
_network_lock = threading.Lock()
_last_request = 0.0


class FilingText(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.skip = 0
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag in ('script', 'style', 'ix:header', 'ix:hidden'):
            self.skip += 1

    def handle_endtag(self, tag):
        if tag in ('script', 'style', 'ix:header', 'ix:hidden') and self.skip:
            self.skip -= 1

    def handle_data(self, data):
        if not self.skip:
            self.parts.append(data)

    def text(self):
        return re.sub(r'\s+', ' ', ' '.join(self.parts)).strip()


def normalize_facts(payload: dict, cik: str, cutoff: str, *, annual_form='10-K',
                    currency='USD') -> tuple[list[dict], list[str]]:
    """Choose annual periods, never sum YTD/quarterly values or invent missing tags."""
    gaap = payload.get('facts', {}).get('us-gaap', {})
    facts, warnings = [], []
    for metric, tags in TAGS.items():
        candidates = {}
        unit = 'shares' if metric == 'diluted_shares' else currency
        for priority, tag in enumerate(tags):
            for row in gaap.get(tag, {}).get('units', {}).get(unit, []):
                if row.get('form') not in (annual_form, annual_form + '/A') or row.get('filed', '9999') > cutoff:
                    continue
                try:
                    end = date.fromisoformat(row['end'])
                    if end > date.fromisoformat(cutoff):
                        continue
                    if metric not in INSTANT:
                        duration = (end - date.fromisoformat(row['start'])).days
                        if not 330 <= duration <= 380:
                            continue
                    value = float(row['val'])
                    if not (-1e18 < value < 1e18):
                        continue
                except (ValueError, TypeError, KeyError):
                    continue
                candidate = row | {'tag': tag, 'priority': priority, 'value': value}
                current = candidates.get(row['end'])
                # Most recently filed disclosure first, then preferred tag on a tie.
                rank = (candidate['filed'], -priority, candidate.get('accn', ''))
                current_rank = (current['filed'], -current['priority'], current.get('accn', '')) if current else None
                # The broader productive-asset line is a fallback only, never an addend.
                if metric == 'capex' and current and priority > current['priority']:
                    continue
                if current and current['value'] != value and current['tag'] == tag:
                    warnings.append(f'{metric} {row["end"]}: differing disclosures; latest filed value selected. Inspect restatements.')
                if current is None or rank > current_rank:
                    candidates[row['end']] = candidate
        for end in sorted(candidates)[-7:]:
            item = candidates[end]
            accession = item.get('accn', '')
            facts.append({'id': f'fact:{metric}:{end}:{accession}', 'metric': metric,
                'value': item['value'], 'unit': unit, 'currency': None if unit == 'shares' else currency,
                'period_start': item.get('start'), 'period_end': end, 'tag': item['tag'],
                'filed': item['filed'], 'form': item['form'], 'accession': accession,
                'url': f'https://www.sec.gov/Archives/edgar/data/{int(cik)}/{accession.replace("-", "")}/{accession}-index.html',
                'scope': 'entity', 'normalization': 'latest-filed annual US-GAAP disclosure'})
    broad = [item['period_end'] for item in facts if item['tag'] == 'PaymentsToAcquireProductiveAssets']
    if broad:
        warnings.insert(0, 'Capex uses the broader productive-asset cash purchases line for ' +
                        ', '.join(broad) + '. This may include intangibles and affects free cash flow and valuation.')
    return facts, list(dict.fromkeys(warnings))[:30]


def annual_statements(payload, cik, cutoff, recent):
    """Select one filing family and reporting currency before computing any ratios."""
    filings = [(filed, form) for filed, form in zip(recent.get('filingDate', []), recent.get('form', []))
               if form in FILING_LIMITS and filed <= cutoff]
    if not filings:
        raise ValueError('No 10-K or 20-F annual report found in recent SEC filings.')
    annual_form = max(filings)[1]
    if annual_form == '10-K':
        facts, warnings = normalize_facts(payload, cik, cutoff)
        if not any(f['currency'] for f in facts):
            raise ValueError('No supported annual USD US-GAAP figures found in the 10-K filings.')
        return annual_form, 'USD', facts, warnings

    # A 20-F may use US GAAP or IFRS. Use only US-GAAP facts and require
    # an unambiguous denomination for the most recent annual revenue.
    series = []
    for currency in ('EUR', 'GBP', 'USD'):
        facts, warnings = normalize_facts(payload, cik, cutoff, annual_form=annual_form, currency=currency)
        latest = max(((f['period_end'], f['filed']) for f in facts if f['metric'] == 'revenue'), default=None)
        if latest:
            series.append((latest, currency, facts, warnings))
    if not series:
        raise ValueError('No annual US-GAAP revenue in EUR, GBP or USD found in the 20-F filings. IFRS-only filings are unsupported.')
    series.sort(key=lambda item: item[0], reverse=True)
    if len(series) > 1 and series[0][0] == series[1][0]:
        raise ValueError('The latest 20-F has revenue in multiple currencies. The reporting currency is ambiguous.')
    _, currency, facts, warnings = series[0]
    return annual_form, currency, facts, warnings


class SECProvider:
    def __init__(self, settings, store, checkpoint=lambda: None):
        self.settings, self.store, self.checkpoint = settings, store, checkpoint
        self.snapshots = []
        self.recent = {}
        self.visited = set()
        self.deferred = []
        self.cached = {}

    def fetch(self, url: str, as_json: bool = True):
        global _last_request
        parsed = urlparse(url)
        if parsed.scheme != 'https' or parsed.hostname not in ('www.sec.gov', 'data.sec.gov'):
            raise ValueError('SEC connector only accepts official SEC HTTPS endpoints.')
        if not as_json and url in self.cached:
            self.checkpoint()
            snap = self.cached[url]
            digest = snap['sha256']
            if re.fullmatch('[0-9a-f]{64}', digest):
                try:
                    with (self.store.root / 'sources' / digest).open('rb') as handle:
                        raw = handle.read(32_000_001)
                    if len(raw) <= 32_000_000 and sha256(raw).hexdigest() == digest:
                        self.snapshots.append(snap | {'reused': True})
                        return raw.decode('utf-8', errors='replace')
                except OSError:
                    pass
        for attempt in range(3):
            self.checkpoint()
            with _network_lock:
                time.sleep(max(0, 0.25 - (time.monotonic() - _last_request)))
                _last_request = time.monotonic()
                try:
                    request = Request(url, headers={'User-Agent': self.settings.sec_user_agent,
                        'Accept': 'application/json' if as_json else 'text/html'})
                    with urlopen(request, timeout=30) as response:
                        if urlparse(response.url).hostname not in ('www.sec.gov', 'data.sec.gov'):
                            raise ValueError('Unexpected SEC redirect host.')
                        raw = response.read(32_000_001)
                        content_type = response.headers.get('Content-Type', '')
                    if len(raw) > 32_000_000:
                        # Narrative documents are optional. Required JSON fetches
                        # still propagate this error to the workflow.
                        raise RuntimeError('SEC document exceeds the 32 MB ingestion limit.')
                    self.snapshots.append(self.store.snapshot(raw, url, content_type))
                    return json.loads(raw) if as_json else raw.decode('utf-8', errors='replace')
                except HTTPError as exc:
                    if exc.code not in (429, 500, 502, 503, 504) or attempt == 2:
                        raise RuntimeError(f'SEC request failed (HTTP {exc.code}). Check SEC_USER_AGENT and access policy.') from None
                except (URLError, TimeoutError):
                    if attempt == 2:
                        raise RuntimeError('SEC connection failed after bounded retries.') from None
            time.sleep(2 ** attempt)

    def load(self, ticker: str, event) -> dict:
        event('researcher', 'Resolving ticker through the SEC company directory.')
        directory = self.fetch(DIRECTORY_URL)
        entry = next((row for row in directory.values() if row['ticker'].upper() == ticker), None)
        if not entry:
            raise ValueError(f'{ticker} was not found in the SEC directory. Try the SEC ticker spelling.')
        cik = str(entry['cik_str']).zfill(10)
        self.cached = self.store.filing_cache(ticker)
        submissions = self.fetch(f'https://data.sec.gov/submissions/CIK{cik}.json')
        payload = self.fetch(f'https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json')
        cutoff = utc_now()[:10]
        recent = submissions.get('filings', {}).get('recent', {})
        self.recent = recent
        annual_form, currency, facts, warnings = annual_statements(payload, cik, cutoff, recent)
        limits = FILING_LIMITS[annual_form]
        event('researcher', f'Found {len(facts)} annual US-GAAP facts from {annual_form} filings in {currency} and shares.')
        documents, counts = [], {}
        for i, form in enumerate(recent.get('form', [])):
            if counts.get(form, 0) >= limits.get(form, 0):
                continue
            if recent['filingDate'][i] > cutoff:
                continue
            accession = recent['accessionNumber'][i]
            primary = recent['primaryDocument'][i]
            if not re.fullmatch(r'[A-Za-z0-9._/-]+', primary) or '..' in primary:
                warnings.append('Skipped unsupported SEC primary document path.')
                continue
            url = f'https://www.sec.gov/Archives/edgar/data/{int(cik)}/{accession.replace("-", "")}/{primary}'
            counts[form] = counts.get(form, 0) + 1
            if form == 'DEF 14A' or (form == annual_form and any(doc['form'] == form for doc in documents)):
                self.deferred.append((form, recent['filingDate'][i], accession, url))
                continue
            self.read_document(documents, warnings, ticker, form, recent['filingDate'][i], accession, url, event)
        sic = str(submissions.get('sic', ''))
        unsupported = sic.startswith(('60', '61', '62', '63', '64', '65', '67'))
        if unsupported:
            warnings.append('Financial/real-estate SIC requires a specialist template; generic valuation disabled.')
        return {'ticker': ticker, 'company': submissions.get('name', entry['title']), 'cik': cik,
            'annual_form': annual_form, 'currency': currency,
            'sic': sic, 'sector_supported': not unsupported, 'as_of': utc_now(), 'demo': False,
            'facts': facts, 'documents': documents, 'warnings': warnings, 'snapshots': self.snapshots,
            'coverage': f'Annual {currency} US-GAAP facts from {annual_form}. Filing text when available: '
                        + ', '.join(f'up to {count} {form}' for form, count in limits.items())
                        + '. Prior annual reports and proxy statements are read on demand. Additional current reports and exhibits are narrative only. No currency conversion.'}

    def read_document(self, documents, warnings, ticker, form, filed, accession, url, event, exhibit=None):
        if any(doc['url'] == url for doc in documents):
            return
        label = f'{form} {exhibit}' if exhibit else form
        event('researcher', f'Reading {label} filed {filed}.')
        try:
            html = self.fetch(url, as_json=False)
        except BudgetExceeded:
            raise
        except (RuntimeError, ValueError, OSError) as exc:
            # Optional documents must not prevent analysis of available disclosures.
            reason = str(exc) if isinstance(exc, RuntimeError) else 'Source unavailable.'
            warning = f'Skipped {label} {accession}. {reason}'
            warnings.append(warning)
            event('researcher', warning)
            return
        parser = FilingText()
        parser.feed(html)
        text = parser.text()
        if not text or (exhibit and len(text) < 180):
            warnings.append(f'Insufficient readable text in {label} {accession}.')
            return
        digest = sha256(text.encode()).hexdigest()[:16]
        if any(doc['id'] == digest for doc in documents):
            return
        documents.append({'id': digest, 'title': f'{ticker} {label} {filed}',
            'form': form, 'accession': accession, 'exhibit': exhibit, 'filed': filed,
            'source_type': 'SEC exhibit' if exhibit else 'SEC filing', 'url': url, 'text': text})

    def expand(self, dossier, questions, event):
        """One additional current report per round, with up to three EX-99 documents."""
        topic = ' '.join(questions).lower()
        for pending in list(self.deferred):
            form, filed, accession, url = pending
            if form == 'DEF 14A':
                needed = re.search('governance|proxy|board|director|pay ratio|executive|voting|incentive|compensation', topic)
            else:
                needed = re.search('prior|previous|compar|historical|trend|year.over.year|20[0-9]{2}.+20[0-9]{2}', topic)
            if needed:
                self.deferred.remove(pending)
                self.read_document(dossier['documents'], dossier['warnings'], dossier['ticker'],
                                   form, filed, accession, url, event)
        choice = next_filing(self.recent, dossier, questions, self.visited)
        if not choice:
            return 'No further eligible current reports in recent submissions.'
        filed, accession, form, primary = choice
        self.visited.add(accession)
        directory = f'https://www.sec.gov/Archives/edgar/data/{int(dossier["cik"])}/{accession.replace("-", "")}/'
        args = (dossier['documents'], dossier['warnings'], dossier['ticker'], form, filed, accession)
        if re.fullmatch(r'[A-Za-z0-9._/-]+', primary) and '..' not in primary:
            self.read_document(*args, directory + primary, event)
        event('researcher', f'Checking {form} exhibits filed {filed}.')
        try:
            html = self.fetch(directory + accession + '-index.html', as_json=False)
        except BudgetExceeded:
            raise
        except (RuntimeError, ValueError, OSError):
            warning = f'Could not retrieve the exhibit index for {form} {accession}.'
            dossier['warnings'].append(warning)
            return warning
        index = ExhibitIndex(directory)
        index.feed(html)
        for url, kind in list(index.exhibits.items())[:3]:
            self.read_document(*args, url, event, kind)
        return f'{form} filed {filed} · {min(len(index.exhibits), 3)} HTML exhibits selected.'
