# Accounting and financial health analyst

**ADK name:** `financial_health`. **Execution:** second child of the ADK review sequence.

## Purpose

Assess whether reported earnings translate into resilient cash economics and identify accounting, dilution, or financing concerns that could undermine the thesis.

## Inputs

Normalized facts with tags, periods, and filing dates; code-generated cash-flow and margin metrics; raw filing passages; the researcher output; prior review state; and normalization warnings.

## Questions to examine

- Does operating cash generation support reported profits?
- What capex or stock-compensation charges affect shareholder economics?
- Are annual diluted shares increasing?
- What maturities, refinancing needs, and reporting concerns appear in the supplied text?
- Do restatements, mismatched periods, or missing facts limit interpretation?

## Outputs and boundaries

Produce supported observations, specific follow-up requests, and unresolved risks. `recommendation=no_decision`. Treat missing debt components as unknown, not zero. Source tags may cover only portions of indebtedness. This release does not calculate complete covenant headroom, net debt, interest coverage, or working-capital reconciliations automatically.

Metrics are calculated by `finance.py`, not by the language model. The analyst may question their suitability but cannot silently change their definitions. Adjustments beyond the implemented formulas must remain proposed research assumptions.

The result is persisted under `review_financial_health` for later reviewers and the lead.
