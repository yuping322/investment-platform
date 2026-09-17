"""review: read-only. Never calls strategy code or refetches data.

Reads only already-published manifests (docs §9.1 "review 的只读输入边界";
§13 "复评只读已发布账本、DailyPnL 和审计产物"). The single-run summary
(`trade_date`/`status`/`strategy_local_status`/`daily_pnl`) describes the
one run named by `--run-id`; the boards are built from *every* published
COMPLETE run under `runs_root`, because Sharpe/drawdown/etc. are inherently
cross-run -- a single day's manifest has no evidence to compute them from.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from ..admission.period_spec import PeriodSpecError, load_period_spec
from ..artifacts.run_store import load_manifest
from ..review import load_daily_ledger, period_board, single_strategy_board, yearly_board


class RunNotFoundError(ValueError):
    pass


@dataclass(frozen=True)
class ReviewSummary:
    run_id: str
    trade_date: str
    status: str
    strategy_local_status: dict
    daily_pnl: dict
    single_strategy_board: list[dict]
    period_board: list[dict]
    yearly_board: list[dict]


def run(
    *, project_root: Path, runs_root: str, run_id: str, period_spec_name: str = "fixture_periods",
) -> ReviewSummary:
    run_dir = project_root / runs_root / run_id
    if not run_dir.exists():
        raise RunNotFoundError(f"no published run at {run_dir}")
    manifest = load_manifest(run_dir)

    ledger = load_daily_ledger(project_root, runs_root)
    single_rows: list[dict] = []
    yearly_rows: list[dict] = []
    period_rows: list[dict] = []
    if not ledger.empty:
        single_rows = single_strategy_board(ledger).to_dict("records")
        yearly_rows = yearly_board(ledger).to_dict("records")
        try:
            period_spec = load_period_spec(period_spec_name)
        except PeriodSpecError:
            # A review request must still succeed without a configured
            # period_spec -- the period board is simply empty, not an
            # error, since the single-run summary and the other two
            # boards do not depend on it.
            pass
        else:
            period_rows = period_board(ledger, period_spec).to_dict("records")

    return ReviewSummary(
        run_id=manifest["run_id"],
        trade_date=manifest["trade_date"],
        status=manifest["status"],
        strategy_local_status=manifest.get("strategy_local_status", {}),
        daily_pnl=manifest.get("daily_pnl", {}),
        single_strategy_board=single_rows,
        period_board=period_rows,
        yearly_board=yearly_rows,
    )
