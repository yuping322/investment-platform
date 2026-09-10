"""Project-level strategy output contracts.

A generated project fixes exactly one of these as its
`strategy_output_model` at generation time (see template.toml). Both shapes
live in core because they are simple, stable data shapes with no business
meaning of their own; which one a given project's strategies actually use is
declared per-strategy by `StrategyPluginDescriptor.output_model` and
enforced by `validate_output`.

Strategies express intent or signal only. They never compute fills, cost,
final PnL, ledger entries, or admission status.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal, Mapping

OutputModel = Literal["target_portfolio", "signal_batch"]

SUPPORTED_OUTPUT_MODELS: frozenset[str] = frozenset({"target_portfolio", "signal_batch"})


@dataclass(frozen=True)
class TargetPortfolioIntent:
    """A strategy's desired target holdings, before risk/execution/cost."""

    strategy_id: str
    strategy_version: str
    as_of: str  # ISO date the intent is valid for (trade date), not decision time
    weights: Mapping[str, float]  # symbol -> target weight; framework validates completeness
    observations: Mapping[str, float] = field(default_factory=dict)  # e.g. per-symbol score

    def output_model(self) -> OutputModel:
        return "target_portfolio"


@dataclass(frozen=True)
class SignalRecord:
    symbol: str
    timestamp: str  # ISO timestamp, signal time (not decision/execution time)
    confidence: float
    direction: Literal["long", "short", "flat"]


@dataclass(frozen=True)
class SignalBatch:
    """A strategy's standardized, timestamped, confidence-scored signals."""

    strategy_id: str
    strategy_version: str
    as_of: str
    signals: tuple[SignalRecord, ...]

    def output_model(self) -> OutputModel:
        return "signal_batch"


StrategyOutput = TargetPortfolioIntent | SignalBatch


class OutputModelMismatchError(ValueError):
    """A strategy returned an output shape the project did not select."""


def validate_output(expected_model: str, result: StrategyOutput) -> None:
    if expected_model not in SUPPORTED_OUTPUT_MODELS:
        raise ValueError(f"unknown project output model: {expected_model!r}")
    actual = result.output_model()
    if actual != expected_model:
        raise OutputModelMismatchError(
            f"strategy {result.strategy_id}@{result.strategy_version} returned "
            f"{actual!r}, project requires {expected_model!r}"
        )
    if actual == "target_portfolio":
        assert isinstance(result, TargetPortfolioIntent)
        if not result.weights:
            raise OutputModelMismatchError("target_portfolio intent has no weights")
        total = sum(result.weights.values())
        if total < -1e-6 or total > 1.0 + 1e-6:
            raise OutputModelMismatchError(
                f"target_portfolio weights sum to {total}, must be within [0, 1]"
            )
    elif actual == "signal_batch":
        assert isinstance(result, SignalBatch)
        if not result.signals:
            raise OutputModelMismatchError("signal_batch has no signals")
