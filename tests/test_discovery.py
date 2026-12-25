from dataclasses import replace
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from investment_firm.agents.runtime import ADKRuntime
from investment_firm.companies import CompanyIndex
from investment_firm.config import Settings
from investment_firm.discovery import DiscoveryWorkflow, grounding_evidence, requested_company, verify_candidates
from investment_firm.models import DiscoveryRequest, ResearchRequest
from investment_firm.reporting import markdown
from investment_firm.storage import Store
from investment_firm.workflow import Workflow


class DiscoveryTests(unittest.TestCase):
    def test_common_names_use_verified_listings_without_guessing(self):
        directory = {i: {'title': name, 'ticker': ticker, 'cik_str': cik}
                     for i, (name, ticker, cik) in enumerate([
                         ('APPLE INC.', 'AAPL', 1), ('Apple Hospitality REIT Inc', 'APLE', 2),
                         ('AMAZON COM INC', 'AMZN', 3), ('Alphabet Inc.', 'GOOGL', 4),
                         ('Alphabet Inc.', 'GOOG', 4), ('Acorn Industries Corp', 'ACN', 5),
                         ('ACN Ltd', 'OTH', 6), ('NVIDIA CORP', 'NVDA', 7)])}
        for query, ticker in [('Apple', 'AAPL'), ('please research apple inc.', 'AAPL'),
                              ('Amazon.com', 'AMZN'), ('Amazon', 'AMZN'), ('Nvidia', 'NVDA'),
                              ('$ACN', 'ACN')]:
            self.assertEqual(requested_company(query, directory)['ticker'], ticker)
        for query in ('ACN', 'Alphabet'):
            with self.assertRaisesRegex(ValueError, 'Multiple SEC listings'):
                requested_company(query, directory)
        for query in ('App', 'Google', 'Find companies that supply Apple'):
            self.assertIsNone(requested_company(query, directory))
        index = CompanyIndex(directory)
        for query, symbols in [('App', ['AAPL', 'APLE']), ('Google', ['GOOGL', 'GOOG']),
                               ('Alphabet', ['GOOGL', 'GOOG']), ('Unknown company', [])]:
            match, choices = index.match(query, suggest=True)
            self.assertIsNone(match)
            self.assertEqual([r['ticker'] for r in choices], symbols)

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.settings = Settings(data_dir=Path(self.temp.name))
        self.store = Store(self.settings.data_dir)

    def test_text_only_demo_researches_company_without_quote(self):
        flow = DiscoveryWorkflow(self.settings, self.store)
        request = DiscoveryRequest.parse({'description': 'Industrial businesses with recurring demand and durable cash generation.'})
        with patch('socket.create_connection', side_effect=AssertionError('Demo may not access the network')):
            result = flow.execute(flow.submit(request))
        self.assertEqual(result['status'], 'completed', result.get('error'))
        report = result['report']
        self.assertEqual(len(report['candidates']), 1)
        self.assertEqual(report['usage']['model_requests'], 15)
        child = self.store.get(report['children'][0]['run_id'])
        self.assertEqual(child['request']['discovery_id'], result['id'])
        self.assertIsNone(child['request']['price'])
        self.assertEqual(child['request']['price_date'], '')
        self.assertEqual(child['report']['decision'], 'research_only')
        self.assertTrue(all(item['margin_of_safety'] is None for item in child['report']['financials']['valuation']['scenarios'].values()))
        self.assertIn('Company discovery', markdown(report))
        self.assertIn('Research-only: no share price', markdown(child['report']))

    def test_search_without_grounding_never_starts_company_research(self):
        flow = DiscoveryWorkflow(self.settings, self.store)
        request = DiscoveryRequest.parse({'description': 'Interesting industrial companies with strong cash flow.'})
        with patch.object(ADKRuntime, 'search_companies', return_value={'text': 'ACME looks attractive', 'grounding': {}}):
            result = flow.execute(flow.submit(request))
        self.assertEqual(result['status'], 'failed')
        self.assertIn('no source-linked', result['error'])
        self.assertFalse(result['report']['children'])

    def test_quota_error_has_actionable_message_and_no_company_jobs(self):
        class QuotaError(Exception):
            code = 429
        flow = DiscoveryWorkflow(self.settings, self.store)
        req = DiscoveryRequest.parse({'description': 'Industrial companies with recurring demand.'})
        with patch.object(ADKRuntime, 'search_companies', side_effect=QuotaError('provider quota exhausted')):
            run = flow.execute(flow.submit(req))
        self.assertEqual(run['status'], 'failed')
        self.assertIn('OpenRouter quota exhausted (HTTP 429)', run['error'])
        self.assertFalse(run['report']['children'])

    def test_shared_budget_is_not_reset_for_child_report(self):
        flow = DiscoveryWorkflow(replace(self.settings, max_calls=3), self.store)
        request = DiscoveryRequest.parse({'description': 'Companies producing essential industrial parts.'})
        result = flow.execute(flow.submit(request))
        self.assertEqual(result['status'], 'incomplete')
        self.assertEqual(result['report']['usage']['model_requests'], 3)
        self.assertEqual(result['report']['children'][0]['status'], 'incomplete')

    def test_research_only_followup_preserves_no_quote(self):
        workflow = Workflow(self.settings, self.store)
        req = ResearchRequest.parse({'research_only': True})
        parent = workflow.execute(workflow.submit(req))
        child_req = ResearchRequest.parse(parent['request'] | {'parent_id': parent['id'], 'question': 'Explain customer concentration.'})
        child = workflow.execute(workflow.submit(child_req))
        self.assertEqual(child['report']['version'], 2)
        self.assertIsNone(child['request']['price'])
        self.assertEqual(child['report']['decision'], 'research_only')

    def test_empty_verified_shortlist_is_incomplete_not_success(self):
        flow = DiscoveryWorkflow(self.settings, self.store)
        selection = {'summary': 'No supported matches.', 'criteria': ['Niche businesses'], 'candidates': [], 'limitations': []}
        req = DiscoveryRequest.parse({'description': 'Unusual companies for which there may be no public matches.'})
        with patch.object(ADKRuntime, 'select_companies', return_value=selection):
            run = flow.execute(flow.submit(req))
        self.assertEqual(run['status'], 'incomplete')
        self.assertFalse(run['report']['children'])


class DiscoveryEvidenceTests(unittest.TestCase):
    def test_single_company_requests_require_an_exact_identity(self):
        directory = {'0': {'title': 'ASML HOLDING NV', 'ticker': 'ASMLF', 'cik_str': 937966},
                     '1': {'title': 'ASML HOLDING NV', 'ticker': 'ASML', 'cik_str': 937966}}
        for text in ('ASML', ' asml ', '$ASML', 'ASML Holding N.V.', 'can you do research on ASML Holding NV'):
            req = DiscoveryRequest.parse({'mode': 'live', 'description': text})
            self.assertEqual(requested_company(req.description, directory)['ticker'], 'ASML')
        self.assertEqual(requested_company('ASMLF', directory)['ticker'], 'ASMLF')
        self.assertIsNone(requested_company('Find semiconductor companies like ASML', directory))
        directory['2'] = {'title': 'ASML HOLDING NV', 'ticker': 'OTHER', 'cik_str': 2}
        with self.assertRaisesRegex(ValueError, 'Multiple SEC listings'):
            requested_company('ASML Holding NV', directory)

    def setUp(self):
        self.sources = [{'id': 'web:0', 'url': 'https://example.com', 'title': 'Company filing'}]
        self.evidence = [{'id': 'discovery:1', 'text': 'RealTech manufactures industrial parts.', 'source_ids': ['web:0']}]
        self.directory = {'0': {'ticker': 'REAL', 'title': 'REALTECH INC', 'cik_str': 1},
                          '1': {'ticker': 'REAL.B', 'title': 'REALTECH INC', 'cik_str': 1}}
        self.candidate = {'ticker': 'REAL', 'company': 'RealTech', 'reason': 'Industrial parts business.',
                          'evidence_ids': ['discovery:1'], 'unverified_criteria': ['Cash generation']}

    def verify(self, candidates, evidence=None, limit=3):
        return verify_candidates({'candidates': candidates}, evidence or self.evidence, self.sources, self.directory, limit)

    def test_ticker_identity_valid_and_duplicate_issuer_excluded(self):
        accepted, excluded = self.verify([self.candidate, self.candidate | {'ticker': 'REAL.B'}])
        self.assertEqual(len(accepted), 1)
        self.assertTrue(accepted[0]['identity_verified'])
        self.assertIn('Duplicate', excluded[0]['reason'])

    def test_invalid_ticker_and_citation_excluded(self):
        accepted, excluded = self.verify([self.candidate | {'ticker': 'UNKNOWN'}, self.candidate | {'evidence_ids': ['made-up']}])
        self.assertFalse(accepted)
        self.assertEqual(len(excluded), 2)

    def test_missing_ticker_resolved_from_exact_grounded_company_name(self):
        accepted, excluded = self.verify([self.candidate | {'ticker': ''}])
        self.assertFalse(excluded)
        self.assertEqual(accepted[0]['ticker'], 'REAL')
        self.assertEqual(accepted[0]['ticker_resolution'], 'SEC directory exact company name')

    def test_company_name_resolution_cannot_guess_between_issuers(self):
        self.directory['2'] = {'ticker': 'OTHER', 'title': 'REALTECH CORP', 'cik_str': 2}
        accepted, excluded = self.verify([self.candidate | {'ticker': ''}])
        self.assertFalse(accepted)
        self.assertTrue(excluded)

    def test_filing_cik_proves_identity_when_excerpt_uses_short_brand_name(self):
        self.directory = {'0': {'ticker': 'REAL', 'title': 'REALTECH MANUFACTURING INC', 'cik_str': 1}}
        self.sources[0]['url'] = 'https://www.sec.gov/Archives/edgar/data/1/0001/annual.html'
        accepted, excluded = self.verify([self.candidate | {'ticker': '', 'company': 'RealTech Manufacturing Inc.'}])
        self.assertFalse(excluded)
        self.assertEqual(accepted[0]['ticker'], 'REAL')

    def test_unrelated_filing_cik_cannot_resolve_a_ticker(self):
        self.sources[0]['url'] = 'https://www.sec.gov/Archives/edgar/data/999/0001/annual.html'
        accepted, excluded = self.verify([self.candidate | {'ticker': ''}])
        self.assertFalse(accepted)
        self.assertTrue(excluded)

    def test_unrelated_citation_is_not_a_valid_company_match(self):
        accepted, excluded = self.verify([self.candidate], [{'id': 'discovery:1', 'text': 'Another manufacturer sells machinery.', 'source_ids': ['web:0']}])
        self.assertFalse(accepted)
        self.assertIn('does not identify', excluded[0]['reason'])

    def test_grounding_metadata_extracts_supported_segments_only(self):
        sources, evidence = grounding_evidence({'text': 'RealTech makes parts. Unsupported text.', 'grounding': {
            'grounding_chunks': [{'web': {'uri': 'https://example.com/filing', 'title': 'RealTech'}}],
            'grounding_supports': [{'segment': {'start_index': 0, 'end_index': 21}, 'grounding_chunk_indices': [0]}]}})
        self.assertEqual(sources[0]['url'], 'https://example.com/filing')
        self.assertNotIn('Unsupported', evidence[0]['text'])

    def test_non_https_grounding_cannot_create_evidence(self):
        with self.assertRaisesRegex(ValueError, 'no source-linked'):
            grounding_evidence({'text': 'Unsafe', 'grounding': {'grounding_chunks': [{'web': {'uri': 'javascript:alert(1)'}}],
                'grounding_supports': [{'segment': {'text': 'Unsafe'}, 'grounding_chunk_indices': [0]}]}})

    def test_description_and_limit_validation(self):
        for payload in ({'description': 'short'}, {'description': ' ' * 30}, {'description': 'Valid long description', 'max_companies': True},
                        {'description': 'Valid long description', 'max_companies': 4}, {'description': 'Valid long description', 'ticker': 'REAL'}):
            with self.assertRaises(ValueError):
                DiscoveryRequest.parse(payload)

    def test_research_only_rejects_a_hidden_default_price(self):
        with self.assertRaisesRegex(ValueError, 'omit price'):
            ResearchRequest.parse({'research_only': True, 'price': 25})
