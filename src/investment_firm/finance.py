"""Deterministic metrics and explicitly simplified equity cash-flow scenarios."""

from datetime import date
import math

FORMULA_VERSION = 'equity-proxy-v1'
SCENARIOS = {
    'bear': {'growth': 0.00, 'discount': 0.14, 'terminal_growth': 0.01},
    'base': {'growth': 0.05, 'discount': 0.12, 'terminal_growth': 0.02},
    'bull': {'growth': 0.10, 'discount': 0.10, 'terminal_growth': 0.03},
}


def discounted_cash_flow(cash_flow: float, shares: float, growth: float,
                         discount: float, terminal_growth: float, years: int = 5) -> float:
    inputs = (cash_flow, shares, growth, discount, terminal_growth)
    if not all(math.isfinite(x) for x in inputs):
        raise ValueError('DCF inputs must be finite.')
    if cash_flow <= 0 or shares <= 0 or not 1 <= years <= 30:
        raise ValueError('DCF requires positive cash flow/shares and 1–30 forecast years.')
    if growth <= -1 or terminal_growth <= -1 or discount <= max(terminal_growth, 0):
        raise ValueError('Discount rate must be positive and exceed terminal growth.')
    forecast = [cash_flow * (1 + growth) ** year for year in range(1, years + 1)]
    present = sum(value / (1 + discount) ** year for year, value in enumerate(forecast, 1))
    terminal = forecast[-1] * (1 + terminal_growth) / (discount - terminal_growth)
    return (present + terminal / (1 + discount) ** years) / shares


def calculate(facts: list[dict], price: float | None) -> dict:
    currencies = {fact.get('currency') or fact.get('unit', 'USD') for fact in facts
                  if fact['metric'] != 'diluted_shares'}
    if len(currencies) > 1:
        raise ValueError('Cannot combine financial statements in different currencies.')
    currency = next(iter(currencies), 'USD')
    if price is not None and currency != 'USD':
        raise ValueError(f'This company reports in {currency}. Select “Research fundamentals only” to run '
                         'without comparing a USD quote to figures in another currency.')
    by_end: dict[str, dict] = {}
    for fact in facts:
        by_end.setdefault(fact['period_end'], {})[fact['metric']] = fact
    history, metrics, warnings = [], [], []
    for end, values in sorted(by_end.items()):
        row = {'period_end': end}
        for metric, fact in values.items():
            row[metric] = fact['value']
        for name, numerator, denominator in (
            ('operating_margin', 'operating_income', 'revenue'),
            ('net_margin', 'net_income', 'revenue'),
            ('cash_conversion', 'operating_cash_flow', 'net_income'),
        ):
            if numerator in values and denominator in values and values[denominator]['value'] > 0 and values[numerator].get('period_start') == values[denominator].get('period_start'):
                left, right = values[numerator], values[denominator]
                item = {'id': f'metric:{name}:{end}', 'name': name, 'period_end': end,
                        'value': left['value'] / right['value'], 'unit': 'ratio',
                        'formula': f'{numerator} / {denominator}', 'input_ids': [left['id'], right['id']]}
                metrics.append(item)
                row[name] = item['value']
        if 'operating_cash_flow' in values and 'capex' in values:
            cfo, capex = values['operating_cash_flow'], values['capex']
            if capex['value'] >= 0 and cfo.get('period_start') == capex.get('period_start'):
                row['free_cash_flow'] = cfo['value'] - capex['value']
                metrics.append({'id': f'metric:free_cash_flow:{end}', 'name': 'free_cash_flow',
                                'period_end': end, 'value': row['free_cash_flow'], 'unit': currency,
                                'formula': 'operating_cash_flow - capex', 'input_ids': [cfo['id'], capex['id']]})
        history.append(row)

    annual_ends = [end for end, values in by_end.items() if 'revenue' in values]
    latest_end = max(annual_ends) if annual_ends else None
    latest = by_end.get(latest_end, {})
    required = ('operating_cash_flow', 'capex', 'stock_compensation', 'diluted_shares')
    missing = [name for name in required if name not in latest]
    if not missing and len({latest[name].get('period_start') for name in required}) > 1:
        warnings.append('Valuation inputs have different annual start dates; they cannot be combined.')
        missing.append('aligned annual input periods')
    valuation = {'available': False, 'currency': currency, 'missing': missing, 'scenarios': {}, 'sensitivity': [],
                 'formula_version': FORMULA_VERSION, 'period_end': latest_end,
                 'method': 'Illustrative equity cash-flow proxy: CFO − capex − stock compensation; no enterprise-value bridge.',
                 'limitations': [
                     'Fixed scenarios are illustrative assumptions, not company-specific forecasts or probabilities.',
                     'Assumes US-GAAP interest in CFO and no net borrowing; does not model required debt repayment.',
                     'Uses annual weighted-average diluted shares, not a current fully diluted capitalization.',
                     'All capex is deducted; maintenance and growth spending are not separated.',
                     'No automated investment approval is permitted from this proxy valuation.',
                 ]}
    if not missing:
        cfo, capex, sbc, shares = [latest[name]['value'] for name in required]
        if latest['capex'].get('tag') == 'PaymentsToAcquireProductiveAssets':
            valuation['limitations'].append('Capital spending uses reported productive-asset purchases, which may include intangibles.')
        proxy = cfo - capex - sbc
        valuation.update({'cash_flow': proxy, 'shares': shares, 'input_ids': [latest[name]['id'] for name in required]})
        if proxy > 0 and shares > 0 and min(capex, sbc) >= 0:
            valuation['available'] = True
            for name, assumptions in SCENARIOS.items():
                value = discounted_cash_flow(proxy, shares, **assumptions)
                valuation['scenarios'][name] = assumptions | {'value_per_share': value,
                    'margin_of_safety': 1 - price / value if price is not None else None,
                    'price_upside': value / price - 1 if price is not None else None}
            for discount in (0.10, 0.12, 0.14):
                for growth in (0.00, 0.05, 0.10):
                    valuation['sensitivity'].append({'discount': discount, 'growth': growth,
                        'terminal_growth': 0.02, 'value_per_share': discounted_cash_flow(proxy, shares, growth, discount, 0.02)})
        else:
            valuation['limitations'].append('Nonpositive cash-flow proxy/shares or negative deductions prevent valuation.')
    return {'history': history, 'metrics': metrics, 'valuation': valuation, 'currency': currency,
            'latest_period': latest_end, 'formula_version': FORMULA_VERSION, 'warnings': warnings}
