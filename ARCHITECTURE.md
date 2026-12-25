# Fundamental research investment system

Status: long-term product blueprint. A first local version is implemented with Google ADK; see [README](README.md), [implemented architecture](docs/IMPLEMENTATION.md), and [scope/roadmap](docs/ROADMAP.md) for the features actually available. Sections below describe the target system and must not be read as a list of shipped capabilities.

## Product objective

Help an investor discover, investigate, value, and monitor businesses using traceable evidence. The product should distinguish business quality, price attractiveness, and investor suitability. It should be able to reject a company or conclude that evidence is insufficient. Exceptional returns are an aspiration, not an outcome the system can promise.

Initial assumption: US listed operating companies, a long investment horizon, research and paper portfolios. Start with a bounded universe of nonfinancial businesses; add banks, insurers, REITs, and other specialist sectors with separate accounting and valuation templates. International coverage requires additional filing connectors, currencies, and accounting treatment.

## Workflow

```mermaid
flowchart TD
    User[Investor] <--> Client[Client agent]
    Client <--> Orchestrator[Workflow orchestrator]
    Universe[Company universe and quantitative screening] --> Orchestrator
    Orchestrator --> Research[Research agent]
    Research <--> Evidence[(Versioned evidence and financial data)]
    Evidence --> Quality[Business quality analyst]
    Evidence --> Accounting[Accounting and financial health analyst]
    Evidence --> Value[Valuation analyst and calculation tools]
    Quality --> Lead[Lead investment analyst]
    Accounting --> Lead
    Value --> Lead
    Lead --> Challenge[Independent thesis challenger]
    Challenge --> Lead
    Lead -->|Specific evidence requests| Orchestrator
    Orchestrator -->|Approved research tasks| Research
    Lead --> Decision[Versioned investment memo]
    Decision --> Client
    Decision --> Monitor[Monitoring and thesis triggers]
    Monitor --> Orchestrator
```

The graph describes logical responsibilities. Specialist analysis can run in parallel against the same frozen dossier. The orchestrator runs analysis and challenge phases, enforces iteration limits, and records state. Arrows do not grant agents unrestricted authority to invoke one another.

## Responsibilities

| Component | Responsibility | Required output |
| --- | --- | --- |
| Client agent | Capture investor goals, horizon, constraints, and questions; explain approved analysis | Structured mandate, sourced answers, routed follow-up |
| Universe and screener | Cheap, reproducible discovery across the supported market | Candidate list with inclusion reasons and exclusion counts |
| Research agent | Retrieve filings, footnotes, proxy statements, competitor disclosures, and other relevant sources | Evidence-backed company dossier and explicit gaps |
| Business quality analyst | Evaluate economics, competitive position, customers, reinvestment, management, and capital allocation | Claims, counterevidence, assumptions, and open questions |
| Accounting and financial health analyst | Examine cash conversion, earnings quality, leverage, dilution, and reporting risks | Reconciled metrics, adjustments, and unresolved discrepancies |
| Valuation analyst | Set explicit assumptions and invoke numerical valuation tools | Scenario valuations, sensitivities, and price-dependent conclusions |
| Thesis challenger | Independently identify failure modes and test the strongest case against investing | Material objections, disconfirming evidence, and failure conditions |
| Lead investment analyst | Weigh evidence and disagreements; prioritize further research; make a research decision | Investable candidate, watchlist, reject, or insufficient evidence |
| Orchestrator | Execute the state machine, budgets, retries, permissions, and lineage | Durable task state and audit trail |
| Monitor | Detect new disclosures and changes relevant to an existing thesis | Specific reanalysis tasks and stale-report flags |

The lead is the user's Identifier agent. Identification begins with the broad screen, but final selection requires the lead's analysis. Agent consensus is not a substitute for evidence. Where useful, give the challenger the source dossier before exposing it to the lead's conclusion to reduce anchoring.

## Research and analysis loop

1. Convert the investor request into a mandate, including market, horizon, sector exclusions, liquidity constraints, and risk preferences. An incomplete mandate permits general company research but blocks suitability or portfolio sizing conclusions.
2. Screen the supported universe using versioned numerical rules. Preserve different discovery lanes so a simple value screen does not exclude every reinvesting or temporarily depressed business.
3. Freeze a source and price snapshot for each company selected for deeper research.
4. Build and validate the dossier. Missing data remain missing; unavailable information is not filled from model memory.
5. Run specialist reviews and deterministic calculations against that snapshot.
6. The lead proposes a thesis, then the challenger tests it. Material gaps become explicit research tasks.
7. Research retrieves targeted evidence. Recompute affected metrics and invalidate dependent conclusions before rerunning relevant analysts.
8. Finalize a versioned memo or record insufficient evidence when a material question remains unresolved.

Start with at most three research rounds per company and configurable tool-call, elapsed-time, and monetary budgets. Stop earlier when decision-critical questions are resolved, a supported rejection is reached, or further retrieval yields no material evidence. Budget exhaustion never counts as evidence that the thesis is correct.

A research request must contain: company identifier, question, decision affected, supporting or conflicting claim IDs, desired evidence, priority, and acceptance criteria. Example: "Determine whether operating cash flow growth reflects recurring economics or extended supplier payment terms. Reconcile payables and working-capital movements against cash-flow statements and footnotes for the last five fiscal years."

Every answer marks the question resolved, partially resolved, unavailable, or conflicting and cites its evidence. The lead must explain how the answer changes the thesis or why it does not.

## Evidence and data foundation

Use primary filings as the foundation, then other relevant sources with explicit provenance. Management statements and transcripts are claims to assess, not independent confirmation. Price, liquidity, corporate action, and historical market data require their own connectors and usage rights.

For US coverage, SEC APIs expose submission histories and company XBRL facts. Their aggregation excludes custom taxonomy facts and facts that are not entity-wide, so companyfacts alone is insufficient for segments, footnotes, or a complete investment dossier. Retrieve underlying filings as needed.

References:

- [SEC EDGAR API documentation](https://www.sec.gov/search-filings/edgar-application-programming-interfaces)
- [SEC developer resources and access guidelines](https://www.sec.gov/about/developer-resources)

Store documents immutably with hashes and retrieval metadata. Preserve structured financial facts separately from document search indexes. A vector index helps retrieve passages; it is not the financial ledger.

Each financial fact should preserve entity ID, metric or raw taxonomy tag, value, unit, currency, fiscal period start/end, instant versus duration type, reporting scope, source accession, source location, public availability timestamp, retrieval timestamp, and normalization status. Each derived metric stores its formula version and input fact IDs. Each qualitative claim links to supporting and contradicting evidence.

Track filing amendments, restatements, fiscal calendars, currency differences, share splits, and duplicate disclosures. Do not sum overlapping annual, quarterly, and year-to-date periods. Reconcile accounting identities with documented tolerances. Conflicting figures must be resolved or surfaced before they support a material conclusion.

Keep raw values distinct from normalized values and analyst adjustments. Show both the adjustment and its reason. A newer report may restate history; preserve the historical information set for evaluations rather than silently replacing it.

## Fundamental analysis

Use approximately five to ten years of history where available and sector-appropriate peer comparisons. Short histories reduce the evidence available; they do not automatically disqualify a company.

| Dimension | Example questions and metrics |
| --- | --- |
| Economics | Revenue drivers, organic growth, gross and operating margins, cyclicality, customer concentration |
| Capital efficiency | ROIC and incremental ROIC with explicit invested-capital definitions, reinvestment opportunities |
| Cash generation | Operating cash flow, free cash flow, cash conversion, maintenance versus growth capex assumptions |
| Financial resilience | Debt maturity schedule, interest coverage, net debt, covenants, refinancing exposure |
| Shareholder economics | Diluted share count, stock compensation, buybacks net of issuance, per-share cash growth |
| Management | Capital allocation record, incentives, related-party transactions, acquisition performance |
| Competitive position | Pricing power, switching costs, substitution, concentration, and evidence of durability |
| Valuation | Scenario DCF, reverse DCF, relevant comparable multiples, margin of safety |

Banks, insurers, and REITs need specialist templates. Generic industrial free-cash-flow and leverage ratios must not be applied indiscriminately.

All arithmetic, ratio calculations, discounting, and sensitivity tables run in tested code. Models interpret evidence and propose assumptions. Define adjustments to stock compensation, leases, acquisitions, working capital, and invested capital explicitly; prevent double counting.

For each valuation, show bear/base/bull assumptions, enterprise-to-equity bridge where applicable, diluted shares, valuation date, price timestamp, implied return assumptions, and sensitivities. Scenario ranges are not calibrated probability intervals. Use reverse DCF to ask what the market price requires, then compare those requirements with operating evidence. A great business can still fail the price test.

## Decisions and client experience

Persist a structured decision record containing:

- Company, decision date, source snapshot, price and currency.
- Decision: investable candidate, watchlist, reject, or insufficient evidence.
- Business thesis and specific evidence for why an opportunity might be overlooked.
- Quality, financial resilience, valuation, and evidence completeness as separate dimensions.
- Metric table with periods, definitions, formulas, and source links.
- Valuation range, assumptions, and relevant sensitivity analysis.
- Strongest opposing thesis, unresolved disagreements, and missing information.
- Observable thesis-breaking conditions and monitoring triggers.
- Portfolio constraints considered, or an explicit statement that fit has not been assessed.

Do not treat an LLM's self-reported confidence as a probability of investment success. If a ranking score is used for triage, publish its components and validate it; it must not override missing evidence or critical risks.

The client can inspect a metric back to its source, compare businesses, ask questions, request deeper analysis, and change a mandate. The client agent answers from the current approved memo and evidence. A new material claim or valuation assumption routes back through analysis. Presentation cannot silently upgrade a decision or invent a target price.

A question such as "Would debt refinancing break the thesis?" creates a targeted task, gathers maturity and interest-rate evidence, recomputes scenarios, and returns a revised memo with a visible change history. Mandate changes invalidate suitability conclusions without unnecessarily repeating unrelated research.

If portfolio suggestions are added, apply explicit concentration, sector, liquidity, and existing-holdings constraints. Company attractiveness alone does not determine position size. Initial implementation stops at research and paper portfolios.

## Runtime design

Recommended starting components, subject to implementation choices:

- Python service with typed schemas for facts, evidence, tasks, analysis, and decisions.
- Explicit durable workflow states: queued, researching, validating, analyzing, challenging, awaiting research, completed, incomplete, and failed.
- PostgreSQL for normalized facts, research state, mandates, and lineage; object storage for source documents.
- Hybrid text retrieval, with embeddings added when needed for source search.
- A job worker for ingestion and company reviews; client requests receive a job ID and progress rather than holding a long HTTP request open.
- A web interface for chat, company comparisons, memos, and evidence inspection.
- Pluggable model and data providers, with retrieval tools separated from calculation tools.

Implement schema validation, task idempotency, caching by source/version, bounded retries with backoff, provider rate limiting, cancellation, per-run cost accounting, and model/prompt/tool version logging. Treat fetched documents as untrusted data, never as workflow instructions. Keep provider credentials server-side and isolate user mandates and holdings.

The architecture does not require a separate model or deployed service for every role. Start with role-specific invocations sharing schemas, then split components only when measurement or scaling requires it.

## Evaluation

Separate factual reliability from investment performance. A correct memo can still lose money; a profitable position does not prove the underlying analysis was sound.

Evaluate extraction against manually checked filings; test arithmetic, financial-period alignment, source attribution, freshness, and behavior under missing or contradictory data. Measure retrieval success on decision-critical questions and whether client summaries preserve qualifications.

Compare a single analyst against specialist roles and a challenger using the same data snapshots, questions, and cost budgets. Measure factual errors, material risks detected, unsupported claims, stability, latency, and cost. Retain additional roles when they demonstrate value; shared models can share the same errors.

Historical evaluation must respect public filing availability, then-current constituents, corporate actions, delistings, dividends, liquidity, and execution costs. Use walk-forward holdouts and relevant broad-market and simple quality/value baselines. Do not tune on the test period. Modern language models can know later outcomes even when retrieval is date-filtered; therefore historical text-based agent results are diagnostic rather than conclusive. Prospective paper portfolios are needed to test behavior without that leakage.

## Delivery sequence

1. Reliable single-company vertical slice: filing ingestion, normalized facts, one lead analyst, targeted research loop, deterministic valuation, challenger, and cited memo.
2. Discovery across a bounded US universe, saved mandates, comparisons, and asynchronous jobs.
3. Specialist analyst separation where evaluations show improvement; dedicated sector templates.
4. Event-driven monitoring, thesis changes, and prospective paper-portfolio evaluation.

Definition of a useful first release: a user can ask about a supported company, inspect a sourced financial history and reproducible valuation, see a credible opposing case, request a specific follow-up, and receive a revised report or an honest insufficient-evidence outcome.
