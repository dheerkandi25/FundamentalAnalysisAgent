# Fundamental Research Workbench

A local investment research application built with **Google Agent Development Kit (ADK)**. A researcher compiles evidence, specialist analysts review the business, an independent challenger tests the thesis, and a lead analyst requests more research before a client agent explains the result.

Describe the kinds of US public companies you want to research, and the app discovers a bounded shortlist and starts fundamental research automatically. You can also enter a company name and let the app find its ticker. It includes a browser dashboard, CLI, versioned follow-ups, reproducible financial calculations, evidence inspection, and Markdown/JSON exports.

**The dashboard runs live research through Google ADK using SEC filings and the configured AI provider.** This workspace uses [Groq](docs/GROQ.md). [OpenRouter](docs/OPENROUTER.md) and native Gemini are also supported. Research results may include watchlists, rejections or insufficient evidence. The application cannot approve investments.

## Start here

Python 3.11 or newer is required. Run these commands from the repository root:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -e .
.venv/bin/python -m investment_firm serve
```

Open **http://127.0.0.1:8000** and select **New research → Research a company**. Enter a name such as `Apple`. The SEC directory lookup shows `Apple Inc. · AAPL` automatically. If multiple listings appear, select the one you mean. Click **Begin research**. Looking up the name uses no AI calls.

Both forms always request live research. If the provider or SEC setup is incomplete, the dashboard explains what is missing and disables submission. Saved live reports stay accessible. The dashboard hides offline examples. Model and search charges can apply.

If you have a theme in mind, choose **Describe the companies I want**. Describe the businesses and click **Find & research companies**. See [Discovery](docs/DISCOVERY.md). Keep **Research fundamentals only** enabled for issuers reporting in EUR or GBP.

The [company dashboard](docs/DASHBOARD.md) displays financial figures and per-share scenarios in **US dollars**. Open a metric for its annual history, change the chart range, or export the report and its annual figures. For a company like ASML, the header shows the fixed ECB exchange rate applied to all periods. Original filings retain the issuer’s currency.

The current workspace already has `.venv` and the package installed. You can start directly with the last command. A different port is available through `serve --port 8001`.

For live research from the command line, use an explicit ticker and mode. This can incur provider fees.

```sh
.venv/bin/python -m investment_firm analyze ASML --mode live --research-only
.venv/bin/python -m investment_firm runs
```

Copy a run ID from the output:

```sh
.venv/bin/python -m investment_firm show RUN_ID
.venv/bin/python -m investment_firm show RUN_ID --format markdown --output memo.md
.venv/bin/python -m investment_firm show RUN_ID --format json --output run.json
.venv/bin/python -m investment_firm followup RUN_ID "What is the refinancing risk?"
```

Replace `RUN_ID` with an actual ID. A follow-up creates a new linked report and preserves its parent.

## Research beyond the annual report

Enter `ASML Holding` under **Research a company** and expand **Investment mandate & initial question** to ask a specific question. Try “How has guidance changed since the annual report, and what risks could hurt demand?”

The researcher checks annual figures and filing passages first. **Search the web for unanswered questions** lets Groq or OpenRouter look for specific missing details. The default budget is two extra model calls per company across all rounds. Large public reports and provider-side browsing can incur extra fees. Turn this option off for SEC-only company research. Discovery by description still uses web search. See [How the researcher follows up](docs/RESEARCH.md).

Read **Researcher’s findings** for claims and links. Open **Evidence library → Sources by research round** to inspect additions, searches, missing sources and the passages the agents cited. Web dates show when the excerpt was retrieved. Check the original for publication dates. [Source coverage and limits](docs/DATA.md)

## Enable live research

1. Copy `.env.example` to `.env`.
2. Set `LLM_PROVIDER=groq` and `GROQ_API_KEY` to your own Groq API key locally, or choose OpenRouter using its [setup guide](docs/OPENROUTER.md). Do not paste credentials into a chat or commit them.
3. Set `SEC_USER_AGENT` to an application name and your real contact email, such as `MyResearchWorkbench analyst@your-domain.example` with your actual address substituted.
4. Restart the server. Select **New research** to enter a company name or describe the businesses you want. A verified quote/date is required only when you enable price comparisons.

Groq uses `openai/gpt-oss-120b` for analysis and `openai/gpt-oss-20b` for discovery search, configurable through `GROQ_MODEL` and `GROQ_SEARCH_MODEL`. See [Groq setup and verification](docs/GROQ.md). Your account needs model access and sufficient quota. Google ADK remains the agent framework; Groq needs no Gemini or OpenRouter key.

Live mode sends selected SEC evidence, your mandate, and your questions to the selected provider. Discovery uses Groq native browser search or the OpenRouter web plugin with Exa. Model and search charges can apply. Optional quotes are manually supplied and not independently verified. This release does not fetch market prices.

CLI template—replace the price and date placeholders:

```sh
.venv/bin/python -m investment_firm analyze MSFT --mode live --price YOUR_VERIFIED_USD_PRICE --price-date YYYY-MM-DD
```

## How the team works

```text
Client request → SEC/fictional evidence → Researcher
    → ADK SequentialAgent:
        Business quality → Financial health → Valuation → Challenger → Lead analyst
    → More questions? → Add relevant disclosures, rerank passages and repeat (at most 3 rounds)
    → Decision checks → Client explanation → Saved report
```

Seven fundamental reasoning roles and two discovery roles are ADK `LlmAgent` instances. `SequentialAgent` passes review outputs through ADK session state. A small application controller owns ingestion, research iteration limits, persistence, and decision checks. There is no custom model HTTP adapter or second agent framework.

## Documentation

| Guide | What it explains |
| --- | --- |
| [Documentation index](docs/README.md) | Suggested reading order and links |
| [Description-based discovery](docs/DISCOVERY.md) | Find and research companies without names or share prices |
| [Setup and configuration](docs/SETUP.md) | Installation, credentials, every environment setting |
| [OpenRouter](docs/OPENROUTER.md) | Provider configuration, structured outputs, web search and errors |
| [Groq](docs/GROQ.md) | Direct Groq models and browser search through Google ADK |
| [Implemented architecture](docs/IMPLEMENTATION.md) | ADK integration, execution, states, and source code map |
| [Agent directory](docs/agents/README.md) | Every agent's purpose, inputs, outputs, and boundaries |
| [Financial methodology](docs/METHODOLOGY.md) | Definitions, calculations, valuation, decision checks |
| [Data and provenance](docs/DATA.md) | SEC coverage, normalization, source IDs, and persistence |
| [API and CLI](docs/API.md) | Endpoints, request/response examples, exports, exit codes |
| [Development and testing](docs/DEVELOPMENT.md) | Tests, extension points, and verification limits |
| [Operations and troubleshooting](docs/OPERATIONS.md) | Local runtime, failures, privacy, backups |
| [Roadmap](docs/ROADMAP.md) | Features deliberately outside this first release |
| [Long-term architecture](ARCHITECTURE.md) | Broader product blueprint; distinguish it from shipped behavior |

## Verify the installation

```sh
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python -m pip check
```

The automated suite runs with fictional data and mocked models, without external API credentials. See the development guide for exactly what has and has not been validated.
