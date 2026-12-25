"""Local evidence checks and selective follow-up routing. No model calls here."""

import re

from .passages import terms, relevance, latest_update, outlook_amount

INITIAL_QUESTIONS = [
    'What is the latest earnings guidance and outlook?',
    'Which material risks could harm demand, supply or operations?',
    'What customer concentration is reported as a percentage of revenue?',
    'Assess cash generation, debt, dilution and reinvestment.',
]

# A structured answer may resolve an annual numerical lookup. A passage match is only a lead.
MEASURES = {
    'capex': r'\bcapex\b|capital (?:expenditure|spending)',
    'free_cash_flow': r'\bfree cash flow\b|\bfcf\b',
    'operating_cash_flow': r'operating cash flow|cash from operations',
    'revenue': r'\b(?:total revenue|net sales|annual revenue)\b',
    'net_income': r'\bnet income\b',
    'stock_compensation': r'(stock|share)[ -]based compensation',
    'operating_margin': r'\boperating margin\b',
}

FOCUS_ROLES = {
    'business_quality': r'order|demand|customer|competition|moat|segment|supplier|risk|regulat|pricing|export|market|governance',
    'financial_health': r'capex|capital expenditure|cash|debt|margin|liquidity|balance sheet|inventory|dilution|accounting|receivable',
    'valuation': r'valuat|growth|guidance|forecast|capital spending|maintenance|discount|terminal|multiple|outlook',
}


def relevant_specialists(questions):
    joined = ' '.join(questions).lower()
    roles = [role for role, pattern in FOCUS_ROLES.items() if re.search(pattern, joined)]
    return roles or list(FOCUS_ROLES)


def dispatch(lead):
    """Keep decision-critical questions first, including when the lead only lists gaps."""
    requests = sorted(lead['questions'], key=lambda q: q['priority'] != 'critical')
    if requests:
        return [item['question'] + ' Acceptance criteria: ' + item['acceptance_criteria'] for item in requests]
    return [str(item).strip() for item in lead.get('unresolved', []) if str(item).strip()][:3]


def annual_matches(question, dossier, financials):
    question = question.lower()
    if re.search(r'forecast|future|outlook|guidance|maintenance|expansion|segment|competitor|peer|projected|'
                 r'quarter|monthly|target|split|breakdown|by region|customer|supplier|risk|why|driver|expect|'
                 r'per share|industry|compare with|sustainab|recent news', question):
        return []
    requested = [metric for metric, pattern in MEASURES.items() if re.search(pattern, question)]
    if not requested:
        return []
    end = financials.get('latest_period')
    years = {int(year) for year in re.findall(r'20[0-9]{2}', question)}
    if len(years) == 2:
        years = set(range(min(years), max(years) + 1))
    if not years and end:
        years = {int(end[:4])}
    available = {}
    for row in dossier['facts'] + financials['metrics']:
        key = row.get('metric') or row.get('name')
        if key in requested:
            available[key, int(row['period_end'][:4])] = row['id']
    if not years or any((key, year) not in available for key in requested for year in years):
        return []
    return [available[key, year] for key in requested for year in sorted(years, reverse=True)]


def check_evidence(questions, dossier, financials, excerpts):
    """Record why the researcher is reusing or expanding its sources for each question."""
    checks = []
    latest = latest_update(excerpts)
    for index, question in enumerate(questions):
        text = question.partition(' Acceptance criteria:')[0].lower()
        ids = annual_matches(question, dossier, financials)
        keywords = terms(text)
        candidates = []
        for item in excerpts:
            passage = item['text'].lower()
            hits = relevance(passage, keywords, item, latest)
            if hits >= 10:
                candidates.append((hits, item))
        candidates.sort(key=lambda pair: pair[0], reverse=True)
        related = [item['id'] for _, item in candidates[:2]]
        check = {'question_index': index, 'evidence_ids': ids or related}
        if ids:
            check['status'] = 'annual_data'
        elif ('customer' in text and 'concentration' in text
              and not re.search(r'top \w+|supplier|individual|name|industry|competitor', text)):
            filing = next((item for _, item in candidates
                           if item.get('form') in ('10-K', '20-F', '10-Q') and
                           re.search(r'customer.{0,90}(?:represented|accounted for).{0,60}\d\s*%', item['text'], re.I)), None)
            if filing:
                check.update(status='customer_disclosure', evidence_ids=[filing['id']])
            else:
                check['status'] = 'needs_search'
        elif (re.search('outlook|guidance|forecast', text)
              and not re.search('segment|product|quantitative|technology|independent|outside|beyond|by market|euv|dram|'
                                'customer|supplier|risk|export|transcript|competition|call|market share', text)):
            # An annual forecast alone does not establish the latest guidance.
            update = next((item for _, item in candidates
                           if item.get('form') in ('8-K', '6-K', '10-Q') and item.get('filed') == latest and
                           outlook_amount(item['text'])), None)
            if update:
                check.update(status='recent_outlook', evidence_ids=[update['id']])
            else:
                check['status'] = 'needs_search'
        elif (re.search('risk factor|material risk|disclosed risk', text) and
              not re.search('policy|current|latest news|regulator|quantif', text)):
            annual = next((item for _, item in candidates if item.get('form') in ('10-K', '20-F')
                           and re.search(r'advers|could (?:harm|impair|reduce|result)|downturn|unable to',
                                         item['text'], re.I)), None)
            if annual:
                check.update(status='annual_risk', evidence_ids=[annual['id']])
            else:
                check['status'] = 'needs_search'
        else:
            check['status'] = 'needs_search'
        checks.append(check)
    return checks
