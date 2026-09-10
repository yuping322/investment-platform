from __future__ import annotations

import pytest

from {{core_package}}.contracts.output_models import (
    OutputModelMismatchError,
    SignalBatch,
    SignalRecord,
    TargetPortfolioIntent,
    validate_output,
)


def test_target_portfolio_passes_validation() -> None:
    intent = TargetPortfolioIntent(
        strategy_id="s", strategy_version="v1", as_of="2026-01-30",
        weights={"A": 0.5, "B": 0.5},
    )
    validate_output("target_portfolio", intent)  # no raise


def test_target_portfolio_rejects_empty_weights() -> None:
    intent = TargetPortfolioIntent(
        strategy_id="s", strategy_version="v1", as_of="2026-01-30", weights={},
    )
    with pytest.raises(OutputModelMismatchError):
        validate_output("target_portfolio", intent)


def test_target_portfolio_rejects_weights_over_one() -> None:
    intent = TargetPortfolioIntent(
        strategy_id="s", strategy_version="v1", as_of="2026-01-30",
        weights={"A": 0.9, "B": 0.9},
    )
    with pytest.raises(OutputModelMismatchError):
        validate_output("target_portfolio", intent)


def test_signal_batch_passes_validation() -> None:
    batch = SignalBatch(
        strategy_id="s", strategy_version="v1", as_of="2026-01-30",
        signals=(SignalRecord(symbol="A", timestamp="2026-01-30", confidence=0.8, direction="long"),),
    )
    validate_output("signal_batch", batch)  # no raise


def test_output_model_mismatch_is_rejected() -> None:
    intent = TargetPortfolioIntent(
        strategy_id="s", strategy_version="v1", as_of="2026-01-30", weights={"A": 1.0},
    )
    with pytest.raises(OutputModelMismatchError):
        validate_output("signal_batch", intent)


def test_unknown_output_model_is_rejected() -> None:
    intent = TargetPortfolioIntent(
        strategy_id="s", strategy_version="v1", as_of="2026-01-30", weights={"A": 1.0},
    )
    with pytest.raises(ValueError):
        validate_output("not_a_real_model", intent)
