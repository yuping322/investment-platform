"""End-to-end fixture chain: data-refresh -> daily -> review, with
idempotency and immutable-run guarantees actually exercised (docs §18.4).
"""

from __future__ import annotations

from pathlib import Path

import pytest

from {{core_package}}.artifacts import RunStatus
from {{core_package}}.artifacts.run_store import RunConflictError, publish
from {{core_package}}.config import resolve
from {{core_package}}.data.store import STAGING_DIR_NAME, AmbiguousReleaseError, find_release_for
from {{core_package}}.strategy_api import PROJECT_OUTPUT_MODEL
from {{core_package}}.workflows import daily as daily_workflow
from {{core_package}}.workflows import data_refresh as data_refresh_workflow
from {{core_package}}.workflows import review as review_workflow

TRADE_DATE = "2026-01-30"


def _resolve(tmp_path: Path):
    config, merged, sources = resolve(profile_id="default")
    return config


def test_data_refresh_publishes_a_release_findable_by_pit(tmp_path: Path) -> None:
    config = _resolve(tmp_path)
    result = data_refresh_workflow.run(project_root=tmp_path, config=config)
    assert result.status == RunStatus.COMPLETE

    release = find_release_for(tmp_path, config.paths.data_root, TRADE_DATE)
    assert release.release_id == result.release_id


def test_data_refresh_is_idempotent_on_identical_content(tmp_path: Path) -> None:
    config = _resolve(tmp_path)
    first = data_refresh_workflow.run(project_root=tmp_path, config=config)
    second = data_refresh_workflow.run(project_root=tmp_path, config=config)
    assert first.release_id == second.release_id
    assert first.path == second.path


def test_daily_blocks_without_a_published_release(tmp_path: Path) -> None:
    config = _resolve(tmp_path)
    result = daily_workflow.run(
        project_root=tmp_path, config=config, trade_date=TRADE_DATE, run_id="test_run"
    )
    assert result.status == RunStatus.BLOCKED
    assert result.reason is not None


def test_full_chain_daily_then_review(tmp_path: Path) -> None:
    config = _resolve(tmp_path)
    data_refresh_workflow.run(project_root=tmp_path, config=config)

    result = daily_workflow.run(
        project_root=tmp_path, config=config, trade_date=TRADE_DATE, run_id="test_run_1"
    )
    assert result.status == RunStatus.COMPLETE
    assert result.manifest_path is not None

    summary = review_workflow.run(
        project_root=tmp_path, runs_root=config.paths.runs_root, run_id=result.run_id
    )
    assert summary.trade_date == TRADE_DATE
    assert summary.status == RunStatus.COMPLETE.value
    assert "fixture_momentum@v1" in summary.strategy_local_status


@pytest.mark.skipif(
    PROJECT_OUTPUT_MODEL != "target_portfolio",
    reason=(
        "position carry-forward has nothing to carry for signal_batch: the fixture chain's "
        "known limitation (no signal-to-target conversion yet, see CURRENT_STATE.md) means "
        "every run's weights -- and therefore target_weights -- are legitimately empty"
    ),
)
def test_a_carried_position_marks_to_market_on_the_next_session(tmp_path: Path) -> None:
    """First day: no prior run exists, so today's return is pure cost drag.
    Second day: yesterday's recorded `target_weights` are carried forward
    and marked to market, even though nothing traded (docs §13's former
    "known fixture limitation" -- `realized_pnl` was always 0.0)."""
    import json

    config = _resolve(tmp_path)
    data_refresh_workflow.run(project_root=tmp_path, config=config)

    first = daily_workflow.run(
        project_root=tmp_path, config=config, trade_date="2026-01-30", run_id="carry_day_1"
    )
    assert first.status == RunStatus.COMPLETE
    first_manifest = json.loads(Path(first.manifest_path).read_text(encoding="utf-8"))
    first_pnl = first_manifest["daily_pnl"]["fixture_momentum@v1"]
    assert first_pnl["market_return"] == 0.0  # nothing was held overnight yet
    assert first_manifest["target_weights"]["fixture_momentum@v1"]  # recorded regardless of fills

    second = daily_workflow.run(
        project_root=tmp_path, config=config, trade_date="2026-02-02", run_id="carry_day_2"
    )
    assert second.status == RunStatus.COMPLETE
    second_manifest = json.loads(Path(second.manifest_path).read_text(encoding="utf-8"))
    second_pnl = second_manifest["daily_pnl"]["fixture_momentum@v1"]
    # Whatever the sign, a carried position against a moving fixture price
    # series produces a market_return that is not the first day's inert 0.0.
    assert second_pnl["market_return"] != 0.0


def test_daily_is_idempotent_on_identical_inputs(tmp_path: Path) -> None:
    config = _resolve(tmp_path)
    data_refresh_workflow.run(project_root=tmp_path, config=config)

    first = daily_workflow.run(
        project_root=tmp_path, config=config, trade_date=TRADE_DATE, run_id="same_run_id"
    )
    second = daily_workflow.run(
        project_root=tmp_path, config=config, trade_date=TRADE_DATE, run_id="same_run_id"
    )
    assert first.idempotent_hit is False
    assert second.idempotent_hit is True
    assert first.run_id == second.run_id
    assert first.manifest_path == second.manifest_path
    # docs §10: an idempotency hit is SKIPPED (exit 0), not a second COMPLETE
    assert first.status == RunStatus.COMPLETE
    assert second.status == RunStatus.SKIPPED


def test_non_trading_day_is_skipped_not_blocked(tmp_path: Path) -> None:
    """A scheduler calling `daily` every calendar day must not get a hard
    block (exit 2) on weekends -- that is the false alarm the status table
    exists to prevent."""
    config = _resolve(tmp_path)
    data_refresh_workflow.run(project_root=tmp_path, config=config)

    saturday = "2026-02-21"  # inside the fixture span, not one of its sessions
    result = daily_workflow.run(
        project_root=tmp_path, config=config, trade_date=saturday, run_id="weekend_run"
    )
    assert result.status == RunStatus.SKIPPED
    assert result.reason == "non_trading_day"


def test_date_outside_the_release_span_stays_blocked(tmp_path: Path) -> None:
    """Missing data is not a holiday: it must stay a hard block."""
    config = _resolve(tmp_path)
    data_refresh_workflow.run(project_root=tmp_path, config=config)

    result = daily_workflow.run(
        project_root=tmp_path, config=config, trade_date="2027-01-04", run_id="future_run"
    )
    assert result.status == RunStatus.BLOCKED


def test_publish_leaves_no_staging_residue_in_the_published_tree(tmp_path: Path) -> None:
    """`release_id` contains "/", so a staging name derived from it would
    create intermediate directories that survive the rename."""
    config = _resolve(tmp_path)
    result = data_refresh_workflow.run(project_root=tmp_path, config=config)

    releases_root = tmp_path / config.paths.data_root / "releases"
    stray = [
        path for path in releases_root.rglob("*")
        if path.is_dir() and path.name.startswith(".staging-")
    ]
    assert not stray, f"leftover staging directories: {stray}"
    assert (releases_root / result.release_id).is_dir()


def test_a_half_written_staging_release_is_never_discoverable(tmp_path: Path) -> None:
    """Simulates a publish that died after writing staging content but
    before the atomic rename: discovery must ignore it entirely."""
    import shutil

    config = _resolve(tmp_path)
    result = data_refresh_workflow.run(project_root=tmp_path, config=config)
    releases_root = tmp_path / config.paths.data_root / "releases"

    crashed = releases_root / STAGING_DIR_NAME / "deadbeef"
    shutil.copytree(releases_root / result.release_id, crashed)

    # still resolves to the one real release, no ambiguity
    release = find_release_for(tmp_path, config.paths.data_root, TRADE_DATE)
    assert release.release_id == result.release_id


def test_published_run_is_never_silently_overwritten(tmp_path: Path) -> None:
    """A different idempotency payload must never reuse an existing run_id."""
    runs_root = "var/runs"
    published_dir, hit = publish(
        project_root=tmp_path, runs_root=runs_root, run_id="fixed_id",
        files={"manifest.json": '{"a": 1}'},
        idempotency_payload={"k": "v1"},
    )
    assert hit is False

    try:
        publish(
            project_root=tmp_path, runs_root=runs_root, run_id="fixed_id",
            files={"manifest.json": '{"a": 2}'},
            idempotency_payload={"k": "v2"},  # different key, same run_id -> conflict
        )
        raise AssertionError("expected RunConflictError")
    except RunConflictError:
        pass

    # the original content must be untouched
    assert (published_dir / "manifest.json").read_text(encoding="utf-8") == '{"a": 1}'


def test_ambiguous_release_selection_is_refused(tmp_path: Path) -> None:
    """Two releases both satisfying PIT for the same date must not silently
    pick one -- that would be a disguised "latest" pointer."""
    from {{core_package}}.data import DataRelease
    from {{core_package}}.data.store import publish_release
    import pandas as pd

    config = _resolve(tmp_path)
    days = pd.bdate_range(start="2026-01-02", periods=20)
    content_a = pd.DataFrame({"FXA": [100.0] * len(days)}, index=days)
    content_b = pd.DataFrame({"FXA": [200.0] * len(days)}, index=days)  # different content

    release_a = DataRelease.build("dup_source", "v1", "2026-01-02", content_a)
    release_b = DataRelease.build("dup_source", "v2", "2026-01-02", content_b)
    publish_release(tmp_path, config.paths.data_root, release_a)
    publish_release(tmp_path, config.paths.data_root, release_b)

    as_of = days[-1].strftime("%Y-%m-%d")
    try:
        find_release_for(tmp_path, config.paths.data_root, as_of)
        raise AssertionError("expected AmbiguousReleaseError")
    except AmbiguousReleaseError:
        pass
