"""Offline regression checks for the on-demand researcher and Groq review path."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from investment_firm.agents.compact import compact_context, for_role
from investment_firm.agents.requests import check_evidence, dispatch, relevant_specialists
from investment_firm.agents.runtime import ADKRuntime, REVIEW_ROLES
from investment_firm.agents.passages import retrieve_passages, focused_passages
from investment_firm.providers.research import search_gaps, public_query
from investment_firm.providers.sec import SECProvider, normalize_facts
from investment_firm.budget import Budget
from investment_firm.config import Settings
from investment_firm.finance import calculate
from investment_firm.storage import Store


class TargetedResearchTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.settings = Settings(data_dir=Path(temp.name), provider='groq')
        self.model = ADKRuntime('live', self.settings, Budget(self.settings))
        self.store = Store(self.settings.data_dir)
        self.company = {'ticker': 'ACME', 'company': 'Acme Inc', 'documents': [], 'snapshots': [], 'facts': []}

    def test_productive_assets_fallback_preserves_scope_and_never_adds_the_two_tags(self):
        row = {'form': '10-K', 'start': '2025-01-01', 'end': '2025-12-31', 'filed': '2026-02-01', 'accn': '1'}
        tags = {tag: {'units': {'USD': [row | {'val': value}]}} for tag, value in [
            ('Revenues', 500), ('NetCashProvidedByUsedInOperatingActivities', 65),
            ('PaymentsToAcquireProductiveAssets', 12)]}
        def load():
            return normalize_facts({'facts': {'us-gaap': tags}}, '1', '2026-12-01')
        facts, warnings = load()
        self.assertIn('intangibles', warnings[0])
        self.assertEqual(calculate(facts, None)['history'][0]['free_cash_flow'], 53)
        tags['PaymentsToAcquirePropertyPlantAndEquipment'] = {'units': {'USD': [row | {'val': 8}]}}
        facts, warnings = load()
        self.assertFalse(warnings)
        self.assertEqual([r['value'] for r in facts if r['metric'] == 'capex'], [8])

    def test_lookups_retain_requested_periods_without_searching(self):
        self.company['facts'] = [
            dict(id=str(y), period_end=f'{y}-12-31', filed=f'{y+1}-01-31', metric='capex', value=10, unit='USD')
            for y in range(2020, 2026)]
        data = {'metrics': [], 'latest_period': '2025-12-31'}
        questions = ['What was capex in FY2021?']
        checks = check_evidence(questions, self.company, data, [])
        self.assertEqual(checks[0]['evidence_ids'], ['2021'])
        with patch.object(self.model, 'search_evidence') as search:
            self.assertEqual(search_gaps(self.company, self.model, self.store, questions, checks, [], print), [])
            search.assert_not_called()
        payload = compact_context(dict(facts=self.company['facts'], evidence_checks=checks), {}, periods=1)
        self.assertEqual([r[0] for r in payload['facts']['annual_series']['capex']['rows']], ['2021', '2025'])
        for q in ('What was maintenance capex in 2021?', 'What was capex from FY2018 to FY2024?'):
            self.assertEqual(check_evidence([q], self.company, data, [])[0]['status'], 'needs_search')

    def test_distinct_questions_get_distinct_evidence_and_only_missing_detail_uses_web(self):
        docs = [
            dict(id='a', title='Annual', form='20-F', filed='2026-02-01', url='sec1',
                 text='Export restrictions could harm customer demand and supply.'),
            dict(id='b', title='Recent', form='6-K', filed='2026-07-01', url='sec2',
                 text='Full-year guidance expects revenue of $25 million.'),
        ]
        self.company['documents'] = docs
        questions = ['What is the latest guidance?', 'What material risks affect demand?',
                     'What is the order outlook for the new product segment?']
        excerpts = retrieve_passages(docs, questions)
        for role in ('researcher', 'lead_analyst'):
            view = focused_passages(excerpts, questions, role)
            self.assertEqual([p['document_id'] for p in view[:2]], ['b', 'a'])
        checks = check_evidence(questions, self.company, {'metrics': []}, excerpts)
        self.assertEqual([c['status'] for c in checks], ['recent_outlook', 'annual_risk', 'needs_search'])
        with patch.object(self.model, 'search_evidence', return_value={'annotations': []}) as search:
            one = search_gaps(self.company, self.model, self.store, questions, checks, [], lambda *_: None)
            self.assertEqual(len(one), 1)
            self.assertEqual(one[0]['question_index'], 2)
            self.assertIn('segment', search.call_args.args[0])
            self.assertEqual(search.call_count, 1)

    def test_term_selection_and_duplicate_query_suppression(self):
        self.company['documents'] = [{'form': '10-K', 'text': 'ZetaPlus is a product. ZetaPlus sales increased.'}]
        q = ['My PrivatePlan998 asks about the ZetaPlus product.']
        query = public_query(self.company, q, [])
        self.assertIn('ZetaPlus', query)
        self.assertNotIn('PrivatePlan', query)
        self.assertIsNone(public_query(self.company, q, [query]))

    def test_broad_initial_review_and_expensive_prior_call_both_skip_web(self):
        questions = ['What is the guidance?', 'What debt is due?']
        checks = [{'status': 'needs_search', 'question_index': i} for i in range(2)]
        def costly(query):
            self.model.budget.input_tokens += 38000
            return {'annotations': []}
        with patch.object(self.model, 'search_evidence', side_effect=costly) as search:
            args = (self.company, self.model, self.store, questions, checks, [], lambda *_: None)
            self.assertEqual(search_gaps(*args, initial=True), [])
            search.assert_not_called()
            calls = search_gaps(*args)
            self.assertEqual(calls[0]['input_tokens'], 38000)
            self.assertIn('token threshold', calls[1]['web_note'])
            self.assertEqual(search.call_count, 1)

    def test_hedging_statement_does_not_count_as_earnings_guidance(self):
        filing = {'id': 'q1', 'form': '10-Q', 'filed': '2026-04-01',
                  'text': 'Current earnings include $4 million. We expect to reclassify $7 million of hedges to revenue.'}
        result = check_evidence(['Latest earnings guidance?'], self.company, {'metrics': []}, [filing])
        self.assertEqual(result[0]['status'], 'needs_search')

    def test_followup_skips_unrelated_reviewers_and_runs_both_checks(self):
        lead = {'questions': [], 'unresolved': ['Please check debt maturities.']}
        self.assertEqual(relevant_specialists(dispatch(lead)), ['financial_health'])
        carried = {'business_quality': {}, 'valuation': {}}
        with patch.object(self.model, '_execute', return_value={}) as execute:
            self.model.review({'specialists': carried}, {'source:1'})
        self.assertEqual(execute.call_args.args[0], ('financial_health', 'challenger', 'lead_analyst'))

    def test_directed_prompt_keeps_key_facts_and_excludes_unrelated_series(self):
        context = {'mandate': 'Keep me.', 'questions_to_research': ['Review demand.'],
                   'facts': [{'metric': key, 'id': key} for key in ('revenue', 'assets', 'net_income')]}
        brief = for_role(context, 'business_quality')
        self.assertEqual([f['id'] for f in brief['facts']], ['revenue', 'net_income'])
        self.assertEqual(brief['mandate'], 'Keep me.')
        self.assertEqual(len(context['facts']), 3)

    def test_only_bad_citation_review_is_restarted(self):
        class InvalidClaim(Exception):
            status_code = 400
        calls, recorded = [], []
        async def execute(roles, context, ids, record):
            calls.append(roles)
            if len(calls) == 1:
                for role in REVIEW_ROLES[:3]:
                    record(role, {'summary': 'previously verified'})
                raise InvalidClaim('evidence_ids minItems: got 0, want 1')
            self.assertEqual(set(context['specialists']), set(REVIEW_ROLES[:3]))
            for role in roles:
                record(role, {'summary': 'reviewed'})
            return {role: {} for role in roles}
        with patch.object(self.model, '_execute', side_effect=execute):
            self.model.review({}, {'fact:1'}, lambda role, report: recorded.append(role))
        self.assertEqual(calls, [REVIEW_ROLES, ('challenger', 'lead_analyst')])
        self.assertEqual(recorded, list(REVIEW_ROLES))

    def test_no_retry_of_quota_errors(self):
        with patch.object(self.model, '_execute', side_effect=RuntimeError('quota exhausted')) as execute:
            with self.assertRaises(RuntimeError):
                self.model.review({}, {'fact:1'})
        self.assertEqual(execute.call_count, 1)

    def test_prior_filing_reused_by_exact_url_and_digest_only(self):
        url = 'https://www.sec.gov/Archives/edgar/data/1/000000000126000001/annual.htm'
        snap = self.store.snapshot(b'Annual disclosure', url, 'text/html')
        web = self.store.snapshot(b'Search provider excerpt', url, 'application/json')
        key = self.store.create({'mode': 'live', 'ticker': 'ACME'})
        self.store.update(key, 'completed', {'dossier': {'snapshots': [web, snap]}})
        provider = SECProvider(self.settings, self.store)
        provider.cached = self.store.filing_cache('ACME')
        with patch('investment_firm.providers.sec.urlopen', side_effect=AssertionError('network')):
            self.assertEqual(provider.fetch(url, as_json=False), 'Annual disclosure')
            self.assertTrue(provider.snapshots[0]['reused'])
            (self.store.root / 'sources' / snap['sha256']).write_bytes(b'changed')
            with self.assertRaises(AssertionError):
                provider.fetch(url, as_json=False)

    def test_proxy_and_prior_report_are_loaded_only_when_requested(self):
        provider = SECProvider(self.settings, self.store)
        provider.deferred = [('DEF 14A', '2026-02-01', '1', 'proxy'), ('10-K', '2025-02-01', '2', 'prior')]
        self.company.update(annual_form='10-K', warnings=[])
        with patch.object(provider, 'read_document') as read:
            provider.expand(self.company, [], lambda *_: None)
            read.assert_not_called()
            provider.expand(self.company, ['Executive incentives'], lambda *_: None)
            self.assertEqual(read.call_args.args[6], 'proxy')
            provider.expand(self.company, ['Compare prior years'], lambda *_: None)
            self.assertEqual(read.call_args.args[6], 'prior')
