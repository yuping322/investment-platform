# Repository Guidance

## Scope

This repository owns investment objectives, evidence assessments, account boundaries, business lifecycle policy, and portfolio-level coordination documents.

It also owns the strategy implementations themselves, each as an independent, deliberately simple project under `strategies/`.

## Boundaries

- Strategy directories must not import each other. Duplicate code across strategies instead of extracting a shared layer; note the source file when copying.
- Do not add cross-strategy base classes, plugin systems, signal DSLs, unified config frameworks, or registries.
- Each strategy keeps its own positions, cash, fills, and NAV records. Never merge ledgers across strategies.
- Extraction into `quant-core` requires two strategies already running with independent implementations of the same calculation.
- Candidate objectives must not be described as production-ready without evidence that satisfies the documented admission gates.
- Preserve point-in-time, cost, capacity, and execution assumptions in every objective assessment.
- Follow the six explicit conventions in `docs/architecture/repo-conventions.md`; leave every other choice to local judgement.
- Do not add credentials, market data, generated runs, caches, or broker statements.
