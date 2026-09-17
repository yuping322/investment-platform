"""Cross-run ledger, position carry-forward, and review boards -- built
directly on `artifacts.run_store.publish` so each scenario controls its
own manifest content precisely, rather than depending on the fixture
strategy's actual signal (see test_vertical_chain.py for the full,
strategy-driven end-to-end version of the same wiring).
"""

from __future__ import annotations

from pathlib import Path

import pytest

from {{core_package}}.accounting import AmbiguousPriorPositionError, load_prior_position
from {{core_package}}.artifacts import canonical_json
from {{core_package}}.artifacts.run_store import publish
from {{core_package}}.review import load_daily_ledger, single_strategy_board
from {{core_package}}.review.ledger import LedgerConflictError

RUNS_ROOT = "var/runs"


def _publish_run(
    tmp_path: Path, *, run_id: str, trade_date: str, strategy_id: str = "fixture_momentum",
    strategy_version: str = "v1", status: str = "COMPLETE", ready: bool = True,
    target_weights: dict[str, float] | None = None, net_return: float = 0.001,
) -> None:
    key = f"{strategy_id}@{strategy_version}"
    manifest = {
        "run_id": run_id,
        "trade_date": trade_date,
        "status": status,
        "strategy_local_status": {key: "READY" if ready else "FAILED"},
        "daily_pnl": {key: {
            "trade_date": trade_date, "net_return": net_return, "market_return": net_return,
            "turnover": 0.0, "cost": 0.0,
        }} if ready else {},
        "target_weights": {key: target_weights or {}} if ready else {},
    }
    publish(
        project_root=tmp_path, runs_root=RUNS_ROOT, run_id=run_id,
        files={"manifest.json": canonical_json(manifest)},
        idempotency_payload={"run_id": run_id},
    )


def test_load_prior_position_is_empty_on_the_first_day(tmp_path: Path) -> None:
    weights = load_prior_position(
        tmp_path, RUNS_ROOT, strategy_id="fixture_momentum", strategy_version="v1",
        before_trade_date="2026-01-02",
    )
    assert weights == {}


def test_load_prior_position_returns_the_most_recent_prior_complete_run(tmp_path: Path) -> None:
    _publish_run(tmp_path, run_id="r1", trade_date="2026-01-02", target_weights={"FXA": 0.5})
    _publish_run(tmp_path, run_id="r2", trade_date="2026-01-05", target_weights={"FXA": 0.3, "FXB": 0.2})

    weights = load_prior_position(
        tmp_path, RUNS_ROOT, strategy_id="fixture_momentum", strategy_version="v1",
        before_trade_date="2026-01-06",
    )
    assert weights == {"FXA": 0.3, "FXB": 0.2}


def test_load_prior_position_skips_a_non_ready_run(tmp_path: Path) -> None:
    _publish_run(tmp_path, run_id="r1", trade_date="2026-01-02", target_weights={"FXA": 0.5})
    _publish_run(tmp_path, run_id="r2", trade_date="2026-01-05", ready=False)

    weights = load_prior_position(
        tmp_path, RUNS_ROOT, strategy_id="fixture_momentum", strategy_version="v1",
        before_trade_date="2026-01-06",
    )
    assert weights == {"FXA": 0.5}  # falls back to the last run that was actually READY


def test_load_prior_position_skips_a_skipped_or_blocked_run(tmp_path: Path) -> None:
    _publish_run(tmp_path, run_id="r1", trade_date="2026-01-02", target_weights={"FXA": 0.5})
    _publish_run(tmp_path, run_id="r2", trade_date="2026-01-05", status="SKIPPED")

    weights = load_prior_position(
        tmp_path, RUNS_ROOT, strategy_id="fixture_momentum", strategy_version="v1",
        before_trade_date="2026-01-06",
    )
    assert weights == {"FXA": 0.5}


def test_two_complete_runs_on_the_same_prior_date_with_different_weights_is_ambiguous(
    tmp_path: Path,
) -> None:
    _publish_run(tmp_path, run_id="a", trade_date="2026-01-05", target_weights={"FXA": 0.5})
    _publish_run(tmp_path, run_id="b", trade_date="2026-01-05", target_weights={"FXA": 0.9})

    with pytest.raises(AmbiguousPriorPositionError):
        load_prior_position(
            tmp_path, RUNS_ROOT, strategy_id="fixture_momentum", strategy_version="v1",
            before_trade_date="2026-01-06",
        )


def test_load_daily_ledger_builds_one_row_per_strategy_per_date(tmp_path: Path) -> None:
    _publish_run(tmp_path, run_id="r1", trade_date="2026-01-02", net_return=0.01)
    _publish_run(tmp_path, run_id="r2", trade_date="2026-01-05", net_return=-0.02)

    ledger = load_daily_ledger(tmp_path, RUNS_ROOT)
    assert len(ledger) == 2
    assert set(ledger["trade_date"]) == {"2026-01-02", "2026-01-05"}


def test_load_daily_ledger_excludes_non_ready_strategies(tmp_path: Path) -> None:
    _publish_run(tmp_path, run_id="r1", trade_date="2026-01-02", ready=False)
    ledger = load_daily_ledger(tmp_path, RUNS_ROOT)
    assert ledger.empty


def test_load_daily_ledger_raises_on_conflicting_net_return_for_the_same_day(tmp_path: Path) -> None:
    _publish_run(tmp_path, run_id="a", trade_date="2026-01-02", net_return=0.01)
    _publish_run(tmp_path, run_id="b", trade_date="2026-01-02", net_return=0.02)

    with pytest.raises(LedgerConflictError):
        load_daily_ledger(tmp_path, RUNS_ROOT)


def test_single_strategy_board_reports_insufficient_sample_below_the_floor(tmp_path: Path) -> None:
    _publish_run(tmp_path, run_id="r1", trade_date="2026-01-02")
    ledger = load_daily_ledger(tmp_path, RUNS_ROOT)
    board = single_strategy_board(ledger)
    assert len(board) == 1
    assert board.iloc[0]["evidence_status"] == "insufficient_sample"
    assert board.iloc[0]["sharpe"] is None
