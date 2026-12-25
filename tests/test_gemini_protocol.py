"""Regression coverage for the schema format rejected by a live Gemini request."""

import json
from types import SimpleNamespace
import unittest

from google.adk.models.llm_request import LlmRequest
from google.genai import Client, types
import httpx

from investment_firm.agents.contracts import AgentOutput, DiscoverySelection
from investment_firm.agents.runtime import ADKRuntime
from investment_firm.budget import Budget
from investment_firm.config import Settings


class GeminiProtocolTests(unittest.TestCase):
    def test_live_structured_requests_use_json_schema_on_the_actual_sdk_wire(self):
        settings = Settings(api_key='test-key-never-sent-to-network', provider='gemini', model='gemini-4-hydrogen')
        for role, output_type in (('financial_health', AgentOutput), ('discovery_selector', DiscoverySelection)):
            with self.subTest(role=role):
                runtime = ADKRuntime('live', settings, Budget(settings))
                agent = runtime.build_agent(role, {}, output_type=output_type)
                request = LlmRequest(model=settings.model, config=types.GenerateContentConfig(
                    response_schema=output_type, response_mime_type='application/json'))
                agent.before_model_callback(SimpleNamespace(state={}), request)
                seen = []

                def handler(http_request):
                    body = json.loads(http_request.content)
                    seen.append(body)
                    config = body['generationConfig']
                    self.assertNotIn('responseSchema', config)
                    self.assertNotIn('additional_properties', json.dumps(config))
                    self.assertIs(config['responseJsonSchema']['additionalProperties'], False)
                    self.assertEqual(config['responseJsonSchema'], output_type.model_json_schema())
                    return httpx.Response(200, json={'candidates': [{'content': {'role': 'model',
                        'parts': [{'text': '{}'}]}, 'finishReason': 'STOP'}]})

                with Client(api_key=settings.api_key, vertexai=False,
                    http_options=types.HttpOptions(client_args={'transport': httpx.MockTransport(handler)})) as client:
                    client.models.generate_content(model=settings.model, contents='Mocked protocol check', config=request.config)
                self.assertEqual(len(seen), 1)

    def test_search_requests_remain_unstructured(self):
        settings = Settings(api_key='test-key', provider='gemini', model='gemini-4-hydrogen')
        runtime = ADKRuntime('live', settings, Budget(settings))
        agent = runtime.build_agent('discovery_search', {}, output_type=None, search=True)
        request = LlmRequest(model=settings.model, config=types.GenerateContentConfig())
        agent.before_model_callback(SimpleNamespace(state={}), request)
        self.assertIsNone(request.config.response_schema)
        self.assertIsNone(request.config.response_json_schema)
