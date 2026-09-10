"""Per-strategy adapter test: fixed input, deterministic output.

This is an adapter-correctness check (docs strategy-admission-framework.md
§7 "最小复现要求"), not a re-validation of the strategy's economics: fixed
fixture input, fixed code version, same signal set within tolerance.
"""

from __future__ import annotations

from {{core_package}}.data import DataView
from {{extension_package}}.data_sources.fixture_prices import (
    FIXTURE_SYMBOLS,
    fixture_close_prices,
)
from {{extension_package}}.strategies.fixture_momentum.implementation import build


def test_fixture_momentum_selects_top_k_from_universe() -> None:
    closes = fixture_close_prices()
    as_of = closes.index[-1].strftime("%Y-%m-%d")
    view = DataView(as_of=as_of, closes=closes)

    strategy = build()
    result = strategy.generate(view, params={})

    selected = set(result.weights) if hasattr(result, "weights") else {
        record.symbol for record in result.signals
    }
    # The fixed seeds make the *set* deterministic across runs (asserted
    # separately below); this test only pins the shape of the selection,
    # not which symbols win on any given noisy random-walk realization.
    assert len(selected) == 2
    assert selected.issubset(set(FIXTURE_SYMBOLS))


def test_fixture_momentum_is_deterministic_across_calls() -> None:
    closes = fixture_close_prices()
    as_of = closes.index[-1].strftime("%Y-%m-%d")
    view = DataView(as_of=as_of, closes=closes)
    strategy = build()

    first = strategy.generate(view, params={})
    second = strategy.generate(view, params={})

    assert first == second
