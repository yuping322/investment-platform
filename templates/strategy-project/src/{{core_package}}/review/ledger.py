"""Read-only cross-run daily ledger.

`review` never recomputes a signal, never calls strategy code, and never
refetches data (docs strategy-admission-framework.md §13: "复评只读已发布
账本...不回调策略代码重算结论，不重新抓数据"). This module's only input is
the `daily_pnl` block every published, COMPLETE `daily`/`paper` run already
wrote to its own `manifest.json` -- it reconciles those already-computed
per-run numbers into one long time series that `review/boards.py` can
evaluate Sharpe/drawdown/etc. over. It computes nothing about a strategy
that the run which produced the number didn't already compute.
"""

from __future__ import annotations

import pandas as pd

from ..artifacts import RunStatus
from ..artifacts.run_store import iter_published_runs, load_manifest

LEDGER_COLUMNS = (
    "strategy_id", "strategy_version", "trade_date", "net_return",
    "market_return", "turnover", "cost", "source_run_id",
)


class LedgerConflictError(ValueError):
    """Two published runs disagree about the same (strategy, trade_date)
    row. Silently keeping one (e.g. "last write wins") would hide a
    re-run under a different run_id that produced a different number for
    a day already on record -- surface it instead of hiding it.
    """


def load_daily_ledger(
    project_root, runs_root: str, *, strategy_id: str | None = None,
) -> pd.DataFrame:
    """Build the long daily-return ledger from every published COMPLETE run.

    One row per (strategy_id, strategy_version, trade_date). A strategy
    that was not `READY` in a given run contributes no row for that date
    from that run (its `daily_pnl` entry, if any, describes a run that
    itself records the strategy as failed -- not usable evidence).
    """
    rows: dict[tuple[str, str, str], dict] = {}
    for run_dir in iter_published_runs(project_root, runs_root):
        manifest = load_manifest(run_dir)
        if manifest.get("status") != RunStatus.COMPLETE.value:
            continue
        trade_date = manifest.get("trade_date")
        source_run_id = str(manifest.get("run_id", run_dir.name))
        daily_pnl = manifest.get("daily_pnl") or {}
        strategy_local_status = manifest.get("strategy_local_status") or {}
        for key, pnl in daily_pnl.items():
            if strategy_local_status.get(key) != "READY":
                continue
            sid, _, version = key.partition("@")
            if strategy_id is not None and sid != strategy_id:
                continue
            row = {
                "strategy_id": sid,
                "strategy_version": version,
                "trade_date": trade_date,
                "net_return": float(pnl.get("net_return", 0.0)),
                "market_return": float(pnl.get("market_return", 0.0)),
                "turnover": float(pnl.get("turnover", 0.0)),
                "cost": float(pnl.get("cost", 0.0)),
                "source_run_id": source_run_id,
            }
            row_key = (sid, version, trade_date)
            existing = rows.get(row_key)
            if existing is not None and existing["net_return"] != row["net_return"]:
                raise LedgerConflictError(
                    f"{sid}@{version} on {trade_date}: run {existing['source_run_id']} "
                    f"recorded net_return={existing['net_return']}, run {source_run_id} "
                    f"recorded {row['net_return']}"
                )
            rows[row_key] = row
    if not rows:
        return pd.DataFrame(columns=LEDGER_COLUMNS)
    frame = pd.DataFrame(list(rows.values()), columns=LEDGER_COLUMNS)
    return frame.sort_values(["strategy_id", "strategy_version", "trade_date"]).reset_index(drop=True)


__all__ = ["LEDGER_COLUMNS", "LedgerConflictError", "load_daily_ledger"]
