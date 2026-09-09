"""按配置跑一遍：数据 -> 目标权重 -> 两条执行路径 -> 分折证据与对账。

    python3 run.py

只做直线组合，不创建 Engine/Manager/Registry。分折用
`quant_core.evaluation.splitting.walk_forward_split`，绩效统计用
`quant_core.evaluation`，两条路径的对账用 `quant_core.backtest.comparison`
——本文件不重新实现其中任何一项。
"""

from __future__ import annotations

import hashlib
import subprocess
from pathlib import Path

import pandas as pd
import yaml
from quant_core.evaluation.performance import (
    annualized_return,
    max_drawdown,
    sharpe_ratio,
)
from quant_core.evaluation.splitting import walk_forward_split

from backtest import reconcile, run_ledger, run_vectorized
from data import generate_synthetic_raw_bars, panel, prepare_data
from strategy import generate_targets, target_panel

CONFIG_PATH = Path(__file__).parent / "config.yaml"

# 两条路径的净值允许的差额。这不是数值容差，是**研究判据**：现实执行摩擦
# 把理想净值吃掉超过 8 个百分点时，"排除不可成交样本后优势消失"这条停止
# 条件（目标 01 第 11 节）就要被认真对待，而不是被当成对账误差调大阈值。
FRICTION_TOLERANCE = 0.08


def load_config() -> dict:
    return yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8"))


def config_hash() -> str:
    return hashlib.sha256(CONFIG_PATH.read_bytes()).hexdigest()[:12]


def code_commit() -> str:
    try:
        return subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=Path(__file__).parent,
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def fold_metrics(returns: pd.Series) -> dict[str, float]:
    return {
        "annualized_return": annualized_return(returns, periods_per_year=252, method="geometric"),
        "sharpe": sharpe_ratio(returns, periods_per_year=252, method="geometric"),
        "max_drawdown": max_drawdown(returns, method="geometric"),
    }


def benchmark_returns(prepared) -> pd.Series:
    """基准：全池等权买入持有（按开盘价，与策略同一成交基准）。

    退市标的在最后一个有行情的交易日之后没有价格，这里让它退出等权组合
    ——基准不承担策略才有的退市回收假设，两者的差异记在 README。
    """
    open_prices = panel(prepared.bars, "open")
    per_name = open_prices.pct_change()
    return per_name.mean(axis=1, skipna=True).fillna(0.0)


def friction_summary(audit: pd.DataFrame) -> pd.DataFrame:
    """哪些现实摩擦真的发生了、发生了多少天、落在哪些标的上。

    这张表是这份研究的主要交付物之一：一个没有任何摩擦被触发的回测，
    说明的是场景没覆盖到，不是策略稳健。
    """
    rows = []
    for label, column in [
        ("涨跌停/停牌导致买不进", "blocked_buy"),
        ("涨跌停/停牌导致卖不出", "blocked_sell"),
        ("T+1 未结算导致减不动", "unsettled_sell"),
    ]:
        hit = audit[audit[column] != ""]
        names = sorted({name for value in hit[column] for name in value.split(",")})
        rows.append({"摩擦": label, "发生天数": len(hit), "涉及标的": ", ".join(names) or "-"})
    return pd.DataFrame(rows)


def main() -> None:
    config = load_config()
    prepared = prepare_data(generate_synthetic_raw_bars(config), config)
    targets = generate_targets(prepared, parameters=config["strategy"])
    weights = target_panel(targets.targets, prepared.sessions)

    ideal = run_vectorized(prepared, weights, config)
    ledger = run_ledger(prepared, weights, config)
    ledger_nav = ledger.daily.set_index("trade_date")["nav"]

    print("=" * 78)
    print("01 · A 股低换手短周期均值回归（G0 研究）")
    print("=" * 78)
    print(f"样本            {config['sample']['start_date']} .. {config['sample']['end_date']}"
          f"（{len(prepared.sessions)} 个交易日，{len(config['universe'])} 只标的）")
    print(f"数据版本        合成，seed={config['sample']['synthetic_seed']}")
    print(f"配置 hash       {config_hash()}")
    print(f"代码 commit     {code_commit()}")
    print("实验次数        1（本轮单点，未做参数搜索；参数空间见 config.yaml）")
    print()

    print("— 现实摩擦是否真的被触发 " + "-" * 50)
    print(friction_summary(ledger.audit).to_string(index=False))
    print()

    print("— 两条执行路径 " + "-" * 60)
    result, table = reconcile(ideal.nav, ledger_nav, tolerance=FRICTION_TOLERANCE)
    print(f"理想路径末值    {ideal.nav.iloc[-1]:.4f}（无股数、无现金、无 T+1、无涨跌停）")
    print(f"账本路径末值    {ledger.daily['nav'].iloc[-1]:.4f}（按手数成交、受全部规则约束）")
    print(f"最大净值差      {result.max_abs_diff:.4f}"
          f"（判据 {FRICTION_TOLERANCE:.2f}，{'通过' if result.matches else '未通过'}，"
          f"对比 {result.n_compared} 个时点）")
    print(f"账本累计费用    {ledger.audit['cost'].sum():,.0f} 元"
          f"（占初始资金 {ledger.audit['cost'].sum() / config['sample']['initial_aum']:.2%}）")
    print(f"平均仓位        {ledger.audit['invested_fraction'].mean():.1%}"
          f"（其余为现金；目标权重之和小于 1 时不补仓）")
    print()
    print(table.iloc[::80].to_string())
    print()

    print("— 分折证据（账本路径 vs 等权买入持有基准） " + "-" * 30)
    benchmark = benchmark_returns(prepared)
    ledger_returns = pd.Series(
        ledger.daily["net_return"].to_numpy(), index=pd.DatetimeIndex(pd.to_datetime(ledger.daily["trade_date"]))
    )
    folds = walk_forward_split(len(ledger_returns), min_train=80, min_test=40, n_windows=3)
    rows = []
    for fold_index, fold in enumerate(folds, start=1):
        window = ledger_returns.iloc[fold.test_start : fold.test_end]
        base = benchmark.reindex(window.index).fillna(0.0)
        rows.append(
            {
                "fold": fold_index,
                "样本外区间": f"{window.index[0].date()} .. {window.index[-1].date()}",
                **{f"策略_{k}": round(v, 4) for k, v in fold_metrics(window).items()},
                "基准_年化": round(fold_metrics(base)["annualized_return"], 4),
            }
        )
    print(pd.DataFrame(rows).to_string(index=False))
    print()
    print("结论与停止条件见 README.md；本轮是基础设施验证，不是收益结论。")


if __name__ == "__main__":
    main()
