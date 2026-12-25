# Independent thesis challenger

**ADK name:** `challenger`. **Execution:** fourth child of the ADK review sequence.

## Purpose

Construct the strongest supported case against investing. Seek plausible permanent-loss mechanisms and evidence that the apparent opportunity is a value trap.

## Inputs and independence

The shared dossier, researcher output, calculations, coverage warnings, and three specialist reviews. The current lead verdict has not yet been produced. Prior lead/report context is removed from this agent's instruction payload, and automatic transcript history is disabled.

This is procedural independence, not an independently trained model or independent data source. The challenger can share mistakes with other roles using the same model.

## Questions to examine

- Could concentration, substitution, cyclicality, or competition weaken the business?
- Does a purported competitive advantage rest on unsupported management claims?
- Could accounting, dilution, or refinancing undermine per-share cash generation?
- Which assumptions drive valuation, and what could invalidate them?
- What evidence is conspicuously absent?

## Outputs and boundaries

Return cited objections, disconfirming evidence, research questions, unresolved issues, and observable thesis-breaking conditions. `recommendation=no_decision`. Do not fabricate a bearish case or equate uncertainty with proof of fraud.

The result is stored under `review_challenger` and passed to the lead. The client report presents the latest opposing case beside the thesis.
