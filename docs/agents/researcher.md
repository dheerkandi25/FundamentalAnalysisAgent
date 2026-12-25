# Researcher agent

**ADK name:** `researcher`. **Prompt:** `ROLES['researcher']` in `agents/roles.py`. **Retrieval:** `ResearchAgent.retrieve()`, `agents/passages.py`, `providers/sec.py`, `providers/filings.py` and `providers/research.py`.

## Purpose

Compile the factual dossier and answer specific questions from the lead. Distinguish reported facts, management assertions, conflicting evidence, and unavailable information. The researcher does not select investments.

## Inputs

- Annual normalized financial facts and their source accessions.
- Relevant excerpts retrieved from the growing collection of filings, exhibits and optional web excerpts.
- Current research questions and their acceptance criteria.
- The investor mandate, coverage warnings, and prior lead context where applicable.

## Behavior

For a live report, the application retrieves SEC source files before agent execution. For each round, the research component scores filing chunks against the lead's questions, then the ADK agent synthesizes the selected evidence. It can propose additional questions through the shared contract.

For an issuer such as ASML, the researcher receives US GAAP financials from Form 20-F in the reporting currency. The app keeps ASML's filed amounts in euros and displays them in dollars on the [dashboard](../DASHBOARD.md). It can use Form 6-K for context and keeps interim figures out of annual calculations. See [Data coverage](../DATA.md) for supported filings and currencies.

The [research guide](../RESEARCH.md) explains local evidence checks, search budgets and follow-up routing. Each round can add a new current report and its exhibits. If company web research is enabled on Groq or OpenRouter, the search agent can also gather external evidence using public topics. Critical lead questions take priority in the next round. Unsupported claims and publication dates stay unresolved. Web findings do not replace annual facts. See [source selection and limits](../DATA.md).

## Output and handoff

A cited research summary, supported claims, unresolved gaps, and potential questions. `recommendation` must be `no_decision`. The specialist reviewers receive this result alongside the original evidence. The lead decides which questions merit another round.

Example request: “Find the debt maturity schedule and determine whether a large refinancing falls inside the investment horizon.” A useful answer cites the maturity disclosure or explicitly records its absence. A statement that debt is safe without evidence is unacceptable.

## Failure handling

Missing source text becomes a coverage warning or insufficient-evidence outcome. Invalid schemas or unknown citations reject the agent output and stop the workflow. Retrieval can miss relevant sections; inspect source snapshots when a decision depends on an absent passage.

The workflow saves retrieved passages before each researcher synthesis. If a later agent fails, you can inspect the passages in **Evidence library** and any validated responses in **Team activity**.
