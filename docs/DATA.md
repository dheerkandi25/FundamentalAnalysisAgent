# Data, evidence, and persistence

## Live sources

The Groq provider can supply discovery excerpts through native browser-search metadata and the shared citation transport. See [Groq](GROQ.md). The SEC connector supplies the financial figures. Company research can also use cited web excerpts.

The SEC connector resolves a ticker through `company_tickers.json`, then retrieves submissions and `companyfacts` JSON. The latest annual filing determines which documents to read from recent submissions.

| Annual form | Initial documents requested | Supported US GAAP reporting currencies |
| --- | --- | --- |
| 10-K | Latest readable 10-K and one 10-Q | USD |
| 20-F | Latest readable 20-F and one 6-K | USD, EUR or GBP |

The downloader tries up to two annual filings to get a readable annual report. It defers the second annual report for comparison questions and the proxy statement for governance, incentives and compensation questions. The [research guide](RESEARCH.md) explains how it reuses verified snapshots.

### Additional SEC filings

At the start of each live round the application selects up to one current report from the issuer’s SEC submissions through the report cutoff. For 10-K issuers it prefers 8-K earnings updates under Item 2.02. Questions about credit, leadership, transactions or accounting can prioritize relevant item numbers. For 20-F issuers it looks for 6-K results or shareholder meeting documents using filenames and descriptions. It checks each selected accession once, including the initial 6-K if selected. The reader looks up the filing index and attempts up to three HTML EX-99 attachments from that same accession. Earnings releases, slides and supplemental statements can contain unaudited figures, projections or statements from management. Some reports contain unrelated events. PDF files, images and attachments without sufficient readable text are skipped.

See the [SEC Form 8-K](https://www.sec.gov/files/form8-k.pdf) for item definitions and an [ASML results exhibit](https://www.sec.gov/Archives/edgar/data/937966/000162828026025147/pressreleasefinancialresul.htm) for an example of an earnings release.

Interim figures are excluded from annual calculations. When a filing exceeds 32 MB, the connector records the missing document and continues with other evidence. The size limit still applies to required SEC JSON files. A report without readable annual filing text cannot clear the evidence checks.

The SEC connector accepts only official SEC HTTPS hosts. Downloads are bounded at 32 MB, use a descriptive SEC User-Agent, and are globally throttled within the process to no more than approximately four request starts per second. Selected HTTP/network errors get at most three total attempts. This is below the SEC's documented ten-request-per-second maximum, but multiple processes would need a shared limiter. [SEC access guidelines](https://www.sec.gov/about/developer-resources)

The public APIs do not require API keys. `companyfacts` aggregates standard taxonomy facts for the entire filing entity; it does not supply every custom tag, segment, footnote, or narrative. [SEC API documentation](https://www.sec.gov/search-filings/edgar-application-programming-interfaces)

### Optional web evidence

Discovery uses provider-backed web search for broad descriptions. Its shortlist and grounding records are separate from the evidence for each company. [Discovery](DISCOVERY.md) explains that step.

The dashboard enables **Search the web for unanswered questions** for live Groq and OpenRouter research. API and CLI callers opt in. The researcher checks local coverage before dispatching public topics to the search provider. The default allowance is two additional model calls for each company report, across all rounds. Provider-side browsing may use several lookups per call. Queries use the SEC company name and symbol, predefined topics, up to two requested years and up to three matching terms selected from the issuer’s filings. The analyst prompts still go to the configured AI provider. Keep sensitive information out of requests. See [targeting and limits](RESEARCH.md).

Only provider-returned text from HTTPS citations or executed search tools can enter company evidence. The application requires an issuer text match, excludes duplicate URLs, and retains up to three new excerpts per search. Each web snapshot is a JSON record with the query, provider, URL, title and up to 60,000 characters of source content. The local application does not visit these external URLs. An issuer name match can be ambiguous. Retrieval time is separate from publication date. Confirm dates, authorship and context at the original source. Web excerpts cannot change the annual financial data or substitute for a readable annual filing.

Missing optional sources are recorded in **Sources by research round** or coverage warnings. A provider error on an optional search allows SEC analysis to continue. The shared budget and deadline still apply to the whole investigation. The application skips a search if it would leave fewer than seven calls for the current analysis and client. A provider can consume more tokens than expected during search. Demo mode makes no network requests. Gemini company reports use SEC documents only.

## Normalization rules

- Preserve raw `us-gaap` tag names and use one reporting currency throughout a report. Keep share counts in shares.
- Include available annual disclosures and amendments from the selected family (10-K or 20-F) through the UTC cutoff. For 20-F filings, use the currency of the most recent supported annual revenue observation. Ambiguous currencies and IFRS-only filings stop the run with an explanation.
- For flow metrics, require an annual duration of 330–380 days; quarterly and YTD periods are excluded.
- Keep at most seven recent period ends per metric.
- At a period end, choose the latest filing date; on a tie, prefer the configured tag alias and deterministic accession order.
- Flag differing disclosures for the same metric/tag/period rather than silently concealing restatements.
- Preserve the original currencies during ingestion and calculation. Only the [USD display](DASHBOARD.md) applies an exchange rate. Do not infer unsupported custom tags.
- Preserve instant balance-sheet facts separately by metric, while grouping them by annual end for display. Current-debt coverage is partial and must not be interpreted as total indebtedness.
- Only combine annual flow inputs with matching start and end dates in calculations.

This is latest-filed research, not a historical point-in-time dataset. Although facts carry filing dates, filings can restate prior periods. User-supplied quote dates do not change the evidence cutoff. Share counts are not automatically reconciled across stock splits.

## Evidence identifiers

| Kind | Example | Meaning |
| --- | --- | --- |
| Financial fact | `fact:revenue:2025-12-31:ACCESSION` | Metric, period end, selected source accession |
| Derived metric | `metric:free_cash_flow:2025-12-31` | Reproducible calculation with input IDs |
| Narrative passage | `excerpt:DOCUMENT_HASH:START` | Normalized document text character offset |

Retrieval ranks overlapping 1,800-character passages every 1,400 characters. Up to 16 passages per round are retained, prioritizing distinct source families and documents. The current selection goes to the front of the next prompt. Earlier evidence remains in the report. Groq previews focus on terms relevant to each analyst and the lead’s questions. Recent, numerical guidance and annual risk disclosures receive additional weight when applicable. This lexical ranking can miss context. Offsets refer to normalized text. A citation count shows distinct retrieved passages cited across the report. It does not measure agreement or reliability.

Every fundamental agent claim must cite one or more known IDs. Those IDs are enumerated in the model response schema. An invented ID still rejects the output and fails the run; this release does not automatically repair citations or rerun billable requests. Summary interpretation is not mechanically verified by the ID validator.

## Stored records

`DATA_DIR` contains:

```text
data/
  research.sqlite3        requests, statuses, report JSON, public agent events
  research.sqlite3-wal    may exist while SQLite is active
  research.sqlite3-shm    may exist while SQLite is active
  sources/SHA256          exact original response bytes, content addressed
```

`runs` stores immutable request identity, created/updated timestamps, current status, latest report checkpoint, and error. `events` stores timestamped agent reports and workflow messages. A new follow-up uses a new run ID plus `parent_id` and an incremented report version. Original parent records are preserved.

Each source snapshot records URL, SHA-256, content type, retrieval time, and byte size. Identical bytes reuse the same stored source file. Source caching only deduplicates storage; live runs fetch sources anew. The UI can download an original snapshot only when its hash belongs to the requested run, as an attachment rather than active HTML.

No database encryption, automatic retention, user authentication, or backup scheduler is implemented. Treat mandates and questions as potentially sensitive local records. Stop the application before copying the whole data directory for a consistent simple backup. Do not commit it.
