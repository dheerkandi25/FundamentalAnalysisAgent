# Setup and configuration

## Requirements

- Python >=3.11 and internet access to install Google ADK.
- Google ADK 1.39.1 and LiteLLM 1.113.5, pinned in `pyproject.toml` and installed automatically.
- No database service, JavaScript build tool, or cloud deployment is required.
- For the dashboard, provide an API key for the selected provider and a real contact email for SEC access.

Install from the project root:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -e .
.venv/bin/python -m investment_firm analyze
.venv/bin/python -m investment_firm serve
```

The browser interface is at `http://127.0.0.1:8000`. The dashboard supports live research only. The browser has no external fonts, analytics, CDN assets, or model credentials.

## Configuration precedence

`Settings.from_env()` reads `.env` in the current working directory. Already exported environment variables take precedence. The file supports simple `KEY=value` lines, optional surrounding quotes, and full-line comments. It does not execute shell commands or expand variables. Restart the server after changing configuration.

| Variable | Default | Purpose |
| --- | --- | --- |
| `LLM_PROVIDER` | `openrouter` | Select `openrouter`, `groq`, or legacy `gemini`; this workspace currently selects Groq |
| `OPENROUTER_API_KEY` | Empty | Required for live OpenRouter calls; never returned by the API |
| `OPENROUTER_MODEL` | `openai/gpt-4.1-mini` | OpenRouter model ID with structured-output support |
| `OPENROUTER_SEARCH_RESULTS` | `5` | OpenRouter web-search result cap, from 1 to 10 |
| `GROQ_API_KEY` | Empty | Used with `LLM_PROVIDER=groq` |
| `GROQ_MODEL` | `openai/gpt-oss-120b` | Strict structured-output analysis model |
| `GROQ_SEARCH_MODEL` | `openai/gpt-oss-20b` | Model supporting Groq browser search |
| `GROQ_PROMPT_TOKEN_BUDGET` | `5500` | Estimated analysis prompt plus schema cap; adaptive context fitting. Increase only with sufficient account quota. |
| `GOOGLE_API_KEY` | Empty | Used only with `LLM_PROVIDER=gemini` |
| `GEMINI_MODEL` | `gemini-4-hydrogen` | Used only with `LLM_PROVIDER=gemini` |
| `SEC_USER_AGENT` | Empty | Descriptive application name plus real contact email for SEC access |
| `DATA_DIR` | `data` | SQLite database and immutable source directory |
| `MAX_COMPANY_WEB_SEARCHES` | 2 | Maximum optional web calls per company report across all rounds, from 1 to 6 |
| `MAX_WEB_INPUT_TOKENS` | `30000` | Pause further company web calls once observed search input reaches this threshold. A single request can exceed it. |
| `MAX_RESEARCH_ROUNDS` | `3` | Between 1 and 3 researcher/review cycles |
| `MAX_MODEL_CALLS` | `32` | Run-wide ceiling on ADK model invocations, including simulated invocations |
| `MAX_TOTAL_TOKENS` | `300000` | Run-wide input/output token budget with conservative preflight reservation |
| `MAX_OUTPUT_TOKENS` | `8192` | Maximum per-response output allocation; can include model reasoning tokens |
| `MAX_RUN_SECONDS` | `900` | Workflow deadline; includes ingestion and analysis |

The preflight input-token reservation uses serialized request bytes plus overhead, so it can stop before actual usage reaches the configured ceiling. Usage counters include provider-reported prompt, candidate, and thought tokens when available. These controls do not constitute a dollar spending cap; configure provider billing limits separately. Interrupted network requests can have uncertain provider charges.

## Live-mode checklist

For Groq, follow [Groq setup](GROQ.md). It uses the same ADK agents with separate analysis/search models. OpenRouter credentials are not used in that mode.

Copy `.env.example` to `.env` and fill in the key and SEC identity. Select **New research** and describe businesses to discover, or use a known ticker in research-only mode. No quote is required for either research-only flow. Price comparisons require an explicitly supplied verified USD quote/date. Future quote dates are rejected; quotes older than seven days add a limitation. Discovery and all child reports share the configured budgets; search charges can be additional. See [Discovery](DISCOVERY.md).

The connector supports US GAAP financials in USD for 10-K issuers and USD, EUR or GBP for 20-F issuers. Use research-only mode for issuers reporting in EUR or GBP. Their first [dashboard](DASHBOARD.md) view needs access to the public ECB reference feed unless a suitable rate is cached. No exchange-rate API key is required. IFRS-only filings are unsupported. Banks, insurance, REITs, and financial/real-estate SIC categories require a specialist template and have valuation disabled.

Google ADK runs all agents. The default live connector is ADK LiteLLM with OpenRouter, strict JSON outputs, and a 60-second HTTP timeout. Discovery uses OpenRouter's web plugin, not a native Gemini search call. See [OpenRouter](OPENROUTER.md).

Sources: [ADK Python quickstart](https://google.github.io/adk-docs/get-started/python/), [ADK LiteLLM](https://google.github.io/adk-docs/agents/models/litellm/), [OpenRouter structured outputs](https://openrouter.ai/docs/guides/features/structured-outputs), [SEC developer access guidelines](https://www.sec.gov/about/developer-resources).
