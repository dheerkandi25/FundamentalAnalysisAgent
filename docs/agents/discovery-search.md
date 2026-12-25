# Discovery search agent

The `discovery_search` ADK agent uses Groq browser search, the OpenRouter web plugin or Gemini's `google_search`, depending on the provider. It returns a sourced narrative and provider grounding metadata.

In live mode, the application first checks for a single requested company in the SEC directory. Typing `ASML` skips both discovery model calls and opens the fundamental research report. A request like “Find companies like ASML” uses the search agent.

This role interprets an investor description and searches for US-listed operating companies with potentially relevant business activities. It prioritizes primary company/regulatory sources and identifies names, tickers, activities, and sourced reasons for consideration.

It cannot approve investments or declare financial criteria satisfied without evidence. Only source-linked narrative segments pass to selection. Missing grounding fails discovery rather than falling back to model memory. Quantitative claims remain subject to filing-based checks.

Search and structured selection are separate ADK invocations to avoid tool/schema incompatibilities. Model and web-search charges may apply. The actual description is supplied as the search user message. In demo mode, search is disabled and the offline model returns synthetic evidence for one fixed invented company.

The workflow also reuses this role for optional company web research on Groq and OpenRouter. In that mode the prompt requests evidence for a specific company and topic. The researcher receives only provider-supplied source content that passes the [web evidence checks](../DATA.md). Search prose cannot enter the company evidence collection.

See [Discovery](../DISCOVERY.md) for storage, source attribution, budgets, and the live quota limitation.
