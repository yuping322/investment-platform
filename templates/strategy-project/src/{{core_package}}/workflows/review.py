"""review: read-only. Never calls strategy code or refetches data.

Reads only already-published manifest.json (docs §9.1 "review 的只读输入
边界"; §11 "review 只能读取已发布账本和 DailyPnL 和审计产物").
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from ..artifacts.run_store import load_manifest


class RunNotFoundError(ValueError):
    pass


@dataclass(frozen=True)
class ReviewSummary:
    run_id: str
    trade_date: str
    status: str
    strategy_local_status: dict
    daily_pnl: dict


def run(*, project_root: Path, runs_root: str, run_id: str) -> ReviewSummary:
    run_dir = project_root / runs_root / run_id
    if not run_dir.exists():
        raise RunNotFoundError(f"no published run at {run_dir}")
    manifest = load_manifest(run_dir)
    return ReviewSummary(
        run_id=manifest["run_id"],
        trade_date=manifest["trade_date"],
        status=manifest["status"],
        strategy_local_status=manifest.get("strategy_local_status", {}),
        daily_pnl=manifest.get("daily_pnl", {}),
    )
