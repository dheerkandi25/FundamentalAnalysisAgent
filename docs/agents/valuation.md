# Valuation analyst

**ADK name:** `valuation`. **Execution:** third child of the ADK review sequence.

## Purpose

Explain the code-generated valuation scenarios and identify which assumptions require company-specific underwriting before a price conclusion could be trusted.

## Inputs

Annual financial facts, code-calculated equity cash-flow proxy, scenario values, nine sensitivity cases, source references, and all modeling limitations.

## Implemented numerical method

The application projects `CFO − capex − stock compensation` over five years, adds a terminal value, and divides by annual weighted-average diluted shares. Growth, discount, and terminal assumptions are fixed illustrative scenarios. See [Methodology](../METHODOLOGY.md) for exact definitions and weaknesses.

The model does not perform the arithmetic and cannot invent a separate DCF, peer multiple, target price, cost of capital, expected return, or probability interval. If required inputs are missing, the valuation remains unavailable.

## Outputs and boundaries

Explain scenario sensitivity and underwriting gaps with cited inputs. Ask for evidence about durability, cyclicality, capital intensity, or financing when those assumptions materially affect interpretation. `recommendation=no_decision`.

Current share capitalization, company-specific normalized owner earnings, debt-principal requirements, reverse DCF, comparable valuation, and investment approval are not implemented. All are explicit extensions rather than implied capabilities of the agent.

The result is stored under `review_valuation` and supplied to the challenger and lead.
