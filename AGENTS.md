# Repository Guidance

## Scope

This repository owns investment objectives, evidence assessments, account boundaries, business lifecycle policy, and portfolio-level coordination documents.

It does not own reusable quantitative mechanisms or the runtime implementation of individual strategies.

## Boundaries

- Each business repository is end to end: its own data ingestion, PIT storage, signals, targets, orders, fills, ledger, attribution, reporting, and scheduling. Business repositories never import each other or this repository.
- Deterministic computations (indicators, return and performance statistics, factor evaluation, cross-sectional operators, covariance, portfolio weights) may move into `quant-core` without waiting for a second consumer, provided they have an independent expected result and differential tests.
- Semantics-determined computations (ledger conventions, Order/Fill meaning, tradability criteria, cost conventions, PIT field semantics) belong in `quant-core` only after at least two real consumers exist.
- When the tier is unclear, keep the capability in the business repository.
- Strategy signals, target construction, execution policy, account ledger, and daily operations belong in the corresponding independent business repository.
- Candidate objectives must not be described as production-ready without evidence that satisfies the documented admission gates.
- Preserve point-in-time, cost, capacity, and execution assumptions in every objective assessment.
- Follow the six explicit conventions in `docs/architecture/repo-conventions.md`; leave every other choice to local judgement.
- Keep this repository light. `templates/` is the only runnable code here: a skeleton to be copied, never imported as a dependency, never synced back. Prefer removing a document over adding one that does not change a specific decision.
- Never turn the skeleton into an importable package, and never point it at a real data source; it uses deterministic synthetic data so it always runs in CI.
- Do not add credentials, market data, generated runs, caches, or broker statements.
