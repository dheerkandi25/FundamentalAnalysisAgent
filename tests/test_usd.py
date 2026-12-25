"""Report currency conversion, provenance and precision tests with no network."""
from copy import deepcopy
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from investment_firm.usd import ReferenceRates, RateUnavailable, dollars_in_text, usd_view


class DollarViewTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.rates = ReferenceRates(root)
        self.feed = root / 'ecb-eurofxref-90d.xml'
        self.feed.write_text("""<data xmlns="urn:sample">
            <Cube time="2026-05-08"><Cube currency="GBP" rate=".85"/><Cube currency="USD" rate="1.25"/></Cube>
            <Cube time="2026-05-11"><Cube currency="USD" rate="1.35"/></Cube></data>""")

    def test_last_published_rate_is_pinned_to_the_report(self):
        selection = self.rates.for_report('a', '2026-05-10T12:34:56')
        self.assertEqual(selection, {'date':'2026-05-08', 'rate':'1.25'})
        self.feed.unlink()
        self.assertEqual(self.rates.for_report('a', '2026-05-10'), selection)
        self.assertEqual(self.rates.for_report('b', '2026-05-11')['rate'], '1.35')

    def test_does_not_substitute_future_stale_or_unsupported_rates(self):
        with patch.object(self.rates, '_download', side_effect=OSError):
            for date in ('2026-05-07', '2026-06-12'):
                with self.assertRaises(RateUnavailable):
                    self.rates.for_report('a', date)
        with self.assertRaises(RateUnavailable):
            usd_view({'report': {'financials': {'currency': 'JPY'}}}, self.rates)

    def test_sterling_uses_matched_ecb_observations(self):
        run = {'id': 'gb', 'created': '2026-05-11', 'report': {
            'client': {'summary': '£85m, GBP 170 and 34 million British pounds, $2 and 30 pounds of metal.'},
            'financials': {'currency': 'GBP', 'history': [{'revenue': 85, 'diluted_shares': 10}]}}}
        # Only May 8 includes both USD and GBP. Never combine rates from two different days.
        with patch.object(self.rates, '_download', side_effect=OSError):
            report = usd_view(run, self.rates)['report']
        self.assertEqual(report['fx']['base'], 'GBP')
        self.assertEqual(report['fx']['date'], '2026-05-08')
        self.assertEqual(report['financials']['history'][0], {'revenue': 125, 'diluted_shares': 10})
        self.assertEqual(report['client']['summary'],
                         '$125.00m, $250.00 and $50.00 million, $2 and 30 pounds of metal.')

    def test_native_dollars_never_read_foreign_rates(self):
        run = {'report': {'financials': {'currency': 'USD', 'history':[{'revenue': 70}]}}}
        with patch.object(self.rates, 'for_report', side_effect=AssertionError):
            self.assertIs(usd_view(run, self.rates), run)

    def test_currency_marked_ranges_and_nonmonetary_content(self):
        self.assertEqual(dollars_in_text('In 2025 EUR 44 million', Decimal('1.25')),
                         'In 2025 $55.00 million')
        result = dollars_in_text('€44‑45 bn, €3.2bn–€4bn, 2 million euros, EUR 1,000.00, 15%, $7, 2026.', Decimal('1.25'))
        self.assertEqual(result,'$55.00–$56.25 bn, $4.00bn–$5.00bn, $2.50 million, $1,250.00, 15%, $7, 2026.')

    def test_financials_and_claims_translate_without_changing_raw_sources(self):
        run = {'id':'a','created':'2026-05-10', 'report': {
            'client':{'summary':'Reported €8 million.'}, 'excerpts':[{'text':'Original €8 million.'}],
            'dossier':{'currency':'EUR','facts':[{'unit':'EUR','value':8},{'unit':'shares','value':14}]},
            'financials':{'currency':'EUR','history':[{'revenue':8,'free_cash_flow':2,'net_margin':.5,'diluted_shares':14}],
                'metrics':[{'unit':'ratio','value':.5},{'unit':'EUR','value':2}],
                'valuation':{'currency':'EUR','cash_flow':4,'shares':14,
                    'scenarios':{'base':{'value_per_share':20,'growth':.05}},
                    'sensitivity':[{'value_per_share':16,'discount':.12}]}}}}
        saved=deepcopy(run)
        view=usd_view(run,self.rates)['report']
        self.assertEqual(run,saved)
        self.assertEqual(view['client']['summary'],'Reported $10.00 million.')
        self.assertEqual(view['excerpts'],saved['report']['excerpts'])
        self.assertEqual([row['value'] for row in view['dossier']['facts']], [10,14])
        f=view['financials']
        self.assertEqual(f['history'][0],{'revenue':10,'free_cash_flow':2.5,'net_margin':.5,'diluted_shares':14})
        self.assertEqual(f['metrics'],[{'unit':'ratio','value':.5},{'unit':'USD','value':2.5}])
        self.assertEqual(f['valuation']['cash_flow'],5)
        self.assertEqual(f['valuation']['scenarios']['base'],{'value_per_share':25,'growth':.05})
        self.assertEqual(f['valuation']['sensitivity'][0],{'value_per_share':20,'discount':.12})
