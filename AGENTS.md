# Repository Guidance

## Scope

This repository owns investment objectives, evidence assessments, account boundaries, business lifecycle policy, and portfolio-level coordination documents.

It does not own reusable quantitative mechanisms or the runtime implementation of individual strategies.

## Boundaries

- Reusable stateless mechanisms belong in `quant-core` only after at least two real consumers exist.
- Strategy signals, target construction, execution policy, account ledger, and daily operations belong in the corresponding independent business repository.
- Candidate objectives must not be described as production-ready without evidence that satisfies the documented admission gates.
- Preserve point-in-time, cost, capacity, and execution assumptions in every objective assessment.
- Do not add credentials, market data, generated runs, caches, or broker statements.
