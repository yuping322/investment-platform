"""paper: run the exact same phase sequence as daily, for an explicit date.

`daily` and `paper` are not two forked pipelines (docs §11: "候选和正式策略
不能分裂为两套命令" applies by the same logic to scheduler vs. explicit
reruns) -- `paper` exists as a distinct CLI entry so an operator can
explicitly re-run or backfill one date without going through the scheduler
entry point, not because its mechanics differ.
"""

from __future__ import annotations

from pathlib import Path

from ..config import AppConfig
from . import daily


def build_plan(*, config: AppConfig, trade_date: str) -> dict:
    return daily.build_plan(config=config, trade_date=trade_date)


def run(*, project_root: Path, config: AppConfig, trade_date: str, run_id: str) -> daily.RunResult:
    return daily.run(project_root=project_root, config=config, trade_date=trade_date, run_id=run_id)
