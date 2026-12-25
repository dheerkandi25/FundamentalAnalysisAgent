from hashlib import sha256
import http.client
import json
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from investment_firm.config import Settings
from investment_firm.agents.runtime import ADKRuntime, REVIEW_ROLES
from investment_firm.providers.sec import DIRECTORY_URL, SECProvider
from investment_firm.server import create_server
from investment_firm.storage import Store


class ServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.settings = Settings(data_dir=Path(cls.temp.name), api_key='test-secret-must-not-leak', sec_user_agent='Test contact@example.com')
        cls.store = Store(cls.settings.data_dir)
        cls.server = create_server(cls.settings, cls.store, port=0)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.server.worker_pool.shutdown(wait=True)
        cls.temp.cleanup()

    def request(self, method, path, body=None, headers=None):
        conn = http.client.HTTPConnection('127.0.0.1', self.server.server_port, timeout=5)
        self.addCleanup(conn.close)
        data = json.dumps(body) if body is not None else None
        conn.request(method, path, data, headers={'Content-Type': 'application/json'} | (headers or {}))
        response = conn.getresponse()
        return response.status, dict(response.getheaders()), response.read()

    def wait_run(self, run_id):
        for _ in range(100):
            status, _, body = self.request('GET', f'/api/runs/{run_id}')
            self.assertEqual(status, 200)
            run = json.loads(body)
            if run['status'] in ('completed', 'incomplete', 'failed', 'interrupted'):
                return run
            time.sleep(.02)
        self.fail('Local demo did not finish in time.')

    def test_assets_and_no_secret_in_config(self):
        status, headers, body = self.request('GET', '/')
        self.assertEqual(status, 200)
        self.assertIn(b'Research Workbench', body)
        self.assertIn(b'Describe the companies I want', body)
        self.assertIn(b'Company name', body)
        self.assertNotIn(b'I already have a ticker', body)
        self.assertNotIn(b'demo', body.lower())
        self.assertNotIn(b'name="mode"', body)
        self.assertIn("script-src 'self'", headers['Content-Security-Policy'])
        status, _, body = self.request('GET', '/api/config')
        self.assertEqual(status, 200)
        self.assertNotIn(self.settings.api_key.encode(), body)
        self.assertTrue(json.loads(body)['live_ready'])
        self.assertEqual(json.loads(body)['default_mode'], 'live')
        with patch.object(Settings, 'require_live', side_effect=ValueError('Credentials missing.')):
            _, _, unconfigured_body = self.request('GET', '/api/config')
        self.assertFalse(json.loads(unconfigured_body)['live_ready'])
        self.assertEqual(json.loads(unconfigured_body)['default_mode'], 'live')
        self.assertEqual(json.loads(unconfigured_body)['live_error'], 'Credentials missing.')
        for path in ('/app.js', '/charts.js', '/style.css'):
            self.assertEqual(self.request('GET', path)[0], 200)

    def test_company_lookup_is_cached_and_only_clear_names_start_research(self):
        directory = {
            '0': {'ticker': 'AAPL', 'title': 'Apple Inc.', 'cik_str': 320193},
            '1': {'ticker': 'APLE', 'title': 'Apple Hospitality REIT, Inc.', 'cik_str': 1418121},
            '2': {'ticker': 'MSFT', 'title': 'MICROSOFT CORP', 'cik_str': 789019},
        }
        with patch.object(SECProvider, 'fetch', return_value=directory) as fetch, \
             patch('investment_firm.server.Workflow.submit', return_value='a' * 32) as submit, \
             patch('investment_firm.server.Workflow.execute'):
            for name in ('Apple', 'apple inc.', 'AAPL', 'APPLE'):
                status, _, body = self.request('POST', '/api/companies/lookup', {'company': name})
                self.assertEqual(status, 200)
                self.assertEqual(json.loads(body)['match']['ticker'], 'AAPL')
            args = {'mode': 'live', 'research_only': True, 'question': 'Assess cash flow.'}
            for name, count in (('Appl', 2), ('No such issuer', 0)):
                status, _, body = self.request('POST', '/api/runs', args | {'company': name})
                self.assertEqual(status, 400)
                self.assertEqual(len(json.loads(body)['choices']), count)
            submit.assert_not_called()
            status, _, body = self.request('POST', '/api/runs', args | {'company': 'Microsoft'})
            self.assertEqual(status, 202)
            self.assertEqual(submit.call_args.args[0].ticker, 'MSFT')
            self.assertEqual(submit.call_args.args[0].question, args['question'])
            fetch.assert_called_once_with(DIRECTORY_URL)

    def test_saved_research_home_metadata(self):
        _, _, body = self.request('POST', '/api/runs', {'mode': 'demo', 'research_only': True})
        run = self.wait_run(json.loads(body)['id'])
        status, _, body = self.request('GET', '/api/runs')
        self.assertEqual(status, 200)
        summary = next(row for row in json.loads(body)['runs'] if row['id'] == run['id'])
        self.assertEqual(summary['company'], run['report']['dossier']['company'])
        self.assertEqual(summary['latest_period'], run['report']['financials']['latest_period'])
        self.assertNotIn('report', summary)
        status, _, body = self.request('GET', '/api/runs?mode=live')
        self.assertEqual(status, 200)
        self.assertNotIn(run['id'], [row['id'] for row in json.loads(body)['runs']])

    def test_async_demo_followup_exports_and_source_integrity(self):
        status, _, body = self.request('POST', '/api/runs', {'ticker': 'ACME', 'mode': 'demo', 'price': 25})
        self.assertEqual(status, 202)
        run = self.wait_run(json.loads(body)['id'])
        self.assertEqual(run['status'], 'completed', run['error'])
        status, _, body = self.request('GET', f'/api/runs/{run["id"]}/report.md')
        self.assertEqual(status, 200)
        self.assertIn(b'FICTIONAL DEMO', body)
        status, _, body = self.request('GET', f'/api/runs/{run["id"]}/report.json')
        self.assertEqual(json.loads(body)['decision'], 'watchlist')
        digest = run['report']['dossier']['snapshots'][0]['sha256']
        status, headers, body = self.request('GET', f'/api/runs/{run["id"]}/sources/{digest}')
        self.assertEqual(status, 200)
        self.assertEqual(sha256(body).hexdigest(), digest)
        self.assertEqual(headers['Content-Type'], 'application/octet-stream')
        self.assertEqual(self.request('GET', f'/api/runs/{run["id"]}/sources/{"0" * 64}')[0], 404)
        status, _, body = self.request('POST', f'/api/runs/{run["id"]}/followup', {'question': 'How concentrated are customers?'})
        self.assertEqual(status, 202)
        child = self.wait_run(json.loads(body)['id'])
        self.assertEqual(child['report']['version'], 2)
        self.assertEqual(child['report']['parent_id'], run['id'])

    def test_invalid_inputs_and_cross_origin_requests(self):
        self.assertEqual(self.request('POST', '/api/runs', {'ticker': 'MSFT', 'mode': 'demo'})[0], 400)
        self.assertEqual(self.request('POST', '/api/runs', [], {})[0], 400)
        self.assertEqual(self.request('POST', '/api/runs', {'unexpected': True})[0], 400)
        self.assertEqual(self.request('POST', '/api/runs', {}, {'Origin': 'https://unrelated.example'})[0], 403)
        self.assertEqual(self.request('GET', '/api/config', headers={'Host': 'unrelated.example'})[0], 403)
        self.assertEqual(self.request('GET', '/../../.env')[0], 404)

    def test_live_failure_is_preserved_without_demo_fallback(self):
        with patch('investment_firm.workflow.SECProvider.load', side_effect=RuntimeError('Live source unavailable.')), \
             patch('investment_firm.workflow.demo_dossier') as demo:
            status, _, body = self.request('POST', '/api/runs', {'ticker': 'MSFT', 'mode': 'live', 'research_only': True})
            self.assertEqual(status, 202)
            run = self.wait_run(json.loads(body)['id'])
        demo.assert_not_called()
        self.assertEqual(run['request']['mode'], 'live')
        self.assertEqual(run['report']['provider'], self.settings.provider)
        self.assertEqual(run['status'], 'failed')
        self.assertIn('Live source unavailable', run['error'])

    def test_text_discovery_endpoint_and_linked_company_reports(self):
        status, _, body = self.request('POST', '/api/runs', {'kind': 'discovery', 'mode': 'demo',
            'description': 'Find essential industrial component companies with recurring demand.'})
        self.assertEqual(status, 202)
        run = self.wait_run(json.loads(body)['id'])
        self.assertEqual(run['status'], 'completed', run['error'])
        self.assertEqual(run['report']['kind'], 'discovery')
        child_id = run['report']['children'][0]['run_id']
        status, _, body = self.request('GET', f'/api/runs/{child_id}')
        self.assertEqual(json.loads(body)['report']['decision'], 'research_only')
        status, _, body = self.request('GET', f'/api/runs/{run["id"]}/report.md')
        self.assertEqual(status, 200)
        self.assertIn(b'Company discovery', body)
        status, headers, _ = self.request('GET', f'/api/runs/{run["id"]}/search-widget')
        self.assertEqual(status, 200)
        self.assertIn("default-src 'none'", headers['Content-Security-Policy'])
        self.assertIn('sandbox', headers['Content-Security-Policy'])
        status, _, body = self.request('POST', f'/api/runs/{run["id"]}/followup', {'question': 'More research'})
        self.assertEqual(status, 400)
        self.assertIn('Open a company report', json.loads(body)['error'])

    def test_asml_from_either_form_uses_sec_and_preserves_euros(self):
        recent = {'form': ['6-K', '20-F', '20-F'], 'filingDate': ['2026-07-15', '2026-02-25', '2025-03-05'],
                  'primaryDocument': ['interim.htm', 'latest.htm', 'older.htm'],
                  'accessionNumber': ['0000000001-26-000003', '0000000001-26-000002', '0000000001-25-000001']}
        def fetch(url, as_json=True):
            if url == DIRECTORY_URL:
                return {'0': {'title': 'ASML HOLDING NV', 'ticker': 'ASML', 'cik_str': 937966}}
            if '/submissions/' in url:
                return {'filings': {'recent': recent}}
            if '/companyfacts/' in url:
                tags = {}
                for tag, value in [('Revenues', 100), ('PaymentsToAcquirePropertyPlantAndEquipment', 5),
                                   ('NetCashProvidedByUsedInOperatingActivities', 25), ('ShareBasedCompensation', 3),
                                   ('WeightedAverageNumberOfDilutedSharesOutstanding', 10)]:
                    unit = 'shares' if 'Shares' in tag else 'EUR'
                    tags[tag] = {'units': {unit: [{'form': '20-F', 'filed': '2026-02-25', 'val': value,
                        'start': '2025-01-01', 'end': '2025-12-31', 'accn': recent['accessionNumber'][1]}]}}
                return {'facts': {'us-gaap': tags}}
            if url.endswith('/older.htm'):
                raise RuntimeError('SEC document exceeds the 32 MB ingestion limit.')
            self.assertFalse(as_json)
            return '<p>Financial risk and liquidity</p>' + url

        output = {'summary': 'Reviewed the supplied statements.', 'claims': [], 'questions': [],
                  'recommendation': 'no_decision', 'thesis_breakers': [], 'unresolved': []}
        def review(context, known, record):
            for role in REVIEW_ROLES:
                record(role, output | {'role': role})

        with patch.object(SECProvider, 'fetch', side_effect=fetch), \
             patch.object(ADKRuntime, 'search_companies') as search, \
             patch.object(ADKRuntime, 'select_companies') as selector, \
             patch.object(ADKRuntime, 'generate', return_value=output), \
             patch.object(ADKRuntime, 'review', side_effect=review), \
             patch('investment_firm.workflow.utc_now', return_value='2026-12-20T00:00:00+00:00'), \
             patch('investment_firm.providers.sec.utc_now', return_value='2026-12-20T00:00:00+00:00'):
            for query in ({'ticker': 'ASML', 'research_only': True},
                          {'kind': 'discovery', 'description': 'ASML'},
                          {'kind': 'discovery', 'description': 'can you do research on ASML Holding NV'}):
                status, _, body = self.request('POST', '/api/runs', query | {'mode': 'live'})
                self.assertEqual(status, 202)
                run = self.wait_run(json.loads(body)['id'])
                if 'kind' in query:
                    self.assertTrue(run['report']['direct_match'])
                    self.assertEqual(len(run['report']['children']), 1)
                    run = self.wait_run(run['report']['children'][0]['run_id'])
                self.assertEqual(run['status'], 'completed', run['error'])
                self.assertEqual(run['request']['ticker'], 'ASML')
                _, _, live_history = self.request('GET', '/api/runs?mode=live')
                self.assertIn(run['id'], [row['id'] for row in json.loads(live_history)['runs']])
                self.assertEqual(run['report']['decision'], 'research_only')
                self.assertEqual(run['report']['financials']['currency'], 'EUR')
                self.assertNotIn('32 MB', ' '.join(run['report']['limitations']))
                self.assertFalse(any(doc['url'].endswith('/older.htm') for doc in run['report']['dossier']['documents']))
                self.assertEqual([x['form'] for x in run['report']['dossier']['documents']], ['6-K', '20-F'])
                status, _, body = self.request('GET', f'/api/runs/{run["id"]}/report.md')
                self.assertEqual(status, 200)
                self.assertIn(b'Amounts in EUR', body)
                self.assertIn(b'| base | EUR ', body)
                self.assertNotIn(b'| base | $', body)
                path = f'/api/runs/{run["id"]}'
                with patch('investment_firm.server.ReferenceRates.for_report',
                           return_value={'date': '2026-12-18', 'rate': '1.25'}):
                    status, _, body = self.request('GET', path + '?currency=USD')
                    self.assertEqual(status, 200)
                    report = json.loads(body)['report']
                    self.assertEqual(report['financials']['currency'], 'USD')
                    row = report['financials']['history'][-1]
                    self.assertEqual(row['revenue'], 125)
                    self.assertEqual(row['diluted_shares'], 10)
                    status, _, body = self.request('GET', path + '/report.json?currency=USD')
                    self.assertEqual(status, 200)
                    self.assertEqual(json.loads(body), report)
                    status, _, body = self.request('GET', path + '/report.md?currency=USD')
                    self.assertEqual(status, 200)
                    self.assertIn(b'Amounts in USD', body)
                    self.assertIn(b'1.25 USD per EUR', body)
                    self.assertIn(b'| base | USD ', body)
                self.assertEqual(json.loads(self.request('GET', path)[2])['report'], run['report'])
            search.assert_not_called()
            selector.assert_not_called()
