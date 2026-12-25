"""ADK LiteLLM connector retaining OpenRouter's web citation annotations."""

from .litellm_gateway import CitationClient, CitationModel
import httpx
from litellm.llms.custom_httpx.http_handler import AsyncHTTPHandler

OpenRouterModel = CitationModel


def create_model(settings, search=False):
    model_id = settings.model.removeprefix('openrouter/')
    extra_body = {'provider': {'require_parameters': True}}
    if search:
        extra_body['plugins'] = [{'id': 'web', 'engine': 'exa', 'max_results': settings.search_results}]
    # Each ADK invocation owns its HTTP clients: never reuse an async client across
    # the separate asyncio.run() loops used by research, review and presentation.
    handler = AsyncHTTPHandler(client=httpx.AsyncClient(timeout=60, follow_redirects=False))
    return OpenRouterModel(model='openrouter/' + model_id, api_key=settings.api_key,
        api_base='https://openrouter.ai/api/v1', llm_client=CitationClient(),
        client=handler, timeout=60, num_retries=0, extra_body=extra_body)
