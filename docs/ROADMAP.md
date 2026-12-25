# Scope and roadmap

## Implemented in 0.4.0

- Groq through ADK LiteLLM with strict JSON, native browser-search support, source preservation and explicit provider selection.

- Description-based discovery with grounded search, structured selection, SEC identity validation, bounded linked research, and no quote requirement.
- OpenRouter through ADK LiteLLM, strict JSON output, preserved web citations and per-invocation HTTP clients.
- Google ADK LlmAgent roles, native SequentialAgent reviews, model callbacks and state passing.
- Credential-free fictional demo through the same ADK execution path.
- One-company US SEC research with bounded filing coverage and normalized annual facts.
- Reproducible margin/cash-flow metrics, illustrative equity cash-flow scenarios and sensitivities.
- Lead-to-researcher follow-up rounds, critical-question stopping, opposing case and abstention.
- Local browser dashboard, CLI, asynchronous web jobs, public activity trail and report exports.
- Linked client follow-up reports, preserved parents, evidence IDs and original-source snapshots.
- Local configuration, request/token/time limits, tests, and per-agent documentation.

## Next: trustworthy company-specific underwriting

Add manually validated real-company extraction cases; working-capital reconciliation; capital allocation and proxy extraction; current diluted capitalization and corporate actions; normalized owner earnings; ROIC/incremental ROIC; debt maturity/covenant modeling; company-specific valuation assumptions; reverse DCF; and sector-appropriate peer comparisons. Candidate approval should remain disabled until these components are validated.

## Then: discovery and coverage

Add a versioned, point-in-time universe, inexpensive quantitative screens across multiple discovery lanes, batch research prioritization, and liquidity filters. Current description-based discovery produces a bounded search-driven shortlist, followed by individual company research; it does not screen all listed companies.

Broaden primary-source coverage to competitors, investor relations, and licensed transcripts/market data. Add dedicated banks, insurers, REITs, and other specialist templates. Preserve coverage and publication-time provenance across every connector.

## Then: monitoring and evaluation

Add filing/event triggers, explicit thesis conditions, targeted recomputation, review scheduling, and alert routing. Build controlled historical evaluation and prospective paper portfolios. No automated monitoring or paper-portfolio simulator is currently implemented.

## Before multi-user deployment

Replace the local single-worker queue with durable claims and retries; add authentication, authorization, tenant isolation, encrypted backups/retention, secret management, audit controls, cancellation/resume, provider cost accounting, and operational monitoring. Evaluate relevant product and jurisdiction requirements before offering personalized investment services.

The first release is a foundation for research quality, not a completed autonomous investment firm. The original [architecture proposal](../ARCHITECTURE.md) remains the long-term design reference.
