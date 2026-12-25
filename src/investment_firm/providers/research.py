"""Bounded company web evidence. Only the provider performs external searches."""

from hashlib import sha256
import json
import re
from urllib.parse import urlsplit

from ..budget import BudgetExceeded

# Map free-text questions to public topics. Never put raw mandates, follow-ups,
# model-written questions, or text from filings into a web search query.
TOPICS = (
    (r'export|tariff|sanction|trade restriction|geopolit', 'export controls trade restrictions government filings industry impact'),
    (r'euv|high.?.?na|lithography', 'EUV High NA lithography demand orders forecast investor presentation'),
    (r'supplier|supply.chain|manufacturing capacity', 'key suppliers manufacturing capacity supply chain dependency'),
    (r'call transcript|earnings call|management commentary', 'latest quarterly earnings call transcript management Q&A'),
    (r'segment|business unit|geographic|by region', 'segment sales by market geography guidance investor presentation'),
    (r'pricing|contract|renewal|retention|churn', 'pricing contract renewals retention rates customer disclosures'),
    (r'product|pipeline|patent|research and development|innovation', 'product pipeline launches patents R&D investor day'),
    (r'buyback|repurchas|dividend|capital allocation', 'share repurchases dividends capital allocation board authorization'),
    (r'merger|acquisition|divest|takeover', 'acquisition divestiture terms regulatory filing investor relations'),
    (r'margin|unit cost|profitability', 'margin changes operating costs earnings call gross margin drivers'),
    (r'litigation|lawsuit|antitrust|regulat|investigation', 'regulator decision litigation enforcement order court filing'),
    (r'news|announcement|press release|recent events', 'latest dated news releases investor relations material events'),
    (r'discount rate|cost of capital|risk.free|interest rate', 'cost of capital borrowing rates credit research debt yields'),
    (r'risk factor|material risk', 'annual report risk factors principal risks disclosures'),
    (r'capex|capital expenditure|maintenance|reinvestment', 'capital expenditures maintenance expansion investor day'),
    (r'debt|maturit|covenant|refinanc|liquidity', 'debt maturities refinancing credit facilities'),
    (r'peer|compet|moat|market share|pricing power', 'competitors market share industry research'),
    (r'customer|concentrat|backlog|order book', 'customer concentration orders backlog investor presentation'),
    (r'export|tariff|regulat|antitrust|litigation', 'regulatory risks export restrictions government publication'),
    (r'governance|executive|compensation|incentive|dilution', 'executive incentives equity awards proxy statement'),
    (r'cash flow|cash conversion|receivables|inventory', 'working capital cash conversion earnings call'),
    (r'growth|forecast|outlook|guidance|demand', 'long term growth outlook management targets investor day'),
)
DEFAULT_TOPIC = 'latest earnings call transcript investor relations guidance and outlook'


def public_terms(dossier, questions):
    """Choose up to three product or market names already repeated in an SEC document."""
    wanted = set(re.findall(r'\b(?:ai|[a-z][a-z0-9]{2,23})\b', ' '.join(questions).lower()))
    wanted -= set(re.findall(r'\w+', (dossier['company'] + ' ' + dossier['ticker']).lower()))
    wanted -= set('what which where when who how does are can could provide check please latest annual '
                  'research risk market fiscal company growth management current reported demand years '
                  'the and our for that new with outlook customer revenue sales financial results '
                  'other related earnings operations operating debt cash capital income percentage risk risks '
                  'maturities long term material guidance customer customers market expenses year total'.split())
    result = []
    for document in dossier.get('documents', []):
        if document.get('source_type') == 'Web excerpt' or not document.get('form'):
            continue
        # Select from public capitalized terms only. No client text is interpolated.
        counts = {}
        for word in re.findall(r'\b(?:AI|[A-Z][a-zA-Z0-9]{2,23})\b', document['text']):
            if word.lower() in wanted:
                counts[word] = counts.get(word, 0) + 1
                if counts[word] == 2 and word.lower() not in {s.lower() for s in result}:
                    result.append(word)
                    if len(result) == 3:
                        return result
    return result


def public_query(dossier, questions, previous_queries):
    company = re.sub(r'[^A-Za-z0-9 .&-]', '', dossier['company'])[:90]
    issuer = f"{company} ({dossier['ticker']})"
    if questions:
        issuer = ' '.join([issuer, *public_terms(dossier, questions)])
        years = re.findall(r'(?<!\d)20[0-9]{2}(?!\d)', ' '.join(questions))
        if years:
            issuer += ' ' + ' '.join(dict.fromkeys(years[:2]))
    topics = []
    for question in questions:
        topics.extend(topic for pattern, topic in TOPICS if re.search(pattern, question, re.I))
    if not topics:
        topics = [DEFAULT_TOPIC] if not questions else ['investor relations analyst presentation annual report business disclosures']
    for topic in topics:
        if questions and re.search(r'guidance|forecast|outlook', ' '.join(questions), re.I) and 'guidance' not in topic:
            topic += ' guidance'
        query = f'{issuer} {topic}'
        if not any(q.casefold() == query.casefold() for q in previous_queries):
            return query


def web_documents(result, dossier, query, store):
    """Require actual citation content and an issuer reference, never generated answer text."""
    documents = []
    known = {doc['url'] for doc in dossier['documents']}
    words = [word for word in re.findall(r'[a-z0-9]+', dossier['company'].lower())
             if word not in {'the', 'holding', 'holdings', 'inc', 'corporation', 'corp', 'co', 'plc', 'ltd'}]
    identifiers = [word for word in [dossier['ticker'].lower(), *words[:1]] if len(word) >= 3]
    if not identifiers:
        identifiers = [' '.join(words) or dossier['ticker'].lower()]
    annotations = result.get('annotations') if isinstance(result, dict) else None
    if not isinstance(annotations, list):
        return []
    def content_length(item):
        src = item.get('url_citation') if isinstance(item, dict) else None
        content = src.get('content') if isinstance(src, dict) else None
        return min(60000, len(content)) if isinstance(content, str) else 0

    # Providers can return a short search hit and a longer page extract for one URL.
    # Prefer the fuller source text and retain multiple distinct pages.
    for item in sorted(annotations[:40], key=content_length, reverse=True):
        if not isinstance(item, dict) or item.get('type') != 'url_citation':
            continue
        source = item.get('url_citation')
        if not isinstance(source, dict):
            continue
        url, content = source.get('url'), source.get('content')
        if not isinstance(url, str) or not isinstance(content, str) or len(url) > 2048:
            continue
        try:
            parsed = urlsplit(url)
            if (not url.startswith('https://') or not parsed.hostname or '.' not in parsed.hostname
                    or parsed.username is not None or parsed.password is not None or parsed.port not in (None, 443)
                    or re.search(r'[\s\\<>\x00-\x1f]', url) or url in known):
                continue
        except ValueError:
            continue
        raw = content[:60_000]
        cleaned = re.sub(r'^L\d+:\s*', '', raw, flags=re.M)
        text = ' '.join(cleaned.replace('```', '').split())
        if len(text) < 90 or not any(re.search(r'\b' + re.escape(name) + r'\b', text.lower()) for name in identifiers):
            continue
        title = ' '.join(str(source.get('title') or '').split())[:140]
        record = {'provider': result.get('provider'), 'query': query, 'title': title, 'url': url, 'content': raw}
        snap = store.snapshot(json.dumps(record, ensure_ascii=False).encode(), url, 'application/json')
        dossier['snapshots'].append(snap)
        documents.append({'id': sha256((url + '\n' + text).encode()).hexdigest()[:16],
            'title': f'Web excerpt · {parsed.hostname} · {title}'.rstrip(' ·'),
            'form': None, 'filed': None, 'retrieved_at': snap['retrieved_at'], 'url': url,
            'source_type': 'Web excerpt', 'text': text, 'snapshot': snap['sha256']})
        known.add(url)
        if len(documents) == 3:
            break
    return documents


def supplement_web(dossier, model, store, questions, history, event):
    """Fetch one unmet public topic. Never repeat a query or expand a satisfied topic."""
    prior = [item for row in history for item in row.get('searches', [row]) if item.get('web_query')]
    previous = [item['web_query'] for item in prior]
    if model.settings.provider not in ('groq', 'openrouter'):
        return {'web_note': 'Company web search is available on Groq and OpenRouter only.'}
    if len(previous) >= model.settings.max_company_searches:
        return {'web_note': 'Company web search limit reached.'}
    if sum(item.get('input_tokens', 0) for item in prior) >= model.settings.max_web_input_tokens:
        return {'web_note': 'Web input token threshold reached. Remaining calls reserved for analysis.'}
    # Preserve capacity for researcher, five reviewers and the client.
    remaining = model.settings.max_calls - model.budget.calls
    if remaining < 8 or (model.settings.max_tokens - model.budget.input_tokens - model.budget.output_tokens
                         < model.settings.output_tokens + 7 * model.settings.groq_prompt_tokens):
        return {'web_note': 'Skipped optional search to preserve the remaining analysis calls.'}
    query = public_query(dossier, questions, previous)
    if not query:
        return {'web_note': 'Already searched this topic. Reusing the saved evidence.'}
    event('researcher', f'Looking for public evidence · {query}')
    before = model.budget.input_tokens
    try:
        result = model.search_evidence(query)
    except BudgetExceeded:
        raise
    except Exception:
        # Provider exception strings may include request content or credentials.
        return {'web_query': query, 'web_note': 'Web search unavailable. No new web evidence for this round.',
                'input_tokens': model.budget.input_tokens - before}
    documents = web_documents(result, dossier, query, store)
    dossier['documents'].extend(documents)
    note = (f'Added {len(documents)} provider excerpts. Verify publication dates and claims at the source.'
            if documents else 'No new issuer-matched web excerpts with source text were available.')
    return {'web_query': query, 'web_note': note, 'document_ids': [doc['id'] for doc in documents],
            'input_tokens': model.budget.input_tokens - before}


def search_gaps(dossier, model, store, questions, checks, history, event, *, initial=False):
    """Prioritize distinct analyst requests, reusing existing filings and earlier searches."""
    if initial:
        # A general company report starts with primary evidence only. Save web calls
        # for specific client requests or questions actually raised by the lead.
        return []
    searches = []
    for check in checks:
        index = check['question_index']
        if check['status'] != 'needs_search':
            continue
        target = [questions[index].partition(' Acceptance criteria:')[0]]
        result = supplement_web(dossier, model, store, target, [*history, *searches], event)
        result['question_index'] = index
        searches.append(result)
        event('researcher', result['web_note'])
        if result.get('document_ids'):
            check['status'] = 'web_material'
        elif result.get('web_query'):
            check['status'] = 'no_new_material'
        elif 'Already searched' in result['web_note']:
            check['status'] = 'reused_search'
        else:
            check['status'] = 'search_deferred'
    return searches
