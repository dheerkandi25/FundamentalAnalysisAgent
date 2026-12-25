import unittest

from investment_firm.finance import calculate, discounted_cash_flow
from investment_firm.providers.sec import annual_statements, normalize_facts


def fact(metric, value, end='2025-12-31', start='2025-01-01'):
    return {'id': metric + end, 'metric': metric, 'value': value, 'period_end': end, 'period_start': start}


class FinanceTests(unittest.TestCase):
    def test_constant_cash_flow_matches_perpetuity(self):
        self.assertAlmostEqual(discounted_cash_flow(100, 10, 0, .1, 0), 100)

    def test_invalid_terminal_assumptions_rejected(self):
        for rate, growth in ((.02, .02), (.01, .03), (0, -.01)):
            with self.assertRaises(ValueError):
                discounted_cash_flow(100, 10, .05, rate, growth)

    def test_missing_sbc_is_not_silently_zero(self):
        result = calculate([fact('revenue', 200), fact('operating_cash_flow', 40), fact('capex', 10), fact('diluted_shares', 10)], 25)
        self.assertFalse(result['valuation']['available'])
        self.assertIn('stock_compensation', result['valuation']['missing'])
        self.assertEqual(result['history'][0]['free_cash_flow'], 30)

    def test_period_mismatch_prevents_valuation_and_cash_flow_combination(self):
        facts = [fact('revenue', 200), fact('operating_cash_flow', 40), fact('capex', 10, start='2025-02-01'), fact('stock_compensation', 5), fact('diluted_shares', 10)]
        result = calculate(facts, 25)
        self.assertFalse(result['valuation']['available'])
        self.assertNotIn('free_cash_flow', result['history'][0])

    def test_scenario_math_and_lineage(self):
        facts = [fact('revenue', 200), fact('net_income', 20), fact('operating_cash_flow', 40), fact('capex', 10), fact('stock_compensation', 5), fact('diluted_shares', 10)]
        result = calculate(facts, 25)
        self.assertEqual(result['valuation']['cash_flow'], 25)
        self.assertGreater(result['valuation']['scenarios']['bull']['value_per_share'], result['valuation']['scenarios']['bear']['value_per_share'])
        self.assertEqual(len(result['valuation']['input_ids']), 4)
        self.assertEqual(len(result['valuation']['sensitivity']), 9)


class NormalizationTests(unittest.TestCase):
    def rows(self, rows):
        return {'facts': {'us-gaap': {'Revenues': {'units': {'USD': rows}}}}}

    def row(self, **overrides):
        return {'start': '2025-01-01', 'end': '2025-12-31', 'val': 100, 'form': '10-K', 'filed': '2026-02-01', 'accn': '0000000001-26-000001'} | overrides

    def test_quarters_ytd_and_future_filings_are_excluded(self):
        payload = self.rows([self.row(), self.row(start='2025-10-01', val=30), self.row(start='2025-01-01', end='2025-09-30', val=70), self.row(filed='2027-02-01', val=999)])
        facts, _ = normalize_facts(payload, '0000000001', '2026-12-13')
        self.assertEqual(len(facts), 1)
        self.assertEqual(facts[0]['value'], 100)

    def test_restatement_selected_and_reported(self):
        payload = self.rows([self.row(), self.row(val=90, form='10-K/A', filed='2026-03-01', accn='0000000001-26-000002')])
        facts, warnings = normalize_facts(payload, '0000000001', '2026-12-13')
        self.assertEqual(facts[0]['value'], 90)
        self.assertTrue(warnings)

    def test_missing_unit_not_replaced_by_another_currency(self):
        payload = {'facts': {'us-gaap': {'Revenues': {'units': {'EUR': [self.row()]}}}}}
        facts, _ = normalize_facts(payload, '0000000001', '2026-12-13')
        self.assertEqual(facts, [])

    def test_foreign_filer_keeps_euros_and_excludes_interim_and_usd_values(self):
        def entry(value, **overrides):
            return self.row(form='20-F', val=value) | overrides
        gaap = {
            'Revenues': {'units': {'EUR': [entry(200), entry(201, form='20-F/A', filed='2026-03-01'),
                                           entry(300, form='6-K', filed='2026-04-01'),
                                           entry(500, form='10-K', filed='2026-04-02')]}},
            'NetCashProvidedByUsedInOperatingActivities': {'units': {'EUR': [entry(50)]}},
            'PaymentsToAcquirePropertyPlantAndEquipment': {'units': {'EUR': [entry(12)], 'USD': [entry(95)]}},
            'ShareBasedCompensation': {'units': {'EUR': [entry(3)]}},
            'WeightedAverageNumberOfDilutedSharesOutstanding': {'units': {'shares': [entry(10)]}},
            'Assets': {'units': {'USD': [entry(800)]}},
        }
        form, currency, facts, _ = annual_statements({'facts': {'us-gaap': gaap}}, '1', '2026-12-13',
            {'form': ['6-K', '20-F', '10-K'], 'filingDate': ['2026-04-01', '2026-02-01', '2020-02-01']})
        self.assertEqual((form, currency), ('20-F', 'EUR'))
        self.assertEqual({fact['unit'] for fact in facts}, {'EUR', 'shares'})
        result = calculate(facts, None)
        row = result['history'][0]
        self.assertEqual(row['revenue'], 201)
        self.assertNotIn('assets', row)
        self.assertEqual(row['free_cash_flow'], 38)
        self.assertEqual(result['metrics'][0]['unit'], 'EUR')
        self.assertEqual(result['valuation']['currency'], 'EUR')
        self.assertEqual(result['valuation']['cash_flow'], 35)
        self.assertIsNone(result['valuation']['scenarios']['base']['margin_of_safety'])
        with self.assertRaisesRegex(ValueError, 'USD quote'):
            calculate(facts, 15)
        with self.assertRaisesRegex(ValueError, 'different currencies'):
            calculate(facts + [fact('assets', 80) | {'unit': 'USD'}], None)

    def test_20f_requires_unambiguous_us_gaap_revenue_currency(self):
        recent = {'form': ['20-F'], 'filingDate': ['2026-02-01']}
        row = self.row(form='20-F')
        gaap = {'Revenues': {'units': {'EUR': [row], 'USD': [row]}}}
        with self.assertRaisesRegex(ValueError, 'ambiguous'):
            annual_statements({'facts': {'us-gaap': gaap}}, '1', '2026-12-13', recent)
        with self.assertRaisesRegex(ValueError, 'IFRS'):
            annual_statements({'facts': {'ifrs-full': gaap}}, '1', '2026-12-13', recent)
        del gaap['Revenues']['units']['EUR']
        self.assertEqual(annual_statements({'facts': {'us-gaap': gaap}}, '1', '2026-12-13', recent)[1], 'USD')
        gaap['Revenues']['units'] = {'GBP': [row]}
        self.assertEqual(annual_statements({'facts': {'us-gaap': gaap}}, '1', '2026-12-13', recent)[1], 'GBP')
