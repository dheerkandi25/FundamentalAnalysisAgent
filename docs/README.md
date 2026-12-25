# Documentation map

This documentation describes version 0.4.0. [README](../README.md) is the runnable quickstart. [ARCHITECTURE](../ARCHITECTURE.md) is the broader product proposal; it includes capabilities that are not yet implemented.

Provider guides: [Groq](GROQ.md), [OpenRouter](OPENROUTER.md).

## If you want to use the application

1. Read [Setup](SETUP.md), your provider guide and [Discovery](DISCOVERY.md) before starting live research.
2. Explore the [company dashboard](DASHBOARD.md) and read [Methodology](METHODOLOGY.md) before interpreting any valuation or decision.
3. Use [API and CLI](API.md) for scripted access.
4. Consult [Operations](OPERATIONS.md) if a run fails or needs configuration changes.

## If you want to understand or change the agents

1. Read [Implementation](IMPLEMENTATION.md) and [How the researcher follows up](RESEARCH.md).
2. Open the [agent directory](agents/README.md) and each agent's individual document.
3. Read [Data](DATA.md) before adding metrics or sources.
4. Follow [Development](DEVELOPMENT.md) for tests and extension points.
5. Consult [Roadmap](ROADMAP.md) for the remaining product work.

## Vocabulary

- **Dossier:** normalized financial facts, retrieved document metadata, warnings, and source snapshot metadata.
- **Evidence ID:** stable identifier for a fact, derived metric, or retrieved passage.
- **Research round:** researcher review followed by three specialists, challenger, and lead.
- **Mandate:** the investor's stated goals and constraints; currently research context, not a suitability engine.
- **Watchlist:** a business worth further research; not a buy recommendation.
- **Incomplete:** a saved outcome with insufficient evidence or an exhausted budget.
- **Failed:** execution stopped because an input, provider, schema, or other runtime failure prevented completion.
