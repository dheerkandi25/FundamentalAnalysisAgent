# Implemented architecture

Version 0.4.0 supports description-based discovery and linked single-company research. See [Discovery](DISCOVERY.md) for the grounded search/selection stage and [Roadmap](ROADMAP.md) for exhaustive screening and monitoring extensions.

## Google ADK integration

`agents/runtime.py` defines `ADKRuntime` and constructs actual ADK `LlmAgent` objects with role-specific instructions, a Pydantic `AgentOutput` schema, an `output_key`, no automatic delegation, and model-budget callbacks.

Each live research round has three steps.

1. The researcher looks for answers to individual questions in annual facts, filings and previous findings. The SEC connector can add relevant reports or exhibits. The ADK search agent checks open public topics if enabled and within budget.
2. An ADK `SequentialAgent` starts with all three specialists, followed by the challenger and lead. Later rounds can reuse unrelated specialist reviews while rerunning the relevant specialists, challenger and lead. See [targeted research](RESEARCH.md).
3. Application decision checks and a bounded choice to repeat research.

The client is another ADK agent invoked after the final guarded decision. `Runner` executes agents using `InMemorySessionService`. The sequential reviews exchange outputs through `review_<role>` session-state keys. Each execution creates a fresh ADK session to limit unrelated history. Public reports and workflow events are persisted in SQLite; in-memory ADK sessions and private model reasoning are not persisted.

Specialists receive the research dossier without preceding specialist opinions; the challenger and lead receive the specialist reports. The client handoff includes the guarded decision, researcher, lead and opposing case, cited facts/passages, original client request, guardrails and limitations. It omits the full working context to keep presentation focused and within account limits. Groq additionally uses adaptive prompt views and reversible evidence aliases; see [Groq](GROQ.md).

`include_contents='none'` prevents transcript accumulation for structured reviewers. The search agent uses its fresh session's actual description as the user message so the web plugin receives a meaningful search query. Callable instructions provide the explicit dossier and preceding review outputs. The challenger is not given current/previous lead verdicts. The lead sees the challenger and specialists. This reduces one source of anchoring but does not make shared-model judgments statistically independent.

The researcher loop remains ordinary application control flow because retrieval, financial recalculation, stop conditions, database state, and decision restrictions must be deterministic. It is intentionally not a second framework and does not need an ADK `LoopAgent`. ADK owns model execution and the sequential agent stage.

Reference: [ADK agents](https://google.github.io/adk-docs/agents/llm-agents/) and [ADK sequential workflows](https://google.github.io/adk-docs/agents/workflow-agents/sequential-agents/).

## Data flow

```mermaid
flowchart TD
    Input[Validated client request] --> Sources[SEC connector or fictional fixtures]
    Sources --> Store[(SQLite + immutable snapshots)]
    Sources --> Finance[Deterministic financial calculations]
    Sources --> Expand[Additional SEC exhibits and optional web evidence]
    Expand --> Retrieve[Targeted passage retrieval]
    Expand --> Store
    Retrieve --> Research[ADK Researcher]
    Finance --> Review[ADK SequentialAgent: quality → accounting → valuation → challenger → lead]
    Research --> Review
    Review --> Check[Application decision checks]
    Check -->|More questions and remaining rounds| Expand
    Check --> Client[ADK Client agent]
    Client --> Report[Versioned report + exports]
```

The financial snapshot stays fixed. Each new round can add previously unread current reports, exhibits and web excerpts. Critical lead questions take priority. A client follow-up fetches sources again in a new linked report and retains the previous lead assessment as context. See [source selection](DATA.md).

## States and stopping

Normal states: `queued → researching → validating → researching → analyzing → challenging → analyzing → awaiting_research/presenting → completed/incomplete`.

`completed` means a valid workflow result such as watchlist/reject; it does not imply a complete investment investigation. `incomplete` means insufficient evidence or a budget limit. `failed` records execution errors. A server restart marks unfinished runs `interrupted` and does not automatically rerun potentially billable tasks.

Stop when the lead rejects, has no more questions or unresolved issues, repeats only already-issued questions, reaches the round ceiling, or exhausts a model/time budget. Critical open questions prevent a watchlist decision. Stopping never resolves a question by itself.

The lead consolidates specialist questions; specialist requests are not executed independently. Unavailable evidence is retained in each agent's `unresolved` field and surfaced in activity/export views. An absent question is not a guarantee that every material risk has been identified.

## Source code map

| File/module | Responsibility |
| --- | --- |
| `config.py` | `.env` loading, validated runtime limits, live prerequisites |
| `models.py` | Research request validation and shared validation utilities |
| `providers/sec.py` | Rate-limited SEC downloads, annual fact normalization, HTML text extraction |
| `providers/filings.py` | Question-based SEC filing selection and same-accession exhibit parsing |
| `providers/research.py` | Public topic selection and validation of optional company web evidence |
| `agents/requests.py` | Annual fact and disclosure checks, question prioritization and review routing |
| `agents/passages.py` | Passage ranking, source diversity and specialist previews |
| `providers/demo.py` | Fictional dossier and scripted role responses |
| `providers/openrouter.py` | OpenRouter through ADK LiteLLM |
| `providers/groq.py` | Groq strict-output and browser-search models through ADK LiteLLM |
| `providers/litellm_gateway.py` | Shared citation/tool-result preservation and HTTP client cleanup |
| `agents/contracts.py` | Pydantic ADK outputs, citation and role checks |
| `agents/roles.py` | Versioned role instructions and thin agent wrappers |
| `agents/runtime.py` | ADK factories, Runner, SequentialAgent, session state, callbacks, offline model |
| `agents/compact.py` | Groq prompt views, explicit coverage cuts, reversible evidence-ID aliases |
| `budget.py` | Run-wide invocation/token/time accounting |
| `finance.py` | Ratios, cash-flow history, scenarios and sensitivity calculation |
| `workflow.py` | Company research control flow and guarded decisions |
| `discovery.py` | Grounded candidate selection, SEC identity checks, shared budgets and linked research |
| `errors.py` | Credential-safe, actionable public errors |
| `storage.py` | SQLite records, events and content-addressed original sources |
| `reporting.py` | Markdown rendering with provenance |
| `companies.py` | SEC name and ticker matching, suggestions and the one-hour directory cache for the dashboard |
| `usd.py` | Dated ECB rate selection, local cache and USD presentation copies |
| `server.py` | Loopback HTTP interface, background job queue, source downloads |
| `cli.py` | Command-line interface |
| `static/` | Browser dashboard, report navigation and interactive SVG charts in `charts.js` |

## Runtime boundaries

The web server accepts only loopback hosts and same-origin browser requests. One background worker runs research serially. It accepts at most five active/queued jobs in normal local use; this is a local convenience limit, not a distributed queue guarantee. Do not run multiple server/CLI writers concurrently or expose this server publicly. Durable cross-process claims, authentication, tenant isolation, resumable jobs, and deployment hardening are future work.
