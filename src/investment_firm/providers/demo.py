"""Fictional fixtures; no real-company data and no network access."""

from datetime import datetime, timezone
from hashlib import sha256

from ..models import utc_now


def demo_dossier(store) -> dict:
    last_year = datetime.now(timezone.utc).year - 1
    facts = []
    for offset in range(5):
        year = last_year - 4 + offset
        revenue = (100 + offset * 15) * 1_000_000
        data = {'revenue': revenue, 'operating_income': revenue * .20,
            'net_income': revenue * .14, 'operating_cash_flow': revenue * .19,
            'capex': revenue * .04, 'stock_compensation': revenue * .015,
            'diluted_shares': 10_000_000 + offset * 100_000,
            'assets': revenue * 1.1, 'equity': revenue * .65,
            'cash': 20_000_000, 'long_term_debt': 30_000_000, 'current_debt': 2_000_000}
        for metric, value in data.items():
            facts.append({'id': f'fact:{metric}:{year}-12-31:demo', 'metric': metric,
                'value': value, 'unit': 'shares' if metric == 'diluted_shares' else 'USD',
                'currency': None if metric == 'diluted_shares' else 'USD',
                'period_start': f'{year}-01-01', 'period_end': f'{year}-12-31',
                'tag': 'SYNTHETIC', 'filed': f'{year + 1}-02-15', 'form': 'DEMO',
                'accession': 'fictional', 'url': 'demo://acme/financials', 'scope': 'entity',
                'normalization': 'Synthetic demonstration fixture'})
    text = (
        'FICTIONAL DEMO ONLY. ACME Precision Components makes replacement components for industrial equipment. '
        'Its demonstration financials show growing revenue and positive operating cash flow. '
        'Management claims customer qualification creates switching costs; independent evidence is unavailable. '
        'The largest customer accounts for 28 percent of sales. Customer contract renewal evidence is unavailable. '
        'Debt includes $30 million of long-term obligations and $2 million current debt. '
        'The fictional debt footnote states a $20 million refinancing maturity in three years, with no committed refinancing. '
        'Inventory and receivables increased with sales. Supplier payment terms were unchanged in this fictional period. '
        'Stock compensation dilutes owners and annual weighted-average shares increase. '
        'No current fully diluted share register, competitor filings, or independent customer interviews are supplied. '
        'These are invented facts for testing software; ACME is not an investment opportunity.'
    )
    raw = text.encode()
    snap = store.snapshot(raw, 'demo://acme/annual-report', 'text/plain')
    doc = {'id': sha256(raw).hexdigest()[:16], 'title': 'ACME fictional annual report', 'form': 'DEMO',
        'filed': f'{last_year + 1}-02-15', 'url': 'demo://acme/annual-report', 'text': text, 'source_type': 'Demo'}
    return {'ticker': 'ACME', 'company': 'ACME Precision Components (fictional)', 'cik': None,
        'sic': 'DEMO', 'sector_supported': True, 'as_of': utc_now(), 'demo': True,
        'facts': facts, 'documents': [doc], 'snapshots': [snap],
        'warnings': ['All company facts and agent narratives in demo mode are synthetic.'],
        'coverage': 'Fictional five-year statements and a fictional narrative; deterministic agents, not live AI.'}


class DemoModel:
    name = 'deterministic-demo-v1'

    def generate(self, role: str, instructions: str, context: dict, schema: dict) -> dict:
        evidence = [item['id'] for item in context.get('excerpts', [])][:1]
        if not evidence:
            evidence = [item['id'] for item in context.get('facts', [])][:1]
        result = {'summary': '', 'claims': [], 'questions': [], 'unresolved': [],
                  'recommendation': 'no_decision', 'thesis_breakers': []}
        summaries = {
            'researcher': 'Compiled the fictional annual statements and retrieved passages for the current questions.',
            'business_quality': 'The fictional business has growing sales; durable switching costs are only a management claim.',
            'financial_health': 'Synthetic operating cash flow is positive. Dilution and debt maturities need attention.',
            'valuation': 'The code-generated cash-flow proxy scenarios are exploratory and do not establish intrinsic value.',
            'challenger': 'Customer concentration and unverified switching costs weaken the compounder thesis.',
            'lead_analyst': 'Keep this fictional business on a watchlist; independent customer evidence is still missing.',
            'client': 'This is a software demonstration using an invented company. Review the financial history, assumptions, and opposing case below.',
        }
        result['summary'] = summaries[role]
        if evidence:
            result['claims'] = [{'text': summaries[role], 'evidence_ids': evidence}]
        if role == 'lead_analyst':
            result['recommendation'] = 'watchlist'
            result['thesis_breakers'] = ['Loss of the largest customer.', 'Refinancing required debt on unaffordable terms.']
            if context.get('round', 1) == 1:
                result['questions'] = [{'question': 'What does the filing disclose about debt maturity and customer concentration?',
                    'reason': 'A refinancing event or customer loss could impair long-term cash generation.',
                    'priority': 'critical', 'acceptance_criteria': 'Locate explicit debt and customer disclosures or mark the evidence unavailable.'}]
        if role == 'researcher' and context.get('round', 1) > 1:
            result['summary'] += ' Retrieved the fictional debt maturity and customer concentration disclosures; independent verification remains unavailable.'
        if role in ('challenger', 'business_quality'):
            result['unresolved'] = ['Independent confirmation of switching costs and customer retention is not available.']
        if role == 'client' and context.get('question'):
            result['summary'] += ' Your question was routed through the analyst and researcher; the revised memo retains the missing-evidence limitations.'
        return result
