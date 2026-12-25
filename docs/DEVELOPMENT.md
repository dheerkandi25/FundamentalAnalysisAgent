# Development and verification

## Install and run checks

```sh
.venv/bin/python -m pip install -e .
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python -m pip check
node --check src/investment_firm/static/app.js
node --check src/investment_firm/static/charts.js
node --test tests/dashboard.test.cjs
```

Node is optional and runs the JavaScript checks and dashboard tests. There is no frontend build step. Local HTTP integration tests bind an ephemeral loopback port and may need permission in a managed execution environment.

## Test scope

- Financial formulas: constant-cash-flow reference, invalid discount/terminal inputs, missing stock compensation, annual-period alignment, scenario ordering and input lineage.
- SEC normalization: quarterly/YTD exclusion, filing-availability filtering, later restatements and currency/unit handling.
- ADK execution: actual LlmAgent/SequentialAgent execution using an offline model, native state passing, no real provider calls, all roles present, bounded research rounds.
- Workflow: unknown citations, budget exhaustion, linked follow-up versions, unchanged parents, duplicate execution protection, and restart recovery.
- Inputs: quote requirements outside research-only mode, fictional ticker restrictions, nonfinite/negative prices and missing credentials.
- Discovery: text-only end-to-end routing, SEC identity and citation checks, duplicate issuers, grounding failure, shared budgets, quota errors, no fabricated quote, and linked HTTP reports.
- Local HTTP: dashboard assets, asynchronous research, follow-up, exports, source attachment integrity, invalid input, and origin/host rejection.

These are software reliability tests. The tests do not validate real investment theses, portfolio performance, all SEC taxonomy variants, all filing layouts, or universal provider/model access. Native Gemini generation and a structured ADK agent passed; its search request hit HTTP 429. OpenRouter migration results are recorded below. Mock protocol tests cover strict schemas, source annotations, actual search-query content, and separate event-loop HTTP clients. Browser rendering could not be inspected because the computer-use browser host was unavailable; HTTP and JavaScript checks are the available interface verification.

## Add or modify an agent

1. Define a role instruction in `agents/roles.py`, keeping claims grounded in known evidence IDs.
2. Add the role to the ADK review sequence or give it an explicit application invocation. Output state keys are `review_<role>`.
3. Specify what previous reports the role is allowed to see. Use callable instructions to construct explicit context.
4. Add a fictional response in `providers/demo.py` so demo mode exercises the role.
5. Update the corresponding document under `docs/agents/` and the directory map.
6. Increment `PROMPT_VERSION` when changing behavior materially and add meaningful validation coverage.

Do not let a new role bypass the lead decision checks. Do not add a role solely to create more apparent consensus; compare factual reliability, material risks detected, cost, and latency against a simpler pipeline.

## Add a metric

Add source-tag mapping in `providers/sec.py`, retaining units and source provenance. Define the formula and matching-period requirements in `finance.py`. A derived metric must have input IDs and a versioned formula. Handle missing facts explicitly, and update `METHODOLOGY.md` and tests with a reference case and relevant failure cases.

Metrics such as ROIC need explicit invested-capital and adjustment policies. They should not be introduced by asking an LLM to infer a number from memory.

## Add a data source

Keep network operations outside arbitrary model-written URLs. Define an allowlisted connector with rate limits, bounded response sizes, retries, immutable source snapshots, and a clear license/usage policy. Normalize facts without losing publication dates or units. Update coverage warnings so the client does not overstate the new connector's scope.

## Change the live model

Set `LLM_PROVIDER` and its model variables (`OPENROUTER_MODEL`, `GROQ_MODEL`/`GROQ_SEARCH_MODEL`, or `GEMINI_MODEL`) and restart. Verify that the account/model supports structured output through the pinned ADK/LiteLLM releases. The defaults are configurable because provider availability can change. Adding a different provider should use an ADK-supported connector rather than a parallel hand-written orchestration stack.

## Live OpenRouter migration verification

The locally configured OpenRouter key was accepted. Live web search returned sourced company/SEC results, structured selection parsed successfully, and identity verification resolved Atmus Filtration Technologies (ATMU) from SEC directory data and a cited filing CIK. The search prompt was corrected to send the actual description as the user message rather than a generic ADK instruction.

A live company run passed the researcher and business-quality agent after citation fields were constrained to exact evidence IDs. A subsequent request returned HTTP 402 for insufficient credits or a key spending limit. Further paid calls were stopped; the full analyst/client workflow has not completed live with that account. A read-only key check succeeded and reported no configured key-level spending cap, so available account credits and request token reservations should be checked.

Saved diagnostic discovery ID: `94edbbd40d294f31818192d23c21be2a`. Its company report is `4e1d73d1d7094e9582b5fdc1e743c192`. Both preserve partial evidence and the failure instead of presenting an investment conclusion. These are integration checks, not an investment recommendation.

The full offline suite passed 45 tests after the schema fix; two additional SEC CIK resolution regressions also passed in the targeted discovery suite. Browser rendering remains unverified; HTTP assets, API behavior, JSON exports, and JavaScript syntax were checked.

## Live Groq verification

The configured Groq key passed a real financial-health ADK agent with strict structured output and constrained evidence IDs. A native browser search initially returned a message/completion-length error. A small direct diagnostic confirmed the browser tool worked, but used over 91,000 input tokens from server-side browsing. Discovery now asks for shallow snippets/company profiles, uses low reasoning effort, and limits generated output to 2,048 tokens.

The resulting live ADK search passed in about two seconds, reporting 4,860 input and 239 output tokens. Its executed-tool metadata supplied one usable source and one evidence record. A separate ADK structured selector successfully produced one candidate from that evidence. A subsequent HTTP discovery run selected SEC-verified Regal Rexnord (RRX). The original full analysis request exceeded the account's 8,000-token-per-minute allowance. Compact context, adaptive fitting, reversible citation aliases, lossless warning grouping, and response-header pacing address the tested request sizes. Results vary with query and account quota.

Mocked protocol tests exercise real ADK/LiteLLM request conversion for both Groq and OpenRouter. They check provider-specific models, strict JSON and allowed citations, separation of browsing from JSON generation, source retention, and rejection of unsourced discovery. A regression simulates hidden server-side search usage exceeding the run budget and checks that the run stops after that response. No investment-performance claim follows from these integration checks.

The final real-company verification ran all seven reasoning roles through live Groq/ADK in one bounded research round: researcher, business quality, financial health, valuation, challenger, lead, and client. Saved run: `78932a4bdb584aefa5ba07afab50979d`. All seven outputs validated, with no execution error. The run used seven requests, 35,002 input tokens and 4,667 output tokens, taking about 280 seconds including quota waits. Its status is `incomplete` because material evidence questions remain unanswered; the client summary is present. This is a valid abstention, not a successful investment thesis. Three-round live behavior and arbitrary discovery requests are not established by this single-round example.

An earlier client response attempted to set a decision despite its presentation-only role. Generated schemas now constrain every non-lead recommendation to the sole value `no_decision`; the lead retains its decision schema. Runtime checks also remain. Mocked HTTP regression tests cover both the schema restriction and rejection of an invalid client decision.

The complete offline suite passed 59 tests after these fixes. Dependency consistency (`pip check`) and frontend JavaScript syntax (`node --check`) passed. A Node simulation executed the actual dashboard initialization for configured Live, credential-free Demo, failed configuration, and submission before configuration; all cases passed. The restarted server returned `provider=groq` and `default_mode=live`, with HTTP dashboard assets available. Browser rendering remains unverified because browser access was unavailable.

## ASML live input check

Submitting `ASML` through the live discovery workflow resolved the ticker through the SEC directory. The server ran the seven company agents on Groq through Google ADK. A one-round test took about 278 seconds, including rate-limit waits. The researcher used the latest available 20-F and a 6-K. An older 20-F exceeded the download limit and appears in the coverage warnings.

All seven agents returned validated responses. The 18 distinct citations resolved to saved evidence or calculations. Check interpretations separately. The lead still needed support for growth assumptions, discount rates and the split between maintenance and expansion spending. The API records `incomplete` with `stop_reason=research_round_limit`. The dashboard displays **Report ready · Open questions** when a client memo and open questions are present. The test used one round to limit API usage. The dashboard still allows up to three rounds with the current configuration.

To reproduce the check, select **New research → Describe the companies I want**, enter `ASML` and choose **Find & research companies**. This uses live provider quota. Confirm that the linked report opens, the financial history displays USD with an ECB reference date and **Team activity** shows the agent outputs. The dashboard Markdown and JSON exports should agree with the charts. A direct API request without the currency query should retain EUR.

All 63 offline tests passed. Local HTTP checks verified the dashboard link, live Groq configuration, saved report and both exports. A Node simulation rendered the saved response and checked direct navigation, the summary, open questions, agent activity and currency labels. Visual browser rendering was not tested.

## Testing additional company sources

Run `.venv/bin/python -m unittest discover -s tests -q` from the project root. The offline suite passed 74 tests. The tests in `test_research_sources.py` cover SEC exhibit paths, filing dates, duplicate sources, unretrievable documents, web content provenance, search budgets, guidance ranking and a two-round exchange. In the exchange the lead asks about refinancing and the next round supplies a different 8-K and an additional web excerpt. The Groq protocol test uses mocked HTTP to exercise the ADK browser tool. Tests make no billable provider calls.

The live ASML example used one round with one web request and seven analysis requests. The two filings, three EX-99 exhibits and a provider excerpt from investor.asml.com are saved in the local [test report](http://127.0.0.1:8000/?run=d9e88a07daaa4e169cddc83f6ea0127b). The report contains unresolved questions. The researcher and client cited updated guidance while the lead claimed it was missing. Treat the original documents as authoritative. The final ranking changes pair a recent numerical outlook with an annual risk passage when both are requested. The lead prompt asks for reconciliation, and all agents are instructed to distinguish missing previews from missing disclosures. These last refinements were checked against saved sources and the offline suite. A new live run would be needed to evaluate the resulting model judgments.

Local HTTP checks validated both exports, all six document snapshot hashes and all four distinct citations. A Node simulation checked the web preference, linked claims, source counts, activity and euro financial displays. The live check did not exercise multiple rounds. The example links to this workspace’s local database.

## Evaluating targeted research

Run `.venv/bin/python -m unittest discover -s tests -p test_targeted_research.py -v` for the focused tests. They cover local answers, separate questions, search limits, cached filings, agent selection, compact prompts, citation recovery and specific financial disclosures. The [research guide](RESEARCH.md) explains how to inspect a report.

For an offline comparison, we rebuilt the first-round instructions and JSON schemas for the researcher, three specialists, challenger and lead using the same two saved reports before and after the change. We held the saved model answers fixed, included up to 16 excerpts per report and used the default broad question for empty inputs. We summed the application's input token estimates for the six prompts.

| Saved report | Previous estimate | Targeted estimate |
| --- | ---: | ---: |
| ASML | 29,955 | 22,027 |
| NVIDIA | 27,547 | 21,399 |
| Combined | 57,502 | 43,426 |

The combined estimate fell by about 24%. This comparison excludes provider browsing, generated output, later rounds and the client summary. It measures prompt size only. It cannot predict billing or prove that the analyst's conclusions improved.

## Future evaluations

Build manually checked real-company extraction cases before expanding coverage. Compare specialist roles against a single analyst on identical evidence and budgets. Assess claim support, missing risks, abstention, and client-summary fidelity. Evaluate portfolio results separately with point-in-time data, delistings, costs, walk-forward holdouts, and prospective paper portfolios. Modern models can remember later outcomes, so date-filtered retrieval alone does not prevent historical leakage.
