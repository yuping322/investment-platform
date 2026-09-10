"""End-to-end fixture chain: data-refresh -> daily -> review, with
idempotency and immutable-run guarantees actually exercised (docs §18.4).
"""

from __future__ import annotations

from pathlib import Path

from {{core_package}}.artifacts import RunStatus
from {{core_package}}.artifacts.run_store import RunConflictError, publish
from {{core_package}}.config import resolve
from {{core_package}}.data.store import AmbiguousReleaseError, find_release_for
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
