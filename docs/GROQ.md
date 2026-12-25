# Groq provider

Groq is available directly through Google ADK's LiteLLM connector. The current workspace selects Groq after the prior OpenRouter run encountered a credit limit. ADK still creates and runs every agent.

## Configure locally

Set these project-root `.env` fields and restart the server:

```dotenv
LLM_PROVIDER=groq
GROQ_API_KEY=your_key_here
GROQ_MODEL=openai/gpt-oss-120b
GROQ_SEARCH_MODEL=openai/gpt-oss-20b
GROQ_PROMPT_TOKEN_BUDGET=5500
SEC_USER_AGENT=FundamentalResearch your-real-contact-email@example.com
```

Keep the actual key local and excluded from Git. The analysis model supports strict JSON output, including the exact allowed evidence IDs. The separate search model supports native browser search. Model names are configurable; your account needs access and enough request/token quota.

References: [Groq structured outputs](https://console.groq.com/docs/structured-outputs), [browser search](https://console.groq.com/docs/tool-use/built-in-tools/browser-search), [models](https://console.groq.com/docs/models), [LiteLLM Groq](https://docs.litellm.ai/docs/providers/groq).

## Execution

`config.py` selects the Groq key/models only when `LLM_PROVIDER=groq`. `agents/runtime.py` creates ADK agents using `providers/groq.py`. Requests go to `https://api.groq.com/openai/v1` through ADK LiteLLM, with per-invocation HTTP clients and transport retries disabled. Once per company report the application can retry a Groq rejection for an empty citation list, beginning with the failed role and preserving validated reviews. It never retries a quota error automatically.

Structured reviewers use JSON Schema without browser tools, low reasoning effort, and at most 1,536 generated tokens per call. Discovery uses `tools=[{"type":"browser_search"}]` and `tool_choice="required"`, without a response schema. The actual description is the user message. Discovery asks for short snippets and company profiles and caps generated output at 2,048 tokens. Full financial-statement research follows through the SEC connector. Search and JSON formatting remain separate because Groq documents browser search as incompatible with structured outputs.

Both dashboard forms always request live research. A missing provider key or SEC identity disables submission and shows setup instructions. Live requests never fall back to fictional data. Only live reports appear in the dashboard.

### Searches during company research

**Search the web for unanswered questions** allows up to two extra provider requests per company by default. The researcher selects missing topics after checking SEC filings. Company evidence search has a 768-token generated response limit. Results come from executed tool text or citations. Browser operations can add substantial input tokens. Use `--web-research` on the CLI or `"web_research":true` with the API. See [Research](RESEARCH.md).

### Compact analysis context

`agents/compact.py` fits each analysis prompt and its output schema within `GROQ_PROMPT_TOKEN_BUDGET` (default 5,500 estimated tokens). It uses the tokenizer bundled with pinned LiteLLM, without a tokenizer download. The estimate leaves room for the 1,536-token output cap and provider formatting; it is not a billing or quota guarantee.

Each role starts with two or three recent annual observations for selected metrics and two to four ranked previews of up to 320 characters. Annual figures specifically requested by period are retained for the researcher and lead. Smaller views fit the budget by trimming optional history, previews and claims. The current questions and criteria stay intact. Specialist reviews pass concise summaries, questions and unresolved issues to the challenger and lead. The saved report contains the full history and citations.

Evidence IDs use short aliases in transport. Strict schemas constrain those aliases; application code restores the original IDs before validation and persistence. ADK session state keeps the short aliases between sequential reviewers. Full source snapshots, financial facts, formulas, lineage, retrieved excerpts, and agent outputs remain available in saved reports. The prompt and report limitations disclose this reduced coverage. It does not establish that agents reviewed every attached document or every historical period.

Specialists receive the research evidence without earlier specialist opinions. The challenger and lead receive the specialist reports. This both limits accumulated context and preserves separate first-pass reviews.

Repeated differing-disclosure warnings are grouped by metric and date, preserving every affected period and the instruction to inspect restatements. Other warnings remain verbatim. The client agent receives the guarded lead decision, researcher, challenger, limitations, original client question/mandate, and cited source evidence; it does not receive the entire specialist working set again.

The shared citation transport preserves URLs, titles, and source content from provider `executed_tools.search_results.results` and `executed_tools.browser_results`, plus URL citations when available. It never turns invented narrative URLs into evidence. If no usable provider source metadata is returned, discovery abstains.

Retired Compound model IDs are not used. The SEC identity checks, fundamental research loop, calculation tools, challenger, lead, and client reporting still apply. Neither OpenRouter credits nor a Gemini key are used for this provider.

## Provider selection and limits

The provider stays fixed during a run. If Groq rejects an empty citation list, the application can retry the affected role once per company report, within the existing budget. Authentication and quota errors stop the affected analysis. To switch back, set `LLM_PROVIDER=openrouter` and restart. Existing credentials and research records are preserved. Reports identify their provider.

Groq can impose account rate/token limits, tool availability restrictions, and service charges. A model's context window does not establish the token quota for your plan. HTTP 401/403 indicates key/model access; HTTP 429 indicates quota/rate limits or provider capacity. A timeout can leave request charges uncertain.

The tested account rejected the original analysis request against an 8,000-token-per-minute allowance. `providers/groq.py` reads response rate-limit reset headers and waits for the token allowance to refill before the next request to the same model/key. This pacing is shared across agents in this process, remains cancellable under the workflow deadline, and makes low-quota runs take longer. It does not retry a failed request, coordinate separate server processes, or guarantee capacity for arbitrary prompts/accounts. Long mandates and accumulated reports can still exceed a plan's limits.

Native browsing can add substantial input tokens inside a single request. These tokens cannot be fully reserved in advance. Provider-reported usage is counted after every response; if it exceeds the run budget, execution stops before accepting the output or making another request. This is not a hard per-request spending cap at the provider.

## Verification

Offline tests use the real ADK/LiteLLM conversion with mocked HTTP to check strict schemas, citation enums, browser-tool separation, actual search text, searched/visited source preservation, and abstention when evidence is absent. No paid requests are made by those tests.

Live sourced discovery and structured selection passed with the configured Groq key. A complete one-round Regal Rexnord (RRX) research run then produced validated outputs from all seven company agents, including the client, without an execution error. Its `incomplete` status reflects unresolved material evidence; it does not indicate demo routing. Saved run: `78932a4bdb584aefa5ba07afab50979d`. Seven live requests took about 280 seconds with quota pacing. This verifies the tested workflow, not arbitrary queries, all three research rounds, or investment accuracy. See [Development](DEVELOPMENT.md) for scope and earlier failures.
