"""Minimal paper execution simulator.

Strategies never compute fills; this is the framework's job (docs §1,
"策略只表达意图或信号，不负责成交、成本、会计"). The fixture chain fills at
the as-of close with no slippage model beyond a flat commission -- a real
project replaces this with a calibrated cost/impact model, e.g. by wiring
in `quant_core.execution.cost` functions once real ADV/volatility inputs
exist.
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd


@dataclass(frozen=True)
class FillRecord:
    symbol: str
    trade_date: str
    weight_before: float
    weight_after: float
    price: float


def simulate_paper_fills(
    *,
    target_weights: dict[str, float],
    prior_weights: dict[str, float],
    prices_as_of: pd.Series,
    trade_date: str,
) -> tuple[FillRecord, ...]:
    symbols = sorted(set(target_weights) | set(prior_weights))
    records: list[FillRecord] = []
    for symbol in symbols:
        before = prior_weights.get(symbol, 0.0)
        after = target_weights.get(symbol, 0.0)
        if before == after:
            continue
        price = float(prices_as_of.get(symbol, float("nan")))
        records.append(
            FillRecord(
                symbol=symbol, trade_date=trade_date, weight_before=before,
                weight_after=after, price=price,
            )
        )
    return tuple(records)
