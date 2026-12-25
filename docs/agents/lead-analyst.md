# Lead investment analyst / Identifier

**ADK name:** `lead_analyst`. **Execution:** final child of the ADK review sequence.

## Purpose

Combine specialist work and the opposing case, identify the questions that matter to the decision, and determine whether the company belongs on a research watchlist, should be rejected, or lacks sufficient evidence.

## Inputs

Original evidence and metrics, researcher report, specialist reviews, challenger report, mandate, prior-round assessment, round number, and whether the configured last round has been reached.

## Research loop

When a gap can change the decision, issue a question with a reason, critical/useful priority, and observable acceptance criteria. The application routes those questions to the researcher. On subsequent rounds, consider the new evidence and avoid repeating an answered question.

The controller stops on a rejection, no further questions, repeated questions, a maximum of three rounds, or an exhausted budget. Only lead questions are dispatched; this role must consolidate material specialist requests. Questions that cannot be answered from the source collection should be retained as unresolved rather than disguised as resolved.

## Outputs and decision authority

Return a supported synthesis, recommendation, remaining questions, unresolved evidence, and thesis breakers. The application applies deterministic checks after the agent returns. `report.decision` is authoritative; the raw recommendation is retained for audit.

This release does not permit `candidate` approval. It caps supported positive outcomes at `watchlist` because valuation and capitalization remain provisional. Critical open lead questions, invalid valuation inputs, stale annual data, unsupported sectors, or missing usable evidence result in insufficient evidence. See [Methodology](../METHODOLOGY.md).

## Discovery boundary

The Identifier evaluates one ticker per company report, including tickers supplied automatically by [description-based discovery](../DISCOVERY.md). Exhaustive quantitative market screening, rankings, and portfolio allocation remain future work. It can describe an overlooked-opportunity hypothesis but must distinguish that hypothesis from established evidence.
