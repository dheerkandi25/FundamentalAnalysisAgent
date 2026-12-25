# How the researcher follows up

## What to do in the dashboard

Start **New research → Research a company**. You can ask one precise question under **Investment mandate & initial question**. An example is “What debt payments are due in each of the next five years, and what covenants apply?” Keep **Search the web for unanswered questions** checked to allow optional public searches.

For a saved report, go to **Analyst notes → Research this question**. Check the prefilled question and criteria before choosing **Investigate question**. This starts a linked, potentially billable investigation. Previous reports stay unchanged. A follow-up needs a completed or incomplete parent. If an older run failed, start a new report.

## What runs and when

1. **Read the primary sources.** A company report refreshes the SEC directory, submissions and annual financial facts. The first pass reads the latest annual and interim reports and can check a recent earnings disclosure and its exhibits. It can try a second annual filing when the first is unreadable. An older annual comparison or proxy is otherwise deferred until relevant questions arise.
2. **Check the question locally.** The application looks for the requested measures and years, scores passages separately for each issue and checks for relevant outlook, customer concentration or risk disclosures. A question for one annual figure can use the filed figure directly. Questions about a split, cause or segment need more detail. A keyword match identifies something to read. The researcher must still decide whether it answers the question.
3. **Search only when needed.** Without an initial client question the first pass uses SEC evidence. The lead identifies what could change its judgment. For a client question or subsequent lead request, the researcher can issue a targeted public query for a missing detail. The researcher checks critical questions first, skips duplicate queries within the report and records unsuccessful searches separately. Disabling this option leaves SEC retrieval active. Broad discovery by business description has its own search step.
4. **Review the answer.** The first round includes business quality, financial health and valuation reviews. Later rounds rerun the relevant specialists. Unclassified topics rerun all three. Each round still runs the researcher, challenger and lead. Previous findings carry their source IDs forward. If the lead lists unresolved issues without explicit questions, up to three can become next-round requests. A rejection, repeated requests, no more work or the configured limits end the loop.
5. **Report the evidence.** The client agent is instructed to explain what was verified, what remains uncertain and why it matters. A partial excerpt cannot prove an entire filing omitted a figure. Unavailable or conflicting material details can still prevent a conclusion. Never treat a search miss as a zero or evidence of absence.

## Sources and limits

The researcher uses the existing Groq or OpenRouter search agent to look for dated investor releases, transcripts, regulator actions, industry data and other public evidence. The local server does not download arbitrary URLs from model output. Search queries use the issuer name, symbol, topic, relevant years and up to three terms selected from repeated capitalized names or acronyms in filing text. The system does not paste the user's mandate or full question into a browser query. The AI provider still receives questions and evidence for analysis.

Only provider-returned citation or tool text with an HTTPS URL and issuer match is eligible. Each successful search can add up to three excerpts. Check the original pages and dates before relying on them. A name match can be ambiguous. Provider coverage varies and pages behind a paywall, login or access block may be unavailable. External commentary cannot overwrite the structured annual financial facts.

Annual filings, exhibits and filing indexes can be reused from the last four saved live runs for the ticker. The application checks the exact SEC archive URL, HTML content type and saved content digest. A missing or damaged copy triggers a fresh request. New filings use different accession URLs. Original download timestamps remain in the snapshots.

## Controlling time and cost

Edit the local `.env` only if you want different limits. Restart the server after changing it.

| Setting | Default | Effect |
| --- | ---: | --- |
| `MAX_RESEARCH_ROUNDS` | 3 | Maximum investigation rounds, including the initial pass |
| `MAX_COMPANY_WEB_SEARCHES` | 2 | Maximum optional web model calls across all rounds per company, adjustable from 1 to 6 |
| `MAX_WEB_INPUT_TOKENS` | 30,000 | Stop additional company web calls after observed search input reaches this threshold |
| `GROQ_PROMPT_TOKEN_BUDGET` | 5,500 | Estimated instruction and schema limit per Groq analysis call |
| `MAX_MODEL_CALLS` | 32 | Overall model request limit |
| `MAX_TOTAL_TOKENS` | 300,000 | Overall token budget, also shared across children of a discovery run |
| `MAX_RUN_SECONDS` | 900 | Time budget in seconds |

Provider-hosted browsing can open several pages in one request. A single request can exceed the search threshold before usage is known. This is a stop for subsequent calls, not a hard spending cap. [Groq documents browser-search token usage](https://console.groq.com/docs/tool-use/built-in-tools/browser-search). The application uses low reasoning effort and asks for a focused source section. Local filing retrieval and passage ranking use no model tokens.

The application allows one narrowly scoped recovery per Groq company investigation if the provider rejects an empty citation list. It preserves already validated reviews, resumes at the failing role and enforces the same citation schema. It does not retry rate limits or authentication errors. A second invalid answer stops the workflow.

## Reading the audit trail

Open **Evidence library → Sources by research round**. The page shows each question, available local sources, public queries, provider input counts when available, and search outcomes. Some materials may be relevant to more than one issue. Check **Team activity** to see which agent actually cited each source.

In a new JSON export, `source_rounds[].evidence_checks` links each zero-based question index to candidate evidence and its retrieval status. `source_rounds[].searches` records web queries, notes, new document IDs and observed input tokens where available. `rounds[].carried_specialists` lists reused reviews. `usage.citation_retry` names the retried role after a successful recovery. Older reports may lack these fields. See [API](API.md), [source handling](DATA.md) and [financial calculations](METHODOLOGY.md).
