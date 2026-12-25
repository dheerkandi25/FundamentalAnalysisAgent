"""Dollar presentation copies. The source dossier and stored analyst record remain intact."""

from copy import deepcopy
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP
import json
from pathlib import Path
import re
import threading
from urllib.request import urlopen
import xml.etree.ElementTree as ET

BASE = 'https://www.ecb.europa.eu/stats/eurofxref/'
REFERENCE = 'https://www.ecb.europa.eu/stats/policy_and_exchange_rates/euro_reference_exchange_rates/html/index.en.html'
MONEY_FIELDS = ('revenue', 'operating_income', 'net_income', 'operating_cash_flow', 'capex',
                'stock_compensation', 'cash', 'long_term_debt', 'current_debt', 'assets',
                'equity', 'free_cash_flow')


class RateUnavailable(ValueError):
    """A missing conversion is never a license to relabel the original amounts."""


def parse_rates(data, base='EUR'):
    if base not in ('EUR', 'GBP'):
        raise RateUnavailable('Unsupported reporting currency.')
    rates = {}
    for day in ET.fromstring(data).findall('.//*[@time]'):
        stamp = date.fromisoformat(day.attrib['time']).isoformat()
        quotes = {entry.get('currency'): Decimal(entry.attrib['rate']) for entry in day
                  if entry.get('currency') in ('USD', 'GBP')}
        quotes['EUR'] = Decimal(1)
        if all(c in quotes and quotes[c].is_finite() and quotes[c] > 0 for c in ('USD', base)):
            # Both ECB observations are quoted per euro on the same day.
            usd = quotes['USD'] / quotes[base]
            rates[stamp] = str(usd if base == 'EUR' else usd.quantize(Decimal('0.000000000001')))
    if not rates:
        raise RateUnavailable('The ECB source contains no USD observations.')
    return rates


class ReferenceRates:
    """Keep the ECB series and pin one observation to each displayed report."""
    def __init__(self, root: Path):
        self.root = root
        self.lock = threading.Lock()

    def _download(self, historical, base):
        url = BASE + ('eurofxref-hist.xml' if historical else 'eurofxref-hist-90d.xml')
        with urlopen(url, timeout=10) as response:
            if response.geturl() != url:
                raise RateUnavailable('Unexpected ECB response address.')
            return parse_rates(response.read(20_000_000), base)

    def for_report(self, run_id, timestamp, base='EUR'):
        cutoff = date.fromisoformat(timestamp[:10])
        filename = {'EUR': 'ecb-usd-rates.json', 'GBP': 'ecb-gbp-usd-rates.json'}[base]
        path = self.root / filename
        with self.lock:
            cache = json.loads(path.read_text()) if path.exists() else {'rates': {}, 'reports': {}}
            rates = cache['rates']
            if run_id in cache['reports']:
                return cache['reports'][run_id]
            # A preloaded public ECB feed also permits offline use on first launch.
            feed = self.root / 'ecb-eurofxref-90d.xml'
            if not rates and feed.is_file():
                try:
                    rates.update(parse_rates(feed.read_bytes(), base))
                except (OSError, ValueError, ET.ParseError, ArithmeticError, KeyError):
                    pass  # The official download may have a more complete series.
            def recent():
                return [key for key in rates if 0 <= (cutoff - date.fromisoformat(key)).days <= 7]

            if not recent() or cutoff.isoformat() > max(rates):
                try:
                    rates.update(self._download(cutoff < date.today() - timedelta(days=85), base))
                except (OSError, ValueError, ET.ParseError, ArithmeticError, KeyError):
                    # A weekend or publication delay can leave a usable recent observation.
                    pass
            prior = recent()
            if not prior:
                raise RateUnavailable('No recent ECB exchange rate is available for this report. '
                                      'Check connectivity and reload to display US dollars.')
            day = max(prior)
            selection = {'date': day, 'rate': rates[day]}
            cache['reports'][run_id] = selection
            tmp = path.with_suffix('.tmp')
            tmp.write_text(json.dumps(cache, allow_nan=False))
            tmp.replace(path)
            return selection


_NUMBER = r'[−+-]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?'
_SCALE = r'(?:\s*(?:trillion|billion|million|thousand|bn|mn|[kmbt])\b)?'
_DASH = r'(?:\s*[-‐‑‒–—]\s*|\s+to\s+)'


def _amount_pattern(code, symbol, words):
    prefix = rf'(?:{symbol}|(?<!\w){code})\s*'
    return re.compile(
        rf'{prefix}(?P<a>{_NUMBER})(?P<u>{_SCALE})'
        rf'(?:{_DASH}(?:{prefix})?(?P<b>{_NUMBER})(?P<v>{_SCALE}))?'
        rf'|(?<![\w.,$£€])(?P<c>{_NUMBER})(?P<w>{_SCALE})'
        rf'(?:{_DASH}(?P<d>{_NUMBER})(?P<x>{_SCALE}))?\s*(?:{code}|{words}|{symbol})'
        rf'(?!\w|\s*[−+-]?\d)', re.I)


_AMOUNT = {
    'EUR': _amount_pattern('EUR', '€', r'euros?'),
    'GBP': _amount_pattern('GBP', '£', r'(?:British\s+pounds?|pounds?\s+sterling)'),
}


def dollars_in_text(text, rate, currency='EUR'):
    """Only translate explicitly marked amounts in the issuer's currency in agent prose."""
    def dollars(number):
        amount = Decimal(number.replace(',', '').replace('−', '-')) * rate
        return ('−' if amount < 0 else '') + '$' + f'{abs(amount):,.2f}'

    def convert(match):
        first = match['a'] or match['c']
        second = match['b'] or match['d']
        output = dollars(first) + (match['u'] or match['w'] or '')
        if second:
            output += '–' + dollars(second) + (match['v'] or match['x'] or '')
        return output
    return _AMOUNT[currency].sub(convert, text)


def usd_view(run, rates):
    """Use one dated rate across all periods, preserving ratios and year-over-year growth."""
    original = run.get('report') or {}
    currency = original.get('financials', {}).get('currency') or original.get('dossier', {}).get('currency')
    if currency in (None, 'USD'):
        return run
    if currency not in ('EUR', 'GBP'):
        raise RateUnavailable('This reporting currency has no supported USD conversion.')
    fx = rates.for_report(run['id'], original.get('created_at') or run['created'], currency)
    rate = Decimal(str(fx['rate']))
    if not rate.is_finite() or rate <= 0:
        raise RateUnavailable('Invalid ECB exchange rate.')
    view = deepcopy(run)
    report = view['report']
    d = report.get('dossier', {})
    f = report.get('financials', {})
    v = f.get('valuation', {})
    report['fx'] = fx | {'source': REFERENCE, 'base': currency, 'target': 'USD',
                         'method': 'Constant report-date exchange rate across all fiscal periods'}
    note = (f"USD display uses the ECB reference rate of {rate} USD per {currency} on {fx['date']} "
            'for all fiscal periods. Original source text retains its reported currency.')
    report.setdefault('limitations', []).append(note)

    def convert(item, fields):
        for key in fields:
            if item.get(key) is not None:
                value = Decimal(str(item[key])) * rate
                item[key] = float(value.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP))

    d['currency'] = 'USD'
    d['coverage'] = d.get('coverage', '').replace('No currency conversion.', '') + ' ' + note
    for fact in d.get('facts', []):
        if fact.get('unit') == currency:
            convert(fact, ['value'])
            fact.update(unit='USD', currency='USD', normalization=fact.get('normalization', '') + ' · ECB converted')
    f['currency'] = 'USD'
    for row in f.get('history', []):
        convert(row, MONEY_FIELDS)
    for metric in f.get('metrics', []):
        if metric['unit'] == currency:
            convert(metric, ['value'])
            metric['unit'] = 'USD'
    v['currency'] = 'USD'
    convert(v, ['cash_flow'])
    for scenario in [*v.get('scenarios', {}).values(), *v.get('sensitivity', [])]:
        convert(scenario, ['value_per_share'])

    def translate(node):
        if isinstance(node, list):
            return [translate(item) for item in node]
        if isinstance(node, dict):
            return {key: translate(value) if key not in ('evidence_ids', 'url') else value
                    for key, value in node.items()}
        return dollars_in_text(node, rate, currency) if isinstance(node, str) else node

    for key in ('client', 'rounds', 'lead'):
        if key in report:
            report[key] = translate(report[key])
    for batch in report.get('source_rounds', []):
        if batch.get('round', 1) > 1:
            batch['questions'] = translate(batch['questions'])
    for event in view.get('events', []):
        if event.get('payload', {}).get('report'):
            event['message'] = translate(event['message'])
            event['payload']['report'] = translate(event['payload']['report'])
    return view
