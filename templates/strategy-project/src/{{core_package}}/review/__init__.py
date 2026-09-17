"""Read-only review: cross-run ledger + performance boards.

docs strategy-admission-framework.md §13: review only reads already-
published run manifests; it never calls strategy code, never re-touches
price data, and never recomputes a fill or a signal (enforced statically
by tests/architecture/test_layering.py -- this package must not import
`discovery` or any `{{extension_package}}.strategies` module).
"""

from __future__ import annotations

from .boards import (
    METRICS_VERSION,
    MINIMUM_OBSERVATIONS,
    PERIODS_PER_YEAR,
    label_period,
    performance_summary,
    period_board,
    single_strategy_board,
    yearly_board,
)
from .ledger import LEDGER_COLUMNS, LedgerConflictError, load_daily_ledger
from .status import EVIDENCE_STATUSES, EvidenceStatus, board_status, worst_status

__all__ = [
    "EVIDENCE_STATUSES",
    "EvidenceStatus",
    "LEDGER_COLUMNS",
    "LedgerConflictError",
    "METRICS_VERSION",
    "MINIMUM_OBSERVATIONS",
    "PERIODS_PER_YEAR",
    "board_status",
    "label_period",
    "load_daily_ledger",
    "performance_summary",
    "period_board",
    "single_strategy_board",
    "worst_status",
    "yearly_board",
]
