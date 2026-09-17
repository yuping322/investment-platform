"""Evidence-status vocabulary shared by every review board.

docs strategy-admission-framework.md §5, review-board-contract.md: six
values, not a boolean. "the board is absent" and "the board exists but the
sample is too small" are different failures with different remedies (wait
for more data vs. go publish a run), and a judge that cannot tell them
apart ends up treating every gap identically, minus one -- exactly the
`evidence_status` gap this template's ESA/SAA predecessors independently
ran into and converged on the same six-value fix for.
"""

from __future__ import annotations

from typing import Iterable, Literal

EvidenceStatus = Literal[
    "ok", "not_applicable", "data_missing", "insufficient_sample", "blocked", "proxy"
]

EVIDENCE_STATUSES: frozenset[str] = frozenset(
    {"ok", "not_applicable", "data_missing", "insufficient_sample", "blocked", "proxy"}
)

# Worst-first: the earlier a status appears, the more it should dominate
# when several statuses are aggregated into the one that gates a decision.
# `not_applicable` ranks ahead of `ok` deliberately -- it means a check was
# explicitly skipped for a stated reason, which is more informative than a
# check that actually ran and passed, even though neither blocks a
# decision on its own.
_SEVERITY_ORDER: tuple[EvidenceStatus, ...] = (
    "blocked", "data_missing", "insufficient_sample", "proxy", "not_applicable", "ok",
)


def board_status(n_observations: int, *, minimum: int, blocked: bool = False) -> EvidenceStatus:
    """The one function every board's `evidence_status` column should route
    through, so "how many observations is enough" is decided once per
    board rather than re-decided ad hoc in every column.
    """
    if blocked:
        return "blocked"
    if n_observations <= 0:
        return "data_missing"
    if n_observations < minimum:
        return "insufficient_sample"
    return "ok"


def worst_status(statuses: Iterable[str]) -> EvidenceStatus:
    """Aggregate several `evidence_status` values into the single one that
    should gate a decision. An empty input is `data_missing` -- "nothing
    to aggregate" is itself a missing-evidence condition, not a pass.
    """
    present = set(statuses)
    for candidate in _SEVERITY_ORDER:
        if candidate in present:
            return candidate
    return "data_missing"


__all__ = ["EVIDENCE_STATUSES", "EvidenceStatus", "board_status", "worst_status"]
