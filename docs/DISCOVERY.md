# Describe companies to discover and research

Start with a company name or describe the types of businesses you want to research. Neither path requires a share price.

## Research one company

1. Open **New research → Research a company** and type the company name. A ticker is optional.
2. Check the company and ticker shown below the input. For example, entering `Apple` resolves to Apple Inc. (AAPL). If a list appears, select the correct SEC listing. The CIK identifies the issuer, which may have multiple listed securities.
3. Optionally add a question or change the mandate. Select **Begin research** to start a live report.

The local server searches a one-hour in-memory copy of the [SEC company directory](https://www.sec.gov/files/company_tickers.json). Typing sends the name to the local server. Only a public directory request goes to the SEC. Lookup does not start an investigation or call a model. The researcher fetches the current directory again when the investigation starts.

Matching ignores capitalization, punctuation and common legal endings such as Inc. and Corp. Full legal names take precedence over shortened forms. A unique exact ticker works too. If a name overlaps another issuer’s ticker, select from the list or prefix the intended ticker with `# Describe companies to discover and research

Start with a company name or describe the types of businesses you want to research. Neither path requires a share price.

## Research one company

. A name with multiple symbols may resolve when the issuer is the same and one symbol is spelled out in the name. Partial names and ambiguous listings require selection. Try the legal name if a brand is missing. [Google](https://abc.xyz/) and [Facebook](https://about.fb.com/news/2021/10/facebook-company-is-now-meta/) also provide suggestions for Alphabet and Meta Platforms respectively. These suggestions require selection.

The description form also detects direct matches, including requests such as `can you do research on Apple`. Broader descriptions such as `Find companies like ASML` still use discovery search.

## Browser flow

1. Select **New research → Describe the companies I want**.
2. Describe sectors, business models, financial traits, exclusions, and your research horizon.
3. Choose up to three companies. The default is two.
4. Click **Find & research companies**.
5. Review selection evidence and unverified criteria, then open each linked fundamental report.

Example:

> Find overlooked US manufacturers of essential industrial components with recurring replacement demand, consistent cash generation, manageable debt, and opportunities to grow over five to ten years. Avoid banks and speculative single-product businesses.

A simple description works too. Terms such as “hidden gems” are hypotheses, not measurable guarantees. Financial criteria are not considered satisfied merely because a search selected the company.

## Execution and evidence

Groq is also supported, using native browser search and returned tool-result sources instead of the OpenRouter plugin. The local workspace currently selects Groq. See [Groq](GROQ.md) for configuration, validation status, and account/tool limits.

An ADK `discovery_search` agent uses OpenRouter web search with Exa by default. The application extracts HTTPS citation excerpts or valid cited-response spans from provider metadata. Optional native Gemini mode uses Google Search supports instead. No grounded evidence means no shortlist; there is no memory-only fallback.

An ADK `discovery_selector` converts the description into research criteria, selects companies from that evidence, cites evidence IDs, and lists unverified criteria. Application checks verify tickers against the SEC directory. When a ticker is absent, an unambiguous exact legal company name can be resolved using the cited full name or the CIK in a cited official SEC filing URL. Conflicting issuers are rejected. The checks also confirm issuer mention, remove duplicate issuers/share classes, and apply the company cap.

Accepted candidates automatically enter the existing researcher → specialists → challenger → lead → client workflow. Each has its own report, and the original description becomes its research mandate. The company team is explicitly asked to distinguish verified matches, mismatches, and unknowns.

Identity validation proves a ticker/issuer association, not business quality or financial fit. A company-name check does not establish the truth of every search claim. The shortlist is bounded and is not an exhaustive market screen.

## Research without a quote

Research-only requests store `price=null` and an empty quote date. No default price is invented. Illustrative per-share valuation scenarios can still be calculated when inputs exist, but price upside and margin of safety are null. No price-based investment conclusion is made.

A completed neutral company report has `decision=research_only`. Critical missing business/financial evidence can still cause insufficient evidence; absence of a quote or illustrative valuation inputs alone does not block research-only mode. Supported rejection remains possible.

The **Research a company** form also offers research-only mode by default. Uncheck it to supply a quote for the existing price-comparison workflow.

## Demo and budgets

The offline CLI and API example uses real ADK agents with a single fictional ACME company regardless of description. The browser only runs live research. It does not match arbitrary descriptions or find real companies. This exercises the full flow without network calls.

Discovery and every child report share one invocation, token, and time budget. Limits are never reset per company. Two rounds use thirteen company analysis calls plus up to two optional company web calls. A broad request adds two discovery calls across the whole shortlist. Three companies can exceed the default 32-call limit, and live reports can need more rounds. Partial and not-started results remain explicit.

Grounding may have charges separate from model tokens. One model invocation can execute multiple searches, so `model_requests` is not a search billing counter. Your description is sent to the configured model provider and its web-search service. No extra Exa key is needed. See [OpenRouter configuration](OPENROUTER.md) and [web search](https://openrouter.ai/docs/guides/features/plugins/web-search).

The UI displays source links and the provider's returned search-suggestion widget when available. That widget uses a sandboxed, script-disabled iframe. Original search metadata is saved as a JSON source snapshot. Full discovery web pages are not downloaded; SEC filings supply annual figures. Optional company searches use separate source records.

The original native Gemini search check returned HTTP 429. OpenRouter uses its own credits and web-search path. The app gives provider-specific authentication, credit-limit, and quota errors and does not silently retry. See [Development](DEVELOPMENT.md) for current live verification results.

## API and CLI

POST `/api/runs`:

```json
{
  "kind": "discovery",
  "description": "Find US industrial parts businesses with recurring demand and consistent cash generation.",
  "mode": "demo",
  "max_companies": 2
}
```

Broad descriptions must be 15–4000 characters. Live exact matches also work with shorter text. Poll the returned run ID and follow `report.children` to the company reports. Discovery accepts company identifiers in the description. Company requests carry `discovery_id`, which persists in follow-ups.

```sh
.venv/bin/python -m investment_firm discover "Find industrial suppliers with recurring demand and durable cash generation." --mode demo
.venv/bin/python -m investment_firm discover "Find essential industrial suppliers with durable customer demand." --mode live --max-companies 2
.venv/bin/python -m investment_firm analyze ACME --research-only
.venv/bin/python -m investment_firm analyze ASML --mode live --research-only
```

Exports use the existing Markdown/JSON endpoints. To refine an entire discovery, submit a new description. For company-specific questions, open that company's report and use its follow-up control.
