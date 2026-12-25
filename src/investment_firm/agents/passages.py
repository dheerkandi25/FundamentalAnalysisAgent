"""Rank normalized passages for this round and focus short prompts on relevant lines."""

import re

FOCUS = {
    'business_quality': 'customer concentration demand competition switching pricing advantage orders market share',
    'financial_health': 'cash flow liquidity maturities inventory debt refinancing dilution',
    'valuation': 'guidance outlook expect forecast expenditure growth gross margin',
    'challenger': 'risk exposure loss restriction litigation decline competition dependence',
}

STOP = set('what when where does which have that this with from should other their about provide company '
           'disclosed available evidence more acceptance criteria whether could would assess'.split())


def terms(text):
    words = set(re.findall(r'[a-z]{4,}|\b(?:euv|duv|ai|gpu|hbm|fab|rpo|sbc)\b', text.lower())) - STOP
    for pattern, related in (
        (r'capex|capital spending', 'expenditures investments equipment'),
        (r'maturity|refinanc|maturities', 'maturity maturities repayment payable'),
        (r'outlook|guidance|forecast', 'expect expects expected outlook forecast'),
        (r'competition|moat', 'competitive competitors competing'),
        (r'customer', 'customer customers concentration'),
        (r'risk', 'risk risks'),
    ):
        if re.search(pattern, text, re.I):
            words.update(related.split())
    return words


def score(text, keywords):
    words = re.findall(r'[a-z]{4,}|\b(?:euv|duv|ai|gpu|hbm|fab|rpo|sbc)\b', text.lower())
    hits = [word for word in words if word in keywords]
    return 4 * len(set(hits)) + min(len(hits), 10)


def latest_update(items):
    return max((item['filed'] for item in items if item.get('filed') and
                (item.get('exhibit') or item.get('form') in ('10-Q', '6-K', '8-K'))), default=None)


def outlook_amount(text):
    """Require a prospective business figure, not just 'expected' somewhere in a table."""
    for sentence in re.split(r'(?<=[.!?])\s+|[•\n]', text.lower()):
        if re.search(r'reclassif|backlog|unearned|deferred|compensation|hedg(?:ing|es?)\b|recogniz', sentence):
            continue
        for cue in re.finditer(r'\b(?:expect(?:ed|s)?|forecast|guidance|outlook|projected|target)\b', sentence):
            window = sentence[max(0, cue.start()-80):cue.end()+155]
            if (re.search(r'\b(?:revenues?|sales|earnings|gross margin|operating margin|operating income)\b', window)
                    and re.search(r'[$€£]\s*\d|\d[\d.,]*\s*(?:%|million|billion)', sentence[cue.end():cue.end()+155])):
                return True
    return False


def relevance(text, keywords, item, latest):
    """Favor dated, specific disclosures over risk boilerplate full of keywords."""
    weight = score(text, keywords)
    lower = text.lower()
    if keywords & {'debt', 'maturity', 'maturities', 'repayment', 'refinancing', 'covenant', 'covenants'}:
        if re.search(r'future principal payments|scheduled maturities|maturities of (?:our |the )?(?:long.term )?debt|'
                     r'principal payments due|contractual maturities of (?:our )?(?:notes|borrowings)', lower):
            weight += 75
        if 'covenant' in lower and re.search(r'credit (?:agreement|facility)|indebtedness|leverage ratio', lower):
            weight += 38
    if keywords & {'capex', 'expenditures', 'maintenance', 'reinvestment'}:
        if re.search(r'capital expenditures|purchases (?:of|related to) property|capital spending', lower):
            weight += 18
            if re.search(r'maintenance|expansion|investments? in|infrastructure|capacity|replacement', lower):
                weight += 16
    if item.get('form') in ('10-K', '20-F') and keywords & {'risk', 'risks', 'downside', 'threat'}:
        # Risk-factor prose often says what could go wrong without using the word "risk".
        if re.search(r'advers(e|ely)|could (?:harm|impair|reduce|result)|downturn|unable to', lower):
            weight += 31
            weight += 4 * len(set(re.findall(r'\b(?:customers?|competition|demand|suppliers?|restrictions?|'
                                             r'exports?|cyclical|shortage|decline|interruptions?)\b', lower)))
    if not weight:
        return 0
    amount = re.search(r'[$€£]\s*\d|\d[\d.,]*\s*(?:%|million|billion|basis points)', lower)
    if amount:
        weight += 8
        if keywords & {'concentration', 'customer', 'customers'} and re.search(
                r'(?:customers?|distributors?).{0,95}(?:%|percent)|%.{0,65}(?:customers?|distributors?)', lower):
            weight += 26
            if re.search(r'accounted for|represented|largest customer|major customers|customer [abc]\b', lower):
                weight += 32
    if keywords & {'euv', 'dram', 'duv', 'hbm', 'gpu', 'export', 'exports', 'restrictions'}:
        weight += 46 * len(keywords & {'euv', 'dram', 'duv', 'hbm', 'gpu', 'export', 'exports', 'restrictions'}
                           & set(re.findall(r'[a-z]+', lower)))
        if 'euv' in keywords and re.search(r'high.?.?na\b|high numerical aperture', lower):
            weight += 24
    if not amount and (lower.count(',') > len(text) / 50 or 'forward-looking statements' in lower):
        weight //= 3
    if latest and item.get('filed') == latest and keywords & {'guidance', 'outlook', 'forecast', 'expect'}:
        # An older annual forecast can have more keyword matches than a short update.
        if amount and outlook_amount(lower):
            weight += 36
            if re.search(r'full.year|next quarter|q[1-4]\s+20\d\d', lower):
                weight += 10
            if item.get('exhibit') in ('EX-99.1', 'EX-99.01'):
                weight += 8
    return weight


def diverse(ranked, keywords):
    """Frontload the best passage from each source family, then each document."""
    result, remaining, tail = [], [], []
    families, documents = set(), set()
    for item in ranked:
        doc_id = item['document_id']
        family = item.get('source_type', 'SEC filing')
        if doc_id in documents:
            tail.append(item)
        elif family in families:
            remaining.append(item)
        else:
            result.append(item)
        documents.add(doc_id)
        families.add(family)
    ordered = result + remaining + tail
    if keywords & {'risk', 'risks', 'downside', 'threat'}:
        # Pair a recent update with the strongest annual disclosure before a
        # near-duplicate cover page pushes it out of the short prompt.
        annual = next((item for item in ordered if item.get('form') in ('10-K', '20-F')), None)
        if annual and annual not in ordered[:2]:
            ordered.remove(annual)
            ordered.insert(1, annual)
            web = next((item for item in result if item.get('source_type') == 'Web excerpt'), None)
            if web and web not in ordered[:3]:
                ordered.remove(web)
                ordered.insert(2, web)
    return ordered


def retrieve_passages(documents, questions, limit=16):
    keywords = terms(' '.join(questions))
    general = terms(' '.join(FOCUS.values()))
    latest = latest_update(documents)
    ranked = []
    targets = [terms(q.partition(' Acceptance criteria:')[0]) for q in questions]
    per_question = [[] for _ in targets]
    for doc in documents:
        text = doc['text']
        for start in range(0, len(text), 1400):
            passage = text[start:start + 1800]
            weight = relevance(passage, keywords, doc, latest) * 4 + relevance(passage, general, doc, latest)
            item = {'id': f'excerpt:{doc["id"]}:{start}', 'document_id': doc['id'],
                    'title': doc['title'], 'url': doc['url'], 'filed': doc['filed'],
                    'form': doc.get('form'), 'exhibit': doc.get('exhibit'),
                    'source_type': doc.get('source_type', 'SEC filing'),
                    'location': f'Normalized text characters {start}–{start + len(passage)}', 'text': passage}
            if doc.get('retrieved_at'):
                item['retrieved_at'] = doc['retrieved_at']
            ranked.append((weight, doc['filed'] or '', item))
            if len(targets) > 1:
                for target, bucket in zip(targets, per_question):
                    points = relevance(passage, target, doc, latest)
                    if points:
                        bucket.append((points, doc['filed'] or '', item))
    ranked.sort(key=lambda x: (x[0], x[1]), reverse=True)
    result = diverse((item for _, _, item in ranked), keywords)
    # A single long acceptance criterion must not crowd out a separate question.
    for bucket in per_question:
        bucket.sort(key=lambda x: (x[0], x[1]), reverse=True)
    priority = [bucket[i][2] for i in range(2) for bucket in per_question if len(bucket) > i]
    return list({row['id']: row for row in priority + result}.values())[:limit]


def focused_passages(excerpts, questions, role):
    """Find the most relevant preview within each full, immutable cited passage."""
    if len(questions) > 1 and role in ('researcher', 'lead_analyst', 'client'):
        views = [focused_passages(excerpts, [q.partition(' Acceptance criteria:')[0]], role) for q in questions]
        ordered = {}
        for view in views:
            candidate = next((item for item in view if item['id'] not in ordered), None)
            if candidate:
                ordered[candidate['id']] = candidate
        for group in zip(*views):
            for item in group:
                ordered.setdefault(item['id'], item)
        return list(ordered.values())
    asked = terms(' '.join(questions))
    focus = terms(FOCUS.get(role, ''))
    latest = latest_update(excerpts)
    ranked = []
    for item in excerpts:
        text = item['text']
        best_score, best_start = -1, 0
        for start in range(0, max(1, len(text) - 120), 120):
            window = text[start:start + 250]
            weight = relevance(window, asked, item, latest if not focus else None)
            weight += 2 * relevance(window, focus, item, latest)
            if weight > best_score:
                best_score, best_start = weight, start
        start = text.rfind(' ', 0, best_start) + 1
        preview = ('[…] ' if start else '') + text[start:]
        ranked.append((best_score, item | {'text': preview}))
    ranked.sort(key=lambda x: x[0], reverse=True)
    return diverse((item for _, item in ranked), asked | focus)
