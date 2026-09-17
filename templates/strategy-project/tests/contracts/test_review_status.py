from __future__ import annotations

from {{core_package}}.review.status import board_status, worst_status


def test_board_status_zero_observations_is_data_missing() -> None:
    assert board_status(0, minimum=20) == "data_missing"


def test_board_status_below_minimum_is_insufficient_sample() -> None:
    assert board_status(5, minimum=20) == "insufficient_sample"


def test_board_status_at_or_above_minimum_is_ok() -> None:
    assert board_status(20, minimum=20) == "ok"
    assert board_status(100, minimum=20) == "ok"


def test_board_status_blocked_overrides_observation_count() -> None:
    assert board_status(1000, minimum=20, blocked=True) == "blocked"


def test_worst_status_blocked_dominates() -> None:
    assert worst_status(["ok", "insufficient_sample", "blocked"]) == "blocked"


def test_worst_status_empty_input_is_data_missing() -> None:
    """Nothing to aggregate is itself a missing-evidence condition, not a pass."""
    assert worst_status([]) == "data_missing"


def test_worst_status_all_ok_is_ok() -> None:
    assert worst_status(["ok", "ok"]) == "ok"


def test_worst_status_not_applicable_ranks_ahead_of_ok() -> None:
    assert worst_status(["ok", "not_applicable"]) == "not_applicable"
