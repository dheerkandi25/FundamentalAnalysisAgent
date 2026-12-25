# API and CLI reference

The server binds only to `127.0.0.1`. Examples assume port 8000. This is a local development interface without user authentication; do not put it behind a public proxy.

## Endpoints

| Method | Path | Result |
| --- | --- | --- |
| GET | `/api/config` | Version, provider/model, max rounds, boolean live configuration readiness, `default_mode`; no secrets |
| GET | `/api/runs` | Up to 100 recent run summaries. Add `?mode=live` for live history only. Summaries include `company` and `latest_period` when available |
| POST | `/api/companies/lookup` | Resolve a company name or ticker and return any choices without creating a run |
| POST | `/api/runs` | Validate and enqueue a new research run; returns HTTP 202 with `id` |
| GET | `/api/runs/ID` | Request, status, report checkpoint, error, public events |
| POST | `/api/runs/ID/followup` | New linked report using the parent company's context |
| GET | `/api/runs/ID/report.md` | Markdown report attachment |
| GET | `/api/runs/ID/report.json` | Report-only JSON attachment |
| GET | `/api/runs/ID/sources/SHA256` | Original source bytes attached to that report |

POSTs require `Content-Type: application/json`. Bodies are limited to 16000 bytes. Requests with foreign Host/Origin headers are rejected. Unknown input fields are rejected. Typical failures: 400 validation, 403 origin/host, 404 unknown route/run/source, 409 unavailable export, 413 body size, 415 content type, 429 queue full.

## Dollar display

The dashboard requests `GET /api/runs/ID?currency=USD`. The same query works on `/api/runs/ID/report.md` and `/api/runs/ID/report.json`. Converted reports include `fx` with the source, rate, base currency, target, method, and observation date. Native USD reports need no `fx` object. A missing reference rate returns HTTP 503. See [the dashboard guide](DASHBOARD.md) for the conversion method.

Omit the query to retrieve the original analysis in the issuer’s currency. CLI output, user inputs and original source attachments retain their original content.

## Resolve a company name

```sh
curl http://127.0.0.1:8000/api/companies/lookup \
  -H 'Content-Type: application/json' \
  -d '{"company":"Apple"}'
```

Pass 1–160 characters. An unambiguous result has a `match` object with `company`, `ticker` and `cik`. Otherwise `match` is null and `choices` contains up to eight SEC listings. If `more` is true, refine the name for additional matches. No matches gives an empty array. HTTP 503 indicates a directory retrieval failure.

For a live company report, POST `{"mode":"live","company":"Apple","research_only":true}` to `/api/runs`. This starts billable research on a unique match. An unresolved name returns HTTP 400 and a list of possible matches without starting a report. Send the chosen `ticker` in place of `company` to select a specific listing. The stored request records the ticker, which follow-ups inherit.

## Company source controls

The optional boolean `web_research` works on ticker, discovery and follow-up requests. The API and CLI default to false for new reports. The dashboard selects it initially for live Groq and OpenRouter. Follow-ups inherit the prior setting unless overridden. An exact company lookup skips discovery. A broad description still needs discovery search even when company web research is off. Additional SEC disclosures are automatic.

```sh
curl http://127.0.0.1:8000/api/runs \
  -H 'Content-Type: application/json' \
  -d '{"ticker":"ASML","mode":"live","research_only":true,"web_research":true,"question":"How did guidance change since the annual report?"}'
```

See [live sources and costs](DATA.md) before running. The default maximum is two web calls per company. The server exposes the configured limit as `max_company_searches` in `/api/config`.

## Demo request

```sh
curl http://127.0.0.1:8000/api/runs \
  -H 'Content-Type: application/json' \
  -d '{"ticker":"ACME","mode":"demo","price":25,"mandate":"Long-term fundamental research"}'
```

Response:

```json
{"id":"32_CHARACTER_HEX_RUN_ID","status":"queued"}
```

Poll `GET /api/runs/ID` until the status is completed, incomplete, failed, or interrupted. The report is checkpointed during execution and may be partial. An API 202 indicates queue acceptance, not successful research.

## Description-based discovery

POST to `/api/runs` with `kind=discovery`, `description`, `mode=demo|live`, and an optional `max_companies` (1–3, default 2). Broad searches and demos need 15–4000 characters. Live mode also accepts shorter exact SEC tickers or legal names in `description`. Separate ticker and quote fields belong to the company endpoint payload.

For example, `{"kind":"discovery","mode":"live","description":"ASML"}` returns a discovery run ID. Poll its status. An exact match sets `report.direct_match=true` and starts one linked research-only report. Open `/?run=COMPANY_RUN_ID` using `report.children[0].run_id` to see the company report in the dashboard. See [Discovery](DISCOVERY.md) for the broader search flow.

GET `/api/runs/ID/search-widget` serves returned search suggestions in a script-disabled sandbox. Discovery source snapshots use the existing source-download endpoint. Discovery follow-ups must target an individual company report; refine the overall search with a new description.

## Research input

| Field | Type/default | Meaning |
| --- | --- | --- |
| `ticker` | String, `ACME` | Up to 10 letters/digits/dots/hyphens; demo accepts only fictional ACME |
| `mode` | `demo` or `live`; demo | Source and model execution mode |
| `price` | Positive finite number; quoted demo defaults to 25 | Required for live price comparisons; omit in research-only mode |
| `price_date` | ISO date; quoted demo defaults to today UTC | Required for live price comparisons; omitted in research-only mode |
| `mandate` | String, <=4000 characters | Research goals/constraints; not a suitability implementation |
| `question` | String, <=2000 characters | Optional initial investigation question |
| `parent_id` | Run ID or null | Normally managed by the follow-up endpoint |
| `research_only` | Boolean; false in API | True omits quote requirements and price-based conclusions |
| `web_research` | Boolean, false by default for new API requests | Enable supplemental web searches on Groq or OpenRouter |
| `discovery_id` | Run ID or null | Links an automatically selected company to its discovery |

Live mode requires configured credentials and a valid SEC identity before the run is created. It can still fail later because provider access, ticker coverage, or source availability has not been verified by configuration checks.

The dashboard always sends `"mode":"live"`. In `/api/config`, `default_mode` is always `live`. If `live_ready` is false, `live_error` provides the setup message and the dashboard disables submission. Direct API and CLI calls still default to offline fixtures when mode is omitted. Use `"mode":"live"` or `--mode live` for real research.

## Follow-up

```sh
curl http://127.0.0.1:8000/api/runs/REPLACE_WITH_RUN_ID/followup \
  -H 'Content-Type: application/json' \
  -d '{"question":"What happens if refinancing costs rise?"}'
```

Accepts a required nonempty question plus optional mandate, price, price_date and web_research. Ticker/mode are inherited and cannot be changed. The parent must have a completed or incomplete saved report. A live follow-up retains the previous quote unless replaced.

## Report structure

See [How the researcher follows up](RESEARCH.md) for `evidence_checks`, `searches`, and `carried_specialists`. Each entry in `source_rounds` records the questions, newly collected document IDs, selected passage IDs and applicable SEC and web search notes. Join these to `dossier.documents` and `excerpts` by ID. Web excerpt records include a retrieval time with a null filing date. Older reports can lack these fields.

The main report contains `run_id`, `parent_id`, `version`, `created_at`, `request`, `dossier`, `financials`, `rounds`, `lead`, `client`, `source_rounds`, `excerpts`, `decision`, `guardrails`, `limitations`, `complete`, `stop_reason`, and `usage`. Early failures can lack sections that were never produced; clients must tolerate that.

`complete` means the workflow reached a supported watchlist/reject conclusion, not that all investment research is complete. See [Data](DATA.md) for facts/IDs and [Agents](agents/README.md) for per-role report schemas.

`GET /api/runs/ID` includes wrapper fields `status`, `error`, and `events`; the JSON attachment includes only the report. CLI `show --format json` includes the whole run wrapper and events.

## CLI

```text
python -m investment_firm serve [--port 8000]
python -m investment_firm discover DESCRIPTION [--mode demo|live] [--max-companies N] [--web-research]
python -m investment_firm analyze [TICKER] [--mode demo|live] [--research-only] [--web-research]
    [--price NUMBER] [--price-date YYYY-MM-DD] [--mandate TEXT] [--question TEXT]
python -m investment_firm followup RUN_ID QUESTION [--web-research|--no-web-research] [--price NUMBER] [--price-date YYYY-MM-DD]
python -m investment_firm runs
python -m investment_firm show RUN_ID [--format markdown|json] [--output PATH]
```

Use `.venv/bin/python` from the root, or activate the environment first. The installed `investment-firm` command provides the same interface. Exit 0 means success; exit 1 indicates input/configuration/file errors; exit 2 means the research run ended incomplete or failed, with a saved partial report. The web API represents asynchronous failures in run status rather than changing the original 202 response.
