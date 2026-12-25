# Operations and troubleshooting

## Local runtime

Start from the repository root:

```sh
.venv/bin/python -m investment_firm serve
```

The server binds to `127.0.0.1:8000`. Use `--port 8001` if occupied. The server runs one research worker, with a small local queue. Use one process at a time; running CLI research and the server simultaneously is outside the supported concurrency model. SQLite records survive a restart, but in-memory ADK sessions do not.

Ctrl-C stops accepting requests and waits for the current research task. Force-stopping the process can interrupt a provider request. On the next server start, unfinished jobs are marked interrupted and are not automatically retried. Start a new run when appropriate; inspect the provider dashboard if request charges are uncertain.

## Common issues

| Symptom | Meaning / action |
| --- | --- |
| `No module named investment_firm` | Use the project's virtual environment and run `pip install -e .` |
| Setup required | Fill the key for `LLM_PROVIDER` (`GROQ_API_KEY`, `OPENROUTER_API_KEY`, or `GOOGLE_API_KEY`) and `SEC_USER_AGENT` locally; restart |
| Older research is missing from history | The dashboard only lists live reports. The CLI still has access to saved offline examples. |
| Groq pauses between agents | Response quota headers trigger cancellable waits for the token allowance to refill. Check Team activity; a run may take several minutes. |
| Groq request too large / HTTP 429 | Compact prompts reduce request size, but long inputs or account limits can still prevent execution. Narrow the question or use sufficient quota. The app preserves the live error. |
| OpenRouter model/access error | Check API access, credits and `OPENROUTER_MODEL`; choose a model supporting structured outputs. |
| OpenRouter HTTP 402/429 | Check credits/key spending limits (402), or quota/rate limits/provider capacity (429). No automatic retry is performed. |
| SEC HTTP 403 | Use a descriptive identity with real email, respect access policy, and check network availability |
| Unknown company or ticker | Under **Research a company**, start typing the company’s legal name and select the correct SEC listing. Check **SEC_USER_AGENT** if the directory request fails. |
| A company reports in EUR or GBP | Choose **Research fundamentals only**. The dashboard translates financial figures to USD. Quote comparisons still require underlying USD financials. |
| The dashboard cannot find a recent ECB rate | Check connectivity to www.ecb.europa.eu and reload the report. The saved analysis remains available in the original currency through the CLI. See [dollar conversion](DASHBOARD.md). |
| No supported annual figures | Check that SEC filings use US GAAP and a supported reporting currency. See [data coverage](DATA.md). |
| An older filing exceeded 32 MB | Inspect the skipped accession under limitations. Available filings and annual facts remain usable. |
| Valuation unavailable | Inspect missing inputs, negative proxy cash flow, period mismatch, or unsupported sector warnings |
| Run is incomplete | Read the unresolved questions, stop reason, and budget/coverage limitations; it is not a buy conclusion |
| Unknown evidence ID | An agent invented or mistyped a citation; output was rejected instead of silently published |
| Incomplete structured model response | Consider increasing output tokens and the total run budget after inspecting account limits |
| Model request/token budget exhausted | Inspect saved partial evidence; change limits deliberately or narrow the investigation |
| Browser cannot connect | Confirm the server is running, the selected port matches, and localhost access is permitted |
| Operation not permitted when binding | Your managed execution environment may require explicit permission to start a loopback server |

Provider calls use bounded timeouts. SEC downloads have up to three attempts; live model requests have automatic retries disabled so an ambiguous timeout is not silently duplicated. A model request can still incur charges before a timeout. The application does not automatically repair/retry invalid structured outputs.

## Privacy and security

Credentials are read server-side, not returned by `/api/config`, and excluded from committed files. The browser receives a boolean readiness indicator, not the key. Error text redacts the configured key. Never put credentials in the mandate or questions.

Live requests to the selected provider contain selected source text and financial facts, plus the mandate and questions. Avoid entering sensitive holdings or personal details until you have reviewed the provider's applicable data terms. Local SQLite contains the supplied mandate, questions, reports, and public agent events. Private model thought text is not logged.

Fetched filings and user questions are treated as untrusted context. Agent instructions forbid following embedded workflow instructions. This reduces prompt-injection exposure but is not a proof of immunity. Models receive no shell, brokerage, arbitrary-URL, or filesystem tool access.

The HTTP layer rejects foreign Host/Origin values, requires JSON POSTs, bounds body size, serves fixed static assets, and downloads source snapshots as attachments. These protections are for local use. Public deployment needs authentication, tenant isolation, a production server/queue, TLS, secret management, durable job ownership, monitoring, and a data-retention policy.

## Backup and cleanup

Stop the application and copy the entire configured data directory for a simple consistent backup. Original source hashes and report metadata must remain together. There is no automatic deletion or retention job. To reset a disposable demo workspace, stop the server and move the data directory aside; the application creates a fresh directory on restart. Preserve any research you need before doing so.
