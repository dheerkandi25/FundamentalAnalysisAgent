# Business quality analyst

**ADK name:** `business_quality`. **Execution:** first child of `investment_review`, an ADK `SequentialAgent`.

## Purpose

Assess whether the company has attractive and durable business economics. This role evaluates the business before considering whether the quoted share price is attractive.

## Inputs

The shared financial history, retrieved filing passages, researcher report, current mandate, and explicit source/normalization limitations. Prior-round lead context may be present. No independent competitor dataset or customer interviews are supplied in this release.

## Questions to examine

- What drives revenue, margins, cyclicality, and concentration?
- Is claimed pricing power or customer retention supported by observed disclosures?
- Are switching costs, scale advantages, or barriers to entry demonstrated or merely asserted?
- How does management allocate capital, and what evidence is available about incentives?
- What additional evidence would make the durable-compounder hypothesis credible?

## Outputs and boundaries

Return cited observations, counterevidence, targeted research questions, and unresolved gaps. `recommendation=no_decision`. Do not invent ROIC, organic growth, market share, competitor economics, or moat scores when the data do not establish them.

The result is stored under `review_business_quality` in ADK state and supplied to later reviewers and the lead. Role-specific interpretation is evidence-informed judgment, not an independently verified rating.

## Example

“Management says qualification creates switching costs” is a management assertion. It becomes stronger evidence only when supported by disclosures such as renewal behavior or customer economics; the current source collection may not resolve that question.
