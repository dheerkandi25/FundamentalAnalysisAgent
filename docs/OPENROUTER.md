# OpenRouter configuration and ADK integration

Version 0.3 uses OpenRouter by default while retaining Google ADK for agent definitions, orchestration, state, and output validation.

## Local configuration

Set these values in the project-root `.env`:

```dotenv
LLM_PROVIDER=openrouter
OPENROUTER_API_KEY=your_key_here
OPENROUTER_MODEL=openai/gpt-4.1-mini
OPENROUTER_SEARCH_RESULTS=5
SEC_USER_AGENT=FundamentalResearch your-real-contact-email@example.com
```

Use your actual key and contact address. Keep the key local and do not commit `.env`. Existing Gemini credentials are ignored when OpenRouter is selected. Restart the server after changes.

The model value is an OpenRouter model ID. The ADK connector adds LiteLLM's `openrouter/` prefix internally. The default `openai/gpt-4.1-mini` is configurable; choose a model supporting JSON Schema structured outputs. OpenRouter credits, API-key spending limits, provider availability, and account permissions apply.

References: [Model page](https://openrouter.ai/openai/gpt-4.1-mini), [Structured outputs](https://openrouter.ai/docs/guides/features/structured-outputs), [ADK LiteLLM integration](https://google.github.io/adk-docs/agents/models/litellm/).

## How requests work

`providers/openrouter.py` extends ADK's `LiteLlm` model connector. ADK still creates and executes every `LlmAgent` and `SequentialAgent`. LiteLLM sends requests to the fixed `https://openrouter.ai/api/v1` endpoint. Structured agents use strict JSON Schema. Fundamental report citation fields enumerate the exact evidence IDs available in that snapshot, preventing invented or mistyped references at generation time. Pydantic and application citation checks validate the returned data again.

Each invocation owns and closes its asynchronous HTTP clients, so researcher, review, and client stages can run in their separate event loops. Automatic request retries are disabled. Completion-token usage already includes reasoning tokens on this path, so reasoning is not counted twice. Telemetry and remote model-cost-map loading are disabled by the connector.

`Settings.api_key` is excluded from dataclass representations. The API configuration endpoint returns provider/model/readiness metadata, never credentials. Public errors redact the selected key.

## Discovery web search

Only the discovery-search model receives this OpenRouter request extension:

```json
{"plugins":[{"id":"web","engine":"exa","max_results":5}]}
```

Search uses OpenRouter credits and does not need a separate Exa key. The investor's actual description is the current user message, so the web plugin searches that description rather than a generic agent instruction. Other agents receive no web plugin and reason from supplied evidence. [OpenRouter web search](https://openrouter.ai/docs/guides/features/plugins/web-search).

OpenRouter returns `url_citation` annotations. ADK's stock LiteLLM conversion does not retain those annotations, so `CitationClient` preserves them in response metadata. They then survive ADK events into the discovery source snapshot.

The evidence layer accepts HTTPS citations with source excerpts when available, or a valid cited-response span. It rejects unusable citations, checks issuer identities against the SEC directory (including exact legal-name resolution supported by cited SEC filing CIKs when search omits the ticker), and never constructs a memory-only shortlist. Citations establish provenance, not automatic truth or satisfaction of financial criteria. Matching is still a hypothesis for the fundamental team to investigate.

## Errors

- HTTP 401/403: verify the selected API key and model access.
- HTTP 402: check OpenRouter credits and key spending limits.
- HTTP 429: check rate limits, quota, and provider capacity; retry deliberately later.
- No usable citations: no company research starts; inspect discovery evidence and refine the description.
- A timeout can leave provider charges uncertain; there is no silent duplicate request.

## Optional Gemini compatibility

Native Gemini remains available only when `LLM_PROVIDER=gemini`, using `GOOGLE_API_KEY` and `GEMINI_MODEL`. Its structured-output callback sends `response_json_schema` rather than the legacy schema representation that rejected `additional_properties`. A live structured Gemini agent passed after that fix; native Google Search previously returned quota errors. OpenRouter does not depend on those Gemini credentials or that search quota.

## Verification

The automated OpenRouter protocol tests use a mocked HTTP transport through the real ADK/LiteLLM conversion. They verify endpoint routing, strict schemas, source annotation preservation, search-plugin isolation, meaningful search text, token accounting, and abstention when citations are absent. They make no paid requests.

Live checks use the configured local key and bounded budgets. Results and any remaining limits are recorded in [Development and verification](DEVELOPMENT.md). Saved discovery/company reports can be inspected in the dashboard and exported through the normal endpoints.
