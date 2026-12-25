"""Exercise ADK → LiteLLM → OpenRouter HTTP requests without network access."""

import json
import unittest
from unittest.mock import patch

import httpx

from investment_firm.agents.roles import Agent
from investment_firm.agents.runtime import ADKRuntime
from investment_firm.budget import Budget
from investment_firm.config import Settings
from investment_firm.discovery import grounding_evidence
from investment_firm.providers.openrouter import create_model
from litellm.llms.custom_httpx.http_handler import AsyncHTTPHandler


class OpenRouterProtocolTests(unittest.TestCase):
    def setup_model(self, response_message, search=False):
        settings = Settings(api_key='fake-openrouter-protocol-key')
        budget = Budget(settings)
        runtime = ADKRuntime('live', settings, budget)
        seen = []

        def handler(request):
            self.assertEqual(request.url.host, 'openrouter.ai')
            self.assertEqual(request.url.path, '/api/v1/chat/completions')
            self.assertEqual(request.headers['authorization'], 'Bearer fake-openrouter-protocol-key')
            payload = json.loads(request.content)
            seen.append(payload)
            return httpx.Response(200, json={'id': 'mock-completion', 'object': 'chat.completion',
                'created': 1, 'model': settings.model, 'choices': [{'index': 0, 'message': response_message, 'finish_reason': 'stop'}],
                'usage': {'prompt_tokens': 4, 'completion_tokens': 2, 'total_tokens': 6,
                          'completion_tokens_details': {'reasoning_tokens': 1}}})

        model = create_model(settings, search=search)
        import asyncio
        asyncio.run(model.aclose())
        model._additional_args['client'] = AsyncHTTPHandler(client=httpx.AsyncClient(transport=httpx.MockTransport(handler)))
        return runtime, model, budget, seen

    def test_structured_agent_wire_schema_and_token_accounting(self):
        output = {'summary': 'The supplied revenue is 100 USD.', 'claims': [
            {'text': 'Revenue is 100 USD.', 'evidence_ids': ['test:revenue']}],
            'questions': [], 'unresolved': [], 'recommendation': 'no_decision', 'thesis_breakers': []}
        runtime, model, budget, seen = self.setup_model({'role': 'assistant', 'content': json.dumps(output)})
        with patch.object(runtime, '_model', return_value=model):
            report = Agent('financial_health', runtime).run({'facts': [{'id': 'test:revenue', 'value': 100}]}, {'test:revenue'})
        self.assertEqual(report['recommendation'], 'no_decision')
        self.assertEqual(len(seen), 1)
        self.assertEqual(seen[0]['model'], 'openai/gpt-4.1-mini')
        self.assertEqual(seen[0]['response_format']['type'], 'json_schema')
        self.assertTrue(seen[0]['response_format']['json_schema']['strict'])
        self.assertIs(seen[0]['response_format']['json_schema']['schema']['additionalProperties'], False)
        definitions = seen[0]['response_format']['json_schema']['schema']['$defs']
        self.assertEqual(definitions['EvidenceId']['enum'], ['test:revenue'])
        self.assertTrue(seen[0]['provider']['require_parameters'])
        self.assertNotIn('plugins', seen[0])
        self.assertEqual(budget.output_tokens, 2)  # completion_tokens already contains reasoning

    def test_search_plugin_and_annotations_survive_adk_events(self):
        message = {'role': 'assistant', 'content': 'RealTech (REAL) produces industrial components.',
            'annotations': [{'type': 'url_citation', 'url_citation': {
                'url': 'https://example.com/realtech', 'title': 'RealTech company profile',
                'content': 'RealTech (REAL) manufactures essential industrial replacement components.'}}]}
        runtime, model, budget, seen = self.setup_model(message, search=True)
        with patch.object(runtime, '_model', return_value=model):
            search = runtime.search_companies({'description': 'Industrial component makers'})
        self.assertEqual(seen[0]['plugins'], [{'id': 'web', 'engine': 'exa', 'max_results': 5}])
        user_messages = [message for message in seen[0]['messages'] if message['role'] == 'user']
        self.assertIn('Industrial component makers', json.dumps(user_messages[-1]['content']))
        self.assertNotIn('Perform your assigned research role', json.dumps(user_messages[-1]['content']))
        self.assertIsNone(seen[0].get('response_format'))
        sources, evidence = grounding_evidence(search)
        self.assertEqual(sources[0]['url'], 'https://example.com/realtech')
        self.assertIn('essential industrial', evidence[0]['text'])
        self.assertEqual(budget.calls, 1)

    def test_missing_annotations_never_invents_grounding(self):
        runtime, model, _, _ = self.setup_model({'role': 'assistant', 'content': 'An unsourced company list.'}, search=True)
        with patch.object(runtime, '_model', return_value=model):
            search = runtime.search_companies({'description': 'Industrial component makers'})
        with self.assertRaisesRegex(ValueError, 'no source-linked'):
            grounding_evidence(search)
