"""fixture_momentum implementation.

A minimal cross-sectional momentum rule over the fixture price universe.
Deliberately simple: it exists to prove the vertical chain works end to
end, not to be a real signal. Replace this strategy rather than extending
it once real business logic lands.

Uses quant-core's stateless indicator and cross-section functions directly
-- no local reimplementation of momentum or ranking.
"""

from __future__ import annotations

from quant_core.factors.cross_section import cross_rank
from quant_core.indicators.trend import momentum

from {{core_package}}.contracts.output_models import (
    SignalBatch,
    SignalRecord,
    StrategyOutput,
    TargetPortfolioIntent,
)
from {{core_package}}.strategy_api import PROJECT_OUTPUT_MODEL

DEFAULT_WINDOW = 10
DEFAULT_TOP_K = 2


class FixtureMomentumStrategy:
    """Implements {{core_package}}.contracts.strategy.StrategyProtocol."""

    strategy_id = "fixture_momentum"
    strategy_version = "v1"

    def generate(self, data_view: object, params: dict[str, object]) -> StrategyOutput:
        closes = data_view.closes  # type: ignore[attr-defined]
        as_of = data_view.as_of  # type: ignore[attr-defined]
        window = int(params.get("window", DEFAULT_WINDOW))
        top_k = int(params.get("top_k", DEFAULT_TOP_K))

        momentum_panel = momentum(closes, window=window)
        rank_panel = cross_rank(momentum_panel.dropna(how="all"))
        as_of_ranks = rank_panel.loc[as_of].dropna().sort_values(ascending=False)
        selected = as_of_ranks.head(top_k)

        if PROJECT_OUTPUT_MODEL == "target_portfolio":
            weight = 1.0 / len(selected) if len(selected) else 0.0
            return TargetPortfolioIntent(
                strategy_id=self.strategy_id,
                strategy_version=self.strategy_version,
                as_of=as_of,
                weights={symbol: weight for symbol in selected.index},
                observations={symbol: float(rank) for symbol, rank in selected.items()},
            )

        signals = tuple(
            SignalRecord(
                symbol=symbol,
                timestamp=as_of,
                confidence=float(rank),
                direction="long",
            )
            for symbol, rank in selected.items()
        )
        return SignalBatch(
            strategy_id=self.strategy_id,
            strategy_version=self.strategy_version,
            as_of=as_of,
            signals=signals,
        )


def build() -> FixtureMomentumStrategy:
    return FixtureMomentumStrategy()
