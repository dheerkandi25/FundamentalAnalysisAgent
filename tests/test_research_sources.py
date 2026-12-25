"""Offline checks for incremental company research, selection, failure and provenance."""

from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from investment_firm.agents.passages import focused_passages, retrieve_passages
from investment_firm.agents.runtime import ADKRuntime, REVIEW_ROLES
from investment_firm.budget import Budget, BudgetExceeded
from investment_firm.config import Settings
from investment_firm.models import ResearchRequest, DiscoveryRequest
from investment_firm.providers.filings import ExhibitIndex, next_filing
from investment_firm.providers.research import public_query, supplement_web, web_documents
from investment_firm.providers.sec import SECProvider, DIRECTORY_URL
from investment_firm.reporting import markdown
from investment_firm.storage import Store
from investment_firm.workflow import Workflow


def index_row(path, kind='EX-99.1'):
    return (f'<tr><td>2</td><td>Press release</td><td><a href="{path}">{path.split("/")[-1]}</a></td>'
            f'<td>{kind}</td><td>1000</td></tr>')


def search_result(url='https://ir.example.org/call', text='Acme outlook and growth guidance. ' * 8):
    return {'provider': 'groq', 'text': 'Generated narrative must never become evidence.',
            'annotations': [{'type': 'url_citation', 'url_citation': {'url': url, 'content': text}}]}


def recent_filings():
    return {'form': ['8-K', '8-K', '8-K', '10-K'], 'items': ['2.02', '2.03,9.01', '2.02,9.01', ''],
            'filingDate': ['2099-01-01', '2026-07-02', '2026-06-02', '2026-02-14'],
            'primaryDocument': ['future.htm', 'loan.htm', 'earnings.htm', 'annual.htm'],
            'accessionNumber': [f'0000000001-26-00000{i}' for i in range(4)]}


class SourceTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.settings = Settings(data_dir=Path(tmp.name), api_key='test', provider='groq',
                                 sec_user_agent='Tests contact@example.org')
        self.store = Store(self.settings.data_dir)
        self.dossier = {'company': 'Acme Inc', 'ticker': 'ACME', 'documents': [], 'snapshots': [],
                        'annual_form': '10-K', 'as_of': '2026-12-22'}

    def test_only_same_accession_html_exhibits(self):
        base = 'https://www.sec.gov/Archives/edgar/data/1/000000000126000001/'
        parser = ExhibitIndex(base)
        parser.feed(index_row('release.htm') + index_row('/Archives/edgar/data/1/000000000126000001/deck.html', 'EX-99.2')
                    + index_row('https://other.example/evil.htm') + index_row('../other.htm')
                    + index_row('presentation.pdf') + index_row('contract.htm', 'EX-10.1'))
        self.assertEqual(parser.exhibits, {base + 'release.htm': 'EX-99.1', base + 'deck.html': 'EX-99.2'})

    def test_question_changes_filing_choice_without_reusing_or_looking_ahead(self):
        choose = lambda questions, seen: next_filing(recent_filings(), self.dossier, questions, seen)
        self.assertEqual(choose([], set())[-1], 'earnings.htm')
        self.assertEqual(choose(['Check debt maturities'], set())[-1], 'loan.htm')
        self.assertEqual(choose(['Check debt maturities'], {'0000000001-26-000001'})[-1], 'earnings.htm')
        self.assertIsNone(choose([], {'0000000001-26-000001', '0000000001-26-000002'}))

    def test_expansion_handles_unavailable_index_and_respects_deadline(self):
        provider = SECProvider(self.settings, self.store)
        provider.recent = recent_filings()
        self.dossier.update(cik='1', warnings=[])
        with patch.object(provider, 'fetch', side_effect=['<p>Issuer disclosure</p>', RuntimeError('timeout')]):
            note = provider.expand(self.dossier, [], lambda *_: None)
        self.assertIn('index', note)
        self.assertEqual(len(self.dossier['documents']), 1)
        with patch.object(provider, 'fetch', side_effect=BudgetExceeded('stop')):
            with self.assertRaises(BudgetExceeded):
                provider.expand(self.dossier, [], lambda *_: None)

    def test_web_excerpts_need_issuer_https_and_provider_text(self):
        for result in [search_result('http://ir.example.org'), search_result('https://a@ir.example.org'),
                       search_result('https://[bad'), search_result(text=''), search_result(text='Other issuer ' * 20),
                       {'text': 'Acme outlook', 'annotations': [None]}]:
            self.assertFalse(web_documents(result, self.dossier, 'test', self.store))
        good = search_result()
        good['annotations'] *= 2
        docs = web_documents(good, self.dossier, 'test', self.store)
        self.assertEqual(len(docs), 1)
        self.assertNotIn('Generated', docs[0]['text'])
        self.assertIsNone(docs[0]['filed'])
        self.assertTrue((self.store.root / 'sources' / docs[0]['snapshot']).is_file())
        self.dossier['documents'].extend(docs)
        self.assertEqual(web_documents(good, self.dossier, 'test', self.store), [])

    def test_public_topics_and_limits(self):
        query = public_query(self.dossier, ['My private mandate 987: debt maturities'], [])
        self.assertIn('debt maturities', query)
        self.assertNotIn('private', query)
        self.assertNotIn('987', query)
        runtime = ADKRuntime('live', self.settings, Budget(self.settings))
        with patch.object(runtime, 'search_evidence', side_effect=ValueError('sensitive error')) as search:
            run = lambda history: supplement_web(self.dossier, runtime, self.store, [], history, lambda *_: None)
            self.assertNotIn('sensitive', run([])['web_note'])
            self.assertIn('limit', run([{'web_query': 'q1'}, {'web_query': 'q2'}])['web_note'])
            runtime.budget.calls = self.settings.max_calls - 7
            self.assertIn('Skipped', run([])['web_note'])
            self.assertEqual(search.call_count, 1)

    def test_recent_guidance_beats_old_keyword_density_and_survives_short_preview(self):
        old = dict(id='old', form='20-F', title='Annual', url='sec', filed='2026-01-01',
                   text='Expect revenue of €10 million. Growth outlook, guidance and demand. ' * 10)
        update = dict(id='new', form='6-K', exhibit='EX-99.1', title='Release', url='sec',
                      source_type='SEC exhibit', filed='2026-07-01',
                      text='Introductory text. ' * 44 + 'Updated full-year guidance expects revenue of €14 million.')
        questions = ['Latest growth and demand outlook?']
        chosen = retrieve_passages([old, update], questions)
        preview = focused_passages(chosen, questions, 'researcher')[0]
        self.assertEqual(preview['document_id'], 'new')
        self.assertIn('€14 million', preview['text'][:250])
        self.assertEqual(chosen[0]['text'], update['text'])

    def test_web_control_contract_and_demo_isolation(self):
        for request, data in [(ResearchRequest, {}), (DiscoveryRequest, {'description': 'Fictional businesses'})]:
            with self.assertRaises(ValueError):
                request.parse(data | {'web_research': 'yes'})
            self.assertFalse(request.parse(data).web_research)
        flow = Workflow(self.settings, self.store)
        with patch.object(ADKRuntime, 'search_evidence') as search, patch.object(SECProvider, 'fetch') as fetch:
            run = flow.execute(flow.submit(ResearchRequest.parse({'web_research': True})))
            self.assertEqual(run['status'], 'completed')
            search.assert_not_called()
            fetch.assert_not_called()

    def test_short_prompt_pairs_new_outlook_with_annual_risks(self):
        annual = dict(id='annual', form='20-F', title='Report', url='sec', filed='2026-01-01',
                      text='Expect revenue growth and demand. ' * 60 +
                      'New tariffs could harm customer demand and disrupt supplies.')
        release = dict(id='quarter', form='6-K', exhibit='EX-99.1', source_type='SEC exhibit',
                       title='Release', url='sec', filed='2026-07-01',
                       text='Full-year 2026 guidance expects growth in demand and €25 million revenue.')
        cover = release | {'source_type': 'SEC filing', 'exhibit': None, 'id': 'cover'}
        questions = ['What is the growth guidance and what risks affect demand?']
        selected = retrieve_passages([annual, cover, release], questions)
        short = focused_passages(selected, questions, 'researcher')[:2]
        self.assertIn('€25 million', short[0]['text'][:250])
        self.assertIn('tariffs', short[1]['text'][:250])

    def test_live_workflow_adds_new_sources_to_followup_round(self):
        recent = recent_filings()
        def fetch(url, as_json=True):
            if url == DIRECTORY_URL:
                return {'0': {'title': 'ACME Inc', 'ticker': 'ACME', 'cik_str': 1}}
            if '/submissions/' in url:
                return {'filings': {'recent': recent}}
            if '/companyfacts/' in url:
                annual = {'start': '2025-01-01', 'end': '2025-12-31', 'val': 100, 'form': '10-K',
                          'filed': '2026-02-14', 'accn': recent['accessionNumber'][-1]}
                return {'facts': {'us-gaap': {'Revenues': {'units': {'USD': [annual]}}}}}
            if url.endswith('-index.html'):
                return index_row('earnings-release.htm') if '26000002' in url else ''
            return '<p>' + url + ' Disclosures about debt maturities and financial risk. ' * 8 + '</p>'

        findings = {'summary': 'Evidence reviewed.', 'recommendation': 'no_decision', 'claims': [],
                    'unresolved': [], 'questions': [], 'thesis_breakers': []}
        seen = []
        def review(context, known, record):
            seen.append(context)
            for role in REVIEW_ROLES:
                result = findings | {'role': role}
                if role == 'lead_analyst' and len(seen) == 1:
                    result['questions'] = [{'question': 'What debt maturities are due?', 'priority': 'critical',
                                            'reason': 'Liquidity', 'acceptance_criteria': 'Check debt.'}]
                record(role, result)
        flow = Workflow(self.settings, self.store)
        with patch.object(SECProvider, 'fetch', side_effect=fetch), \
             patch.object(ADKRuntime, 'search_evidence', side_effect=[search_result(), search_result('https://ir.example.org/debt', 'Acme debt maturities. ' * 8)]) as search, \
             patch.object(ADKRuntime, 'generate', return_value=findings), \
             patch.object(ADKRuntime, 'review', side_effect=review), \
             patch('investment_firm.providers.sec.utc_now', return_value='2026-12-23T00:00:00+00:00'):
            run = flow.execute(flow.submit(ResearchRequest.parse({'mode': 'live', 'ticker': 'ACME',
                                                                  'question': 'Find the latest earnings call transcript.',
                                                                  'research_only': True, 'web_research': True})))
        self.assertIsNone(run['error'])
        self.assertEqual(search.call_count, 2)
        self.assertIn('debt maturities', search.call_args.args[0])
        self.assertEqual(len(seen), 2)
        self.assertTrue(any('EX-99.1' in item['title'] for item in seen[0]['excerpts']))
        self.assertTrue(any('loan.htm' in item['url'] for item in seen[1]['excerpts']))
        self.assertTrue(any(item['url'].endswith('/debt') for item in seen[1]['excerpts']))
        report = run['report']
        self.assertEqual(len(report['source_rounds'][1]['new_document_ids']), 2)
        self.assertEqual(report['financials']['history'][-1]['revenue'], 100)
        self.assertIn('Sources by research round', markdown(report))
        self.assertIn('https://ir.example.org/debt', markdown(report))
        self.assertTrue(all('text' not in doc for doc in report['dossier']['documents']))
