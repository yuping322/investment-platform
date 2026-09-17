from __future__ import annotations

from dataclasses import dataclass

import pandas as pd
import pytest

from {{core_package}}.review.boards import label_period, performance_summary


def _returns(n: int, value: float = 0.001) -> pd.Series:
    dates = pd.bdate_range("2026-01-02", periods=n)
    return pd.Series([value] * n, index=dates)


def test_performance_summary_below_minimum_returns_none_not_zero() -> None:
    """0.0 would be indistinguishable from "computed and genuinely flat";
    a RuleSet gate must see this as INSUFFICIENT, not a real number."""
    summary = performance_summary(_returns(5), minimum_observations=20)
    assert summary["evidence_status"] == "insufficient_sample"
    assert summary["sharpe"] is None
    assert summary["max_drawdown"] is None
    assert summary["n_observations"] == 5


def test_performance_summary_zero_observations_is_data_missing() -> None:
    summary = performance_summary(pd.Series(dtype=float), minimum_observations=20)
    assert summary["evidence_status"] == "data_missing"
    assert summary["n_observations"] == 0


def test_performance_summary_at_minimum_computes_real_numbers() -> None:
    summary = performance_summary(_returns(20), minimum_observations=20)
    assert summary["evidence_status"] == "ok"
    assert summary["sharpe"] is not None
    assert isinstance(summary["sharpe"], float)
    assert summary["max_drawdown"] is not None


def test_performance_summary_records_metrics_version() -> None:
    from {{core_package}}.review.boards import METRICS_VERSION

    summary = performance_summary(_returns(20), minimum_observations=20)
    assert summary["metrics_version"] == METRICS_VERSION


def test_performance_summary_drops_nan_before_counting() -> None:
    values = _returns(25)
    values.iloc[0:10] = float("nan")
    summary = performance_summary(values, minimum_observations=20)
    assert summary["n_observations"] == 15
    assert summary["evidence_status"] == "insufficient_sample"


@dataclass(frozen=True)
class _FakePeriodSpec:
    research: tuple[str, str]
    validation: tuple[str, str]
    lockbox: tuple[str, str]
    forward_start: str
    boundary_convention: str


_NON_ADJACENT = _FakePeriodSpec(
    research=("2026-01-01", "2026-01-10"),
    validation=("2026-01-20", "2026-01-31"),
    lockbox=("2026-02-10", "2026-02-20"),
    forward_start="2026-03-01",
    boundary_convention="lockbox_owns_shared_session",
)

_ADJACENT = _FakePeriodSpec(
    research=("2026-01-01", "2026-01-15"),
    validation=("2026-01-15", "2026-01-31"),  # shares 2026-01-15 with research
    lockbox=("2026-02-01", "2026-02-15"),
    forward_start="2026-03-01",
    boundary_convention="validation_owns_shared_session",
)


@pytest.mark.parametrize(
    "trade_date,expected",
    [
        ("2026-01-05", "research"),
        ("2026-01-25", "validation"),
        ("2026-02-15", "lockbox"),
        ("2026-03-05", "forward"),
        ("2026-01-16", None),  # falls in the gap between research and validation
    ],
)
def test_label_period_non_adjacent_ranges(trade_date: str, expected: str | None) -> None:
    assert label_period(trade_date, _NON_ADJACENT) == expected


def test_label_period_honors_boundary_convention_for_a_shared_date() -> None:
    """2026-01-15 is the last day of `research` and the first day of
    `validation`; `boundary_convention` names `validation` as the owner,
    so it must resolve there, not silently pick one or raise."""
    assert label_period("2026-01-15", _ADJACENT) == "validation"


def test_label_period_raises_when_boundary_convention_names_neither_match() -> None:
    bad_spec = _FakePeriodSpec(
        research=("2026-01-01", "2026-01-15"),
        validation=("2026-01-15", "2026-01-31"),
        lockbox=("2026-02-01", "2026-02-15"),
        forward_start="2026-03-01",
        boundary_convention="lockbox_owns_shared_session",  # lockbox isn't one of the two matches
    )
    with pytest.raises(ValueError):
        label_period("2026-01-15", bad_spec)
