"""Shared ADK LiteLLM transport retaining provider-backed search evidence."""

import os

os.environ.setdefault('LITELLM_LOCAL_MODEL_COST_MAP', 'True')

import litellm
from google.adk.models.lite_llm import LiteLlm, LiteLLMClient

litellm.telemetry = False
litellm.suppress_debug_info = True


def plain(value):
    return value.model_dump(exclude_none=True) if hasattr(value, 'model_dump') else value


class CitationClient(LiteLLMClient):
    def __init__(self):
        self.annotations = []

    async def acompletion(self, model, messages, tools, **kwargs):
        self.annotations = []
        response = await super().acompletion(model=model, messages=messages, tools=tools, **kwargs)
        choices = response.get('choices', [])
        if not choices:
            return response
        message = choices[0].get('message') or {}
        provider = message.get('provider_specific_fields') or {}
        for value in message.get('annotations') or provider.get('annotations') or []:
            item = plain(value)
            if isinstance(item, dict) and item.get('type') == 'url_citation':
                citation = plain(item.get('url_citation') or item)
                self.annotations.append({'type': 'url_citation', 'url_citation': {
                    key: citation[key] for key in ('url', 'title', 'content', 'start_index', 'end_index') if key in citation}})
        # Groq exposes searched/visited source text in executed_tools, rather than
        # OpenRouter's URL annotations. Preserve only explicit provider tool results.
        for value in message.get('executed_tools') or provider.get('executed_tools') or []:
            tool = plain(value)
            if not isinstance(tool, dict):
                continue
            search = plain(tool.get('search_results') or {})
            results = (search.get('results') or []) + (tool.get('browser_results') or [])
            for value in results:
                source = plain(value)
                if isinstance(source, dict) and source.get('url') and source.get('content'):
                    self.annotations.append({'type': 'url_citation', 'url_citation': {
                        key: source[key] for key in ('url', 'title', 'content') if key in source}})
        return response


class CitationModel(LiteLlm):
    async def generate_content_async(self, llm_request, stream=False):
        if stream:
            raise ValueError('Citation preservation currently requires non-streaming execution.')
        async for response in super().generate_content_async(llm_request, stream=False):
            if self.llm_client.annotations:
                response.custom_metadata = (response.custom_metadata or {}) | {'web_annotations': self.llm_client.annotations}
            yield response

    async def aclose(self):
        handler = self._additional_args.get('client')
        if handler is not None:
            await handler.client.aclose()
