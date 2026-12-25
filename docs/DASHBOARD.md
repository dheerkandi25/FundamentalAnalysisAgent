# Company dashboard

Open [Fundamental Workbench](http://127.0.0.1:8000) while the server is running. The home page opens the most recent usable live report or active run. Only live reports appear in search and recent research. Opening a saved report does not call the AI provider. Press **⌘ K** on Mac or **Ctrl K** on Windows and Linux to search recent research.

Select **New research** and type a company name. A unique SEC match fills in the ticker automatically. If several listings match, select one before clicking **Begin research**. To look for businesses by theme, select **Describe the companies I want**. See [company lookup and discovery](DISCOVERY.md). Both input forms and follow-ups always use the configured live provider and can incur charges. If setup is incomplete, follow the message in **New research**, update your local configuration, restart the server and refresh. Choose **Research fundamentals only** for a company that reports in euros or pounds.

## Reading a company report

| View | What to check |
| --- | --- |
| Overview | Select a revenue, net income, free cash flow or operating margin card for annual values. Switch between bars and lines, change the visible years and select a legend item to hide or restore a series. Check profit margins, cash flow and the balance sheet alongside sales. |
| Financials | Select a metric above the chart to compare fiscal years. The table shows money in USD millions, share counts in millions, and ratios as percentages. |
| Valuation | Compare illustrative per-share scenarios and inspect how growth and discount rates affect the result. Read the assumptions and missing inputs before interpreting the values. |
| Analyst notes | Read the team’s conclusions, opposing case and outstanding questions. Select **Ask the team** to start a linked follow-up. The earlier version stays available. |
| Evidence library | Inspect facts, filing dates, quoted passages and original snapshots. Use a citation to verify the context of a claim. |
| Team activity | Review the research sequence, agent reports, supporting evidence and unresolved questions. |

A dash means a value is unavailable. The dashboard shows year-over-year changes when both annual values are present and the dates are 330–380 days apart. Monetary growth uses a positive prior-year base. Margin changes use percentage points, so a change from 20% to 23% is +3 pp. The cash flow breakdown requires aligned figures and nonnegative components. See [Methodology](METHODOLOGY.md) for the calculations and limits.

## US dollars and exchange rates

USD reports need no conversion. For EUR or GBP reports the dashboard shows a dated [ECB reference rate](https://www.ecb.europa.eu/stats/policy_and_exchange_rates/euro_reference_exchange_rates/html/index.en.html) in the header. The ECB publishes rates per euro. To obtain USD per GBP the application divides USD per euro by GBP per euro from the same observation date.

The first dollar view saves the latest available rate on or before the report’s UTC creation date, up to seven calendar days earlier. The same rate applies to every fiscal period, monetary fact, and per-share scenario in that report. This keeps operating trends comparable at a constant exchange rate. Historical dollar figures can differ from conversions made at each fiscal year’s exchange rate. A new report can use a different rate.

The dashboard also translates amounts explicitly marked in the reporting currency in analyst summaries. Unmarked numbers, percentages, share counts, user questions, source passages and original filings retain their original meaning and wording. The stored analysis uses the issuer’s reporting currency. A USD display alone does not enable comparisons between a USD market quote and foreign-currency filings.

The local data directory stores the rate and report selections in `ecb-usd-rates.json` and `ecb-gbp-usd-rates.json`. The server can read a saved [ECB 90-day XML feed](https://www.ecb.europa.eu/stats/eurofxref/eurofxref-hist-90d.xml) named `ecb-eurofxref-90d.xml` there. It requests public ECB data on a cache miss without sending company details, questions or API keys. If no suitable rate is available, check connectivity and reload the report.

## Investigating a specific gap

Under **Analyst notes**, choose **Research this question** to open a follow-up with the issue and the lead’s acceptance criteria filled in. Edit the text if needed. Select **Investigate question** to run a new linked report. A click on the first button alone uses no model calls.

**Evidence library → Sources by research round** shows the company questions, which items were located in filings, the public queries used and what each returned. See [How the researcher follows up](RESEARCH.md) for the limits and interpretation.

## Downloads

**Export** offers a Markdown memo, report JSON and an annual CSV when financial history is available. The dashboard exports use the same dollar conversion as the charts. CSV values are full dollar amounts, individual shares and decimal ratios. Converted CSVs include the exchange rate and date. Original evidence remains available in its published form. See the [API reference](API.md) for access to both currency views.
