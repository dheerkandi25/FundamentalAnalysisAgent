# Discovery selector agent

**ADK name:** `discovery_selector`. **Output schema:** `DiscoverySelection` in `agents/contracts.py`.

This role translates a description into up to eight research criteria and selects a bounded shortlist from supplied grounded evidence. It cannot add companies from model memory or recommend investments. An empty shortlist is valid.

Each candidate has `ticker`, `company`, `reason`, `evidence_ids`, and `unverified_criteria`. The top-level output has `summary`, `criteria`, `candidates`, and `limitations`.

Application code checks SEC identity, citation existence, and issuer mention, removes duplicate issuers, and caps company count. An unknown ticker must be an empty string; the application can resolve an unambiguous exact legal name using SEC directory entries and cited official filing CIKs, without model-memory ticker guesses. A verified identity is distinct from verified fit. Accepted companies enter the fundamental team with the original description as their mandate and a request to identify verified matches, mismatches, and unknowns.

When a live request identifies one company directly, the application builds a single candidate from the SEC directory and skips the selector model. The directory entry supports only the company's identity. The same fundamental team still examines its filings.

Each child is a research-only report without a quote. See [Discovery](../DISCOVERY.md).
