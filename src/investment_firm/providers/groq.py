"""Groq via Google ADK LiteLLM, with native browser search for discovery."""

import asyncio
from hashlib import sha256
import re
import threading
import time

from .litellm_gateway import CitationClient, CitationModel
import httpx
from litellm.llms.custom_httpx.http_handler import AsyncHTTPHandler

_windows = {}
_window_lock = threading.Lock()


def reset_seconds(value):
    units = {'ms': .001, 's': 1, 'm': 60, 'h': 3600}
    return sum(float(number) * units[unit] for number, unit in
               re.findall(r'(\d+(?:\.\d+)?)(ms|h|m|s)', value or ''))


class GroqClient(CitationClient):
    def __init__(self, rate_key):
        super().__init__()
        self.rate_key = rate_key

    async def acompletion(self, model, messages, tools, **kwargs):
        # Wait for the previous response's token bucket to refill. This shares
        # state across ADK agents/event loops, without retaining the API key.
        while True:
            with _window_lock:
                delay = _windows.get(self.rate_key, 0) - time.monotonic()
            if delay <= 0:
                break
            await asyncio.sleep(min(delay, 1))
        return await super().acompletion(model, messages, tools, **kwargs)


async def observe_quota(response, rate_key):
    delay = reset_seconds(response.headers.get('x-ratelimit-reset-tokens'))
    if response.headers.get('x-ratelimit-remaining-requests') == '0':
        delay = max(delay, reset_seconds(response.headers.get('x-ratelimit-reset-requests')))
    if delay:
        with _window_lock:
            _windows[rate_key] = max(_windows.get(rate_key, 0), time.monotonic() + delay + .25)


def create_model(settings, search=False):
    model_id = (settings.search_model if search else settings.model).removeprefix('groq/')
    options = {'extra_body': {'reasoning_effort': 'low'}}
    if search:
        # Built-in server-side browsing is kept separate from strict JSON output.
        options['extra_body'] = {'tools': [{'type': 'browser_search'}], 'tool_choice': 'required', 'reasoning_effort': 'low'}
    rate_key = sha256((settings.api_key + ':' + model_id).encode()).hexdigest()

    async def quota_hook(response):
        await observe_quota(response, rate_key)

    handler = AsyncHTTPHandler(client=httpx.AsyncClient(timeout=60, follow_redirects=False,
        event_hooks={'response': [quota_hook]}))
    return CitationModel(model='groq/' + model_id, api_key=settings.api_key,
        api_base='https://api.groq.com/openai/v1', llm_client=GroqClient(rate_key),
        client=handler, timeout=60, num_retries=0, **options)
