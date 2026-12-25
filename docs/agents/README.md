# Agent directory

Every reasoning role is instantiated as a Google ADK `LlmAgent` by `src/investment_firm/agents/runtime.py`. Prompts live in `agents/roles.py` under `PROMPT_VERSION`. Pydantic output models live in `agents/contracts.py`.

| Agent | Identifier | Guide |
| --- | --- | --- |
| Discovery search | `discovery_search` | [Discovery search](discovery-search.md) |
| Discovery selector | `discovery_selector` | [Discovery selector](discovery-selector.md) |
| Researcher | `researcher` | [Researcher](researcher.md) |
| Business quality | `business_quality` | [Business quality](business-quality.md) |
| Accounting and financial health | `financial_health` | [Financial health](financial-health.md) |
| Valuation | `valuation` | [Valuation](valuation.md) |
| Independent challenger | `challenger` | [Challenger](challenger.md) |
| Lead / Identifier | `lead_analyst` | [Lead analyst](lead-analyst.md) |
| Client representative | `client` | [Client agent](client.md) |

Discovery search returns narrative/grounding metadata, and discovery selector uses `DiscoverySelection`. The following shared contract applies to the seven fundamental analysis roles. See [Discovery](../DISCOVERY.md).

## Shared output contract

```json
{
  "summary": "A concise account of supported findings and limitations.",
  "claims": [{"text": "A supported statement.", "evidence_ids": ["KNOWN_EVIDENCE_ID"]}],
  "questions": [{
    "question": "What specific evidence is missing?",
    "reason": "How could this change the decision?",
    "priority": "critical",
    "acceptance_criteria": "What observation would answer it, or establish unavailability?"
  }],
  "unresolved": ["A gap that could not be resolved from supplied sources."],
  "recommendation": "no_decision",
  "thesis_breakers": ["An observable condition that would invalidate the thesis."]
}
```

All fields are required. Lists have at most six entries at the model schema level, except evidence IDs within a claim (up to thirty). Priority is `critical` or `useful`. Only the lead may use a recommendation other than `no_decision`: every other role's generated schema permits only that single value. Runtime checks remain in place. The application guards the lead decision before publication. Fundamental citation fields are constrained to the current evidence-ID enum in the model output schema; Groq uses reversible short aliases. Citation existence is checked again after ADK/Pydantic schema validation.

Persisted reports add `role`, `prompt_version`, and `model` metadata. Each role receives the shared financial/evidence snapshot, current mandate/question, round number, and coverage limitations. Automatic agent transfers and automatic transcript history are disabled; application code controls access and flow.

In demo mode, the same ADK agents execute against `OfflineLlm`, which returns deterministic fictional outputs. They exercise software paths rather than real model reasoning. Live mode supports ADK LiteLLM with Groq or OpenRouter; native Gemini is optional. The local workspace currently selects Groq. None of these agents executes trades or accesses brokerage credentials.
