"""按配置跑一遍数据→目标权重→成本后回测→结论这条直线组合。

    python3 run.py

不创建 Engine/Manager/Registry；这里只是按顺序调用 data / strategy /
backtest，再按 walk-forward 分折汇总证据（分折调用
quant_core.evaluation.splitting.walk_forward_split，绩效统计调用
quant_core.evaluation，本文件不重新实现）。
"""

from __future__ import annotations

import sys
from datetime import date, time
from pathlib import Path

import pandas as pd
import yaml
from quant_core.evaluation import (
    annualized_return,
    calmar_ratio,
    max_drawdown,
    sharpe_ratio,
    walk_forward_split,
)

from backtest import BacktestResult, run_backtest
from data import decision_calendar, generate_synthetic_raw_bars, prepare_data, sessions_between
from strategy import generate_targets

CONFIG_PATH = Path(__file__).parent / "config.yaml"


def load_config() -> dict:
    return yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8"))


def fold_metrics(daily: pd.DataFrame) -> dict[str, float]:
    returns = daily.set_index("trade_date")["net_return"]
    return {
        "annualized_return": annualized_return(returns, periods_per_year=252, method="geometric"),
        "sharpe": sharpe_ratio(returns, periods_per_year=252, method="geometric"),
        "max_drawdown": max_drawdown(returns, method="geometric"),
        "calmar": calmar_ratio(returns, periods_per_year=252),
    }


def summarize(result: BacktestResult, *, sessions: list[date], walk_forward: dict) -> dict:
    """按 walk-forward 把整段回测切成几折，逐折汇总证据——一次跑完全程
    报一个数会掩盖折间的不稳定性（同样的教训，见 templates/account-
    skeleton 和上一版 templates/etf-trend-account 的说明）。
    """
    folds = walk_forward_split(
        len(sessions),
        min_train=walk_forward["min_train_sessions"],
        min_test=walk_forward["min_test_sessions"],
        n_windows=walk_forward["n_windows"],
        expanding=True,
    )
    daily_by_date = result.daily.set_index("trade_date")
    fold_summaries = []
    for fold in folds:
        test_sessions = sessions[fold.test_start : fold.test_end]
        fold_daily = result.daily[result.daily["trade_date"].isin(test_sessions)]
        metrics = fold_metrics(fold_daily)
        fold_summaries.append(
            {
                "test_start": test_sessions[0],
                "test_end": test_sessions[-1],
                "n_sessions": len(test_sessions),
                **metrics,
            }
        )
    cost_drag = float(1.0 - (1.0 - result.daily["cost"]).prod())
    n_traded = int((result.rebalances["turnover"] > 0).sum()) if not result.rebalances.empty else 0
    return {
        "folds": fold_summaries,
        "n_decisions": len(result.rebalances),
        "n_traded": n_traded,
        "final_nav": float(daily_by_date["nav"].iloc[-1]),
        "cost_drag": cost_drag,
    }


def main() -> int:
    config = load_config()
    universe = config["universe"]
    sample = config["sample"]
    strategy_cfg = config["strategy"]
    execution_cfg = config["execution"]

    sessions = sessions_between(
        date.fromisoformat(sample["start_date"]), date.fromisoformat(sample["end_date"])
    )
    raw = generate_synthetic_raw_bars(universe, sessions, seed=sample["synthetic_seed"])

    decisions = decision_calendar(
        sessions, every_sessions=strategy_cfg["rebalance_every_sessions"], decision_time=time(9, 0)
    )
    prepared = prepare_data(raw, decisions=decisions)

    targets = generate_targets(
        prepared,
        decisions=decisions,
        lookback_sessions=strategy_cfg["lookback_sessions"],
        absolute_trend_threshold=strategy_cfg["absolute_trend_threshold"],
        top_n=strategy_cfg["top_n"],
    )

    result = run_backtest(
        targets,
        prepared,
        sessions,
        decisions=decisions,
        initial_aum=execution_cfg["initial_aum"],
        commission_bps=execution_cfg["commission_bps"],
        stamp_duty_bps=execution_cfg["stamp_duty_bps"],
        adv_window=execution_cfg["adv_window"],
        vol_window=execution_cfg["vol_window"],
    )

    summary = summarize(result, sessions=sessions, walk_forward=config["walk_forward"])

    print(f"决策次数：{summary['n_decisions']}（每 {strategy_cfg['rebalance_every_sessions']} 个交易日一次）")
    print(
        f"实际发生换手的次数：{summary['n_traded']}"
        f"（差值 {summary['n_decisions'] - summary['n_traded']} 是目标权重跟前一次决策完全相同，"
        "包括全部标的都没通过绝对趋势过滤、连续维持现金的情形）"
    )
    print()
    for i, fold in enumerate(summary["folds"]):
        print(
            f"fold {i}  test={fold['test_start']}..{fold['test_end']} ({fold['n_sessions']} sessions)"
        )
        print(
            f"  annualized return {fold['annualized_return']:+.2%}"
            f"  sharpe {fold['sharpe']:.2f}"
            f"  max_dd {fold['max_drawdown']:.2%}"
            f"  calmar {fold['calmar']:.2f}"
        )
    print()
    print(f"最终净值：{summary['final_nav']:.2f}（起始 {execution_cfg['initial_aum']:.2f}）")
    print(f"成本对净值的累计拖累：{summary['cost_drag']:.2%}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
