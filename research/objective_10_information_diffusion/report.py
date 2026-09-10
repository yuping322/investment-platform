from __future__ import annotations

import pandas as pd
from quant_core.evaluation.performance import max_drawdown, sharpe_ratio


def summarize(result: pd.DataFrame) -> dict[str, float | str]:
    return {
        "decision": "CONTINUE" if result["nav"].iloc[-1] > 1 else "STOP",
        "total_return": float(result["nav"].iloc[-1] - 1),
        "sharpe": sharpe_ratio(result["net_return"], periods_per_year=252),
        "max_drawdown": max_drawdown(result["net_return"]),
    }
