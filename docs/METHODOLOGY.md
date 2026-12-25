# Financial methodology and decision interpretation

## Financial history

The analysis uses annual US GAAP facts in the issuer's reporting currency. The [dashboard](DASHBOARD.md) converts the financial history, monetary facts, free cash flow, and per-share scenarios to USD at one dated ECB rate. The financial table displays USD millions and shares in millions. Markdown history uses whole units. The app rejects mixed currencies and blocks USD quote comparisons for EUR and GBP reports. Use research-only mode for those companies. Source dates, tags, accessions and periods are available in JSON and the evidence library.

| Derived metric | Formula | Conditions |
| --- | --- | --- |
| Operating margin | Operating income / revenue | Same annual start/end; positive revenue |
| Net margin | Net income / revenue | Same annual start/end; positive revenue |
| Cash conversion | Operating cash flow / net income | Same annual start/end; positive net income |
| Free cash flow | Operating cash flow − capital spending | Same annual start and end, nonnegative spending |

A ratio denominator of zero or a missing fact produces no metric. It does not produce zero. Every derived metric includes a formula, version, annual end date, and input fact IDs. Cash conversion is displayed as a ratio/percentage and is not a cash yield.

The release does not automatically calculate ROIC, incremental ROIC, organic growth, normalized owner earnings, working-capital bridges, covenant headroom, or peer valuation. Those require additional normalization and explicit accounting choices; agents are instructed not to invent them.

## Illustrative valuation

The initial cash-flow proxy is:

```text
proxy = annual operating cash flow − annual capex − annual stock compensation
forecast[t] = proxy × (1 + growth)^t, for t = 1...5
terminal = forecast[5] × (1 + terminal_growth) / (discount − terminal_growth)
value_per_share = (sum(forecast[t] / (1 + discount)^t)
                   + terminal / (1 + discount)^5) / diluted_shares
```

This is an **illustrative equity cash-flow proxy**, not an enterprise DCF or completed estimate of owner earnings. Interest is assumed included in US-GAAP operating cash flow. No enterprise-to-equity bridge or additional net-debt subtraction is applied. Net borrowing is assumed zero, and required principal repayments are not modeled. Those assumptions can be inappropriate for a specific company.

Stock compensation is subtracted as an economic charge because operating cash flow adds it back, while annual weighted-average diluted shares are used as the share denominator. Current capitalization, future issuance, buybacks, and split-adjustment reconciliation are not modeled. Deducting stock compensation does not solve all dilution issues.

| Scenario | Five-year growth | Discount rate | Terminal growth |
| --- | ---: | ---: | ---: |
| Bear | 0% | 14% | 1% |
| Base | 5% | 12% | 2% |
| Bull | 10% | 10% | 3% |

Scenarios are fixed examples, not calibrated probabilities, forecasts, or analyst-approved assumptions. Sensitivity varies growth across 0/5/10% and discount across 10/12/14%, holding terminal growth at 2%.

`margin_of_safety = 1 − quote / scenario_value`; `price_upside = scenario_value / quote − 1`. These are price comparisons to an illustrative scenario, not expected investment returns. Valuation requires positive proxy/shares, nonnegative capex/stock compensation, aligned annual periods, and all required inputs. Missing stock compensation is not assumed zero. Unsupported sectors have valuation disabled.

## Research-only mode

Description-based discovery and the optional known-ticker research-only flow use `price=null` and an empty quote date. Illustrative scenario values may still be calculated; margin of safety and price upside are null. A neutral completed report has `decision=research_only`. A missing quote or illustrative valuation input alone does not block this mode, while critical business/financial evidence gaps still do. No price-based investment conclusion is made.

## Decision checks

The authoritative decision is `report.decision`, not a phrase in an agent summary.

1. Unsupported financial/real-estate sectors, absent text/history, no readable annual report of the selected type (10-K or 20-F), or annual figures older than 550 days produce `insufficient_evidence`.
2. A lead rejection can produce `reject` once those evidence/coverage checks pass.
3. Critical unanswered lead questions, unavailable valuation, explicit insufficient evidence, or unresolved lead gaps produce `insufficient_evidence`.
4. Remaining supported cases produce `watchlist`.
5. Candidate approval is disabled in this release, including when a model returns `candidate`.

The client receives this guarded decision and is instructed to preserve it. Its role cannot set a decision field. Citation checks verify that IDs exist; they cannot mechanically establish that a passage supports an interpretation. Human inspection remains necessary, especially for qualitative moat or management claims.

## Suitability and accuracy

Mandates guide research but do not implement suitability assessments, allocation, diversification, tax analysis, or position sizing. No trades are executed.

The offline tests establish software behavior on controlled cases. They do not establish investment performance or the accuracy of real-world model judgments. Historical return evaluation, carefully controlled for future-information leakage, and prospective paper portfolios remain future work. Multiple agents can repeat a shared model's mistakes; role separation must be evaluated empirically.


## Capital spending coverage

For each annual period the researcher prefers `PaymentsToAcquirePropertyPlantAndEquipment`. If absent, it can use `PaymentsToAcquireProductiveAssets`. The fallback can include intangible purchases. The app flags those periods and retains the original tag and accession. Using the broader outflow can reduce free cash flow and illustrative value relative to a PP&E-only definition. The two figures are never added together. See the combined purchases line in [NVIDIA’s FY2026 cash flow statement](https://www.sec.gov/Archives/edgar/data/1045810/000104581026000021/nvda-20260125.htm).
