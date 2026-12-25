# Client representative agent

**ADK name:** `client`. **Execution:** after the research loop and application decision checks.

## Purpose

Explain the findings in plain language while preserving the source evidence, opposing case, assumptions, missing information, and actual decision. This is the single presentation point between the research team and investor.

## Inputs

The guarded `authoritative_decision`, researcher findings, lead report, challenger context, investor question and mandate, source evidence, calculations, and coverage limitations.

## Outputs and boundaries

Return a client-facing summary and supported claims. `recommendation=no_decision`; the client cannot upgrade the lead/application decision, create new valuation assumptions, approve trades, or size positions. The dashboard's structured figures come from calculation results rather than the presentation text.

The agent is instructed to create no new research requests during this final presentation step. When the investor submits another question in the UI or CLI, application code creates a new linked research report. That question passes through researcher, specialists, challenger, and lead before the client presents the revision.

## Follow-up behavior

A follow-up preserves the ticker, mode, prior report, quote, web research preference and mandate by default. The HTTP API or CLI may explicitly replace price/date; the API may also replace the mandate. A new run ID and incremented version preserve the earlier result. Live follow-ups fetch current sources, so they are not controlled historical replays.

The browser lets users inspect financial history, valuation assumptions, passage citations, original-source snapshots, agent outputs, and exports. Client narratives are not a substitute for those underlying records.
