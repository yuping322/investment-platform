from __future__ import annotations

import pandas as pd
from quant_core.evaluation.performance import annualized_return, max_drawdown, sharpe_ratio


def summarize(result: pd.DataFrame) -> dict[str, float | str]:
    returns = result["net_return"]
    return {
        "decision": "CONTINUE" if float(result["nav"].iloc[-1]) >= 1.0 else "STOP",
        "total_return": float(result["nav"].iloc[-1] - 1.0),
        "annualized_return": annualized_return(returns, periods_per_year=252, method="geometric"),
        "sharpe": sharpe_ratio(returns, periods_per_year=252),
        "max_drawdown": max_drawdown(returns),
        "mean_cost": float(result["cost"].mean()),
    }
