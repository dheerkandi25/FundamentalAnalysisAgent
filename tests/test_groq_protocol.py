"""Groq requests through actual ADK/LiteLLM conversion and mocked HTTP."""

import asyncio
from dataclasses import replace
import json
import unittest
from unittest.mock import patch

import httpx
from investment_firm.providers.groq import create_model
from litellm.llms.custom_httpx.http_handler import AsyncHTTPHandler

from investment_firm.agents.roles import Agent
from investment_firm.agents.runtime import ADKRuntime
from investment_firm.budget import Budget, BudgetExceeded
from investment_firm.config import Settings
from investment_firm.discovery import grounding_evidence


class GroqProtocolTests(unittest.TestCase):
    def setup_model(self, message, search=False, usage=None):
        settings = Settings(provider='groq', api_key='fake-groq-key', model='openai/gpt-oss-120b', search_model='openai/gpt-oss-20b')
        budget = Budget(settings)
        runtime = ADKRuntime('live', settings, budget)
        seen = []

        def handler(request):
            self.assertEqual(request.url.host, 'api.groq.com')
            self.assertEqual(request.url.path, '/openai/v1/chat/completions')
            self.assertEqual(request.headers['authorization'], 'Bearer fake-groq-key')
            seen.append(json.loads(request.content))
            return httpx.Response(200, json={'id': 'groq-mock', 'object': 'chat.completion', 'created': 1,
                'model': settings.search_model if search else settings.model,
                'choices': [{'index': 0, 'finish_reason': 'stop', 'message': message}],
                'usage': usage or {'prompt_tokens': 5, 'completion_tokens': 3, 'total_tokens': 8}})

        model = create_model(settings, search)
        asyncio.run(model.aclose())
        model._additional_args['client'] = AsyncHTTPHandler(client=httpx.AsyncClient(transport=httpx.MockTransport(handler)))
        return runtime, model, seen

    def test_groq_strict_schema_and_exact_evidence_ids(self):
        output = {'summary': 'Revenue is supplied.', 'claims': [{'text': 'Revenue is 100 USD.', 'evidence_ids': ['E001']}],
                  'questions': [], 'unresolved': [], 'recommendation': 'no_decision', 'thesis_breakers': []}
        runtime, model, seen = self.setup_model({'role': 'assistant', 'content': json.dumps(output)})
        with patch.object(runtime, '_model', return_value=model):
            report = Agent('financial_health', runtime).run({'facts': [{'id': 'source:1', 'value': 100,
                'metric': 'revenue', 'unit': 'USD', 'period_end': '2025-12-31', 'filed': '2026-02-01'}]}, {'source:1'})
        self.assertEqual(report['recommendation'], 'no_decision')
        self.assertEqual(seen[0]['model'], 'openai/gpt-oss-120b')
        self.assertTrue(seen[0]['response_format']['json_schema']['strict'])
        self.assertEqual(seen[0]['response_format']['json_schema']['schema']['$defs']['EvidenceId']['enum'], ['E001'])
        self.assertEqual(report['claims'][0]['evidence_ids'], ['source:1'])
        self.assertEqual(seen[0]['response_format']['json_schema']['schema']['$defs']['NonDecisionRecommendation']['enum'], ['no_decision'])
        self.assertNotIn('source:1', json.dumps(seen[0]['messages']))
        self.assertNotIn('plugins', seen[0])
        self.assertNotIn('tools', seen[0])

    def test_groq_browser_search_preserves_real_tool_sources(self):
        message = {'role': 'assistant', 'content': 'RealTech makes industrial components.', 'executed_tools': [
            {'index': 0, 'type': 'browser_search', 'arguments': '{}', 'search_results': {'results': [
                {'url': 'https://example.com/realtech', 'title': 'RealTech company', 'content': 'RealTech manufactures industrial replacement components.'}]}},
            {'index': 1, 'type': 'browser_open', 'arguments': '{}', 'browser_results': [
                {'url': 'https://example.com/filing', 'title': 'Company filing', 'content': 'RealTech annual report.'}]}]}
        runtime, model, seen = self.setup_model(message, search=True)
        with patch.object(runtime, '_model', return_value=model):
            search = runtime.search_companies({'description': 'Industrial replacement component manufacturers'})
        self.assertEqual(seen[0]['model'], 'openai/gpt-oss-20b')
        self.assertEqual(seen[0]['tools'], [{'type': 'browser_search'}])
        self.assertEqual(seen[0]['tool_choice'], 'required')
        self.assertEqual(seen[0]['max_tokens'], 2048)
        self.assertNotIn('response_format', seen[0])
        self.assertIn('Industrial replacement', json.dumps(seen[0]['messages'][-1]))
        sources, evidence = grounding_evidence(search)
        self.assertEqual(len(sources), 2)
        self.assertIn('replacement', evidence[0]['text'])
        self.assertIn('groq', evidence[0]['provenance'])

    def test_sequential_reviews_restore_aliases_in_all_saved_outputs(self):
        output = {'summary': 'Revenue is supplied.', 'claims': [{'text': 'Revenue is 100 USD.', 'evidence_ids': ['E001']}],
                  'questions': [], 'unresolved': [], 'recommendation': 'no_decision', 'thesis_breakers': []}
        runtime, model, seen = self.setup_model({'role': 'assistant', 'content': json.dumps(output)})
        context = {'facts': [{'id': 'source:1', 'value': 100, 'metric': 'revenue', 'unit': 'USD',
                              'period_end': '2025-12-31', 'filed': '2026-02-01'}]}
        saved = []
        with patch.object(runtime, '_model', return_value=model):
            reviews = runtime.review(context, {'source:1'}, lambda role, report: saved.append(report))
        self.assertEqual(len(seen), 5)
        self.assertEqual(len(reviews), 5)
        self.assertEqual(len(saved), 5)
        for report in saved:
            self.assertEqual(report['claims'][0]['evidence_ids'], ['source:1'])
        self.assertIn('specialists', json.dumps(seen[-1]['messages']))
        self.assertNotIn('specialists', json.dumps(seen[1]['messages']))
        self.assertNotIn('source:1', json.dumps(seen[-1]['messages']))
        self.assertIn('NonDecisionRecommendation', seen[0]['response_format']['json_schema']['schema']['$defs'])
        self.assertNotIn('NonDecisionRecommendation', seen[-1]['response_format']['json_schema']['schema']['$defs'])

    def test_client_schema_rejects_an_investment_decision(self):
        output = {'summary': 'Client presentation.', 'claims': [], 'questions': [], 'unresolved': [],
                  'recommendation': 'watchlist', 'thesis_breakers': []}
        runtime, model, seen = self.setup_model({'role': 'assistant', 'content': json.dumps(output)})
        with patch.object(runtime, '_model', return_value=model):
            with self.assertRaises(ValueError):
                Agent('client', runtime).run({'authoritative_decision': 'insufficient_evidence'}, {'source:1'})
        schema = seen[0]['response_format']['json_schema']['schema']
        self.assertEqual(schema['$defs']['NonDecisionRecommendation']['enum'], ['no_decision'])

    def test_no_tool_sources_cannot_become_a_shortlist(self):
        runtime, model, _ = self.setup_model({'role': 'assistant', 'content': 'Unsourced names.'}, search=True)
        with patch.object(runtime, '_model', return_value=model):
            result = runtime.search_companies({'description': 'Industrial companies'})
        with self.assertRaisesRegex(ValueError, 'no source-linked'):
            grounding_evidence(result)

    def test_company_evidence_uses_public_topic_with_native_browsing(self):
        tool = {'type': 'browser_search', 'browser_results': [{'url': 'https://issuer.example/earnings',
                'title': 'Earnings', 'content': 'Acme reported earnings.'}]}
        runtime, model, seen = self.setup_model({'role': 'assistant', 'content': 'A summary.',
                                                'executed_tools': [tool]}, search=True)
        with patch.object(runtime, '_model', return_value=model):
            result = runtime.search_evidence('ACME earnings outlook')
        self.assertEqual(seen[0]['tools'][0]['type'], 'browser_search')
        self.assertIn('ACME earnings outlook', json.dumps(seen[0]['messages']))
        self.assertIn('earnings call transcripts', json.dumps(seen[0]['messages']))
        self.assertEqual(result['annotations'][0]['url_citation']['content'], 'Acme reported earnings.')
        self.assertEqual(runtime.budget.calls, 1)

    def test_server_side_search_usage_stops_run_at_token_budget(self):
        runtime, model, seen = self.setup_model({'role': 'assistant', 'content': 'Search result.'}, search=True,
            usage={'prompt_tokens': 41000, 'completion_tokens': 100, 'total_tokens': 41100})
        runtime.settings = replace(runtime.settings, max_tokens=40000)
        runtime.budget.settings = runtime.settings
        with patch.object(runtime, '_model', return_value=model):
            with self.assertRaisesRegex(BudgetExceeded, 'Provider-reported usage'):
                runtime.search_companies({'description': 'Industrial companies'})
        self.assertEqual(len(seen), 1)
        self.assertEqual(runtime.budget.input_tokens, 41000)
        self.assertEqual(runtime.budget.output_tokens, 100)
        with self.assertRaises(BudgetExceeded):
            runtime.budget.check_capacity()
