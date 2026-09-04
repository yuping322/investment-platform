"""按 purged walk-forward 分段跑回测，逐折打印样本外表现，并写出最新一折
的 AccountReport。

    python3 run_backtest.py

骨架用合成数据，所以这条命令永远能跑，不需要任何凭证或网络。

不再"一次跑完全程"报一个数：用 quant_core.evaluation.splitting.
walk_forward_split 把整个区间切成几折，每折只看自己的样本外（test）窗口，
账本从初始资金重新开始。这里没有需要调参的自由参数（signal.py 的动量
窗口是写死的教科书示例），所以 train 区间在骨架里不做任何计算——分段
纯粹是为了展示"回测报告应该按 OOS 窗口分段汇总，而不是一次跑完全程报
一个数"这件事本身；真实仓库如果有参数寻优，寻优该发生在每折的 train
区间，出的参数只用于该折的 test 区间。切分公式（train/test 边界怎么算）
调用 quant_core，不自己实现。

绩效统计（年化收益、Sharpe、最大回撤、Calmar）调用 quant_core.evaluation，
不在骨架里再实现一遍——这些是确定型计算，账户仓库不该有自己的一份。
"""

from __future__ import annotations

import sys
from datetime import date, datetime, time
from decimal import Decimal

import pandas as pd
from quant_core.evaluation.performance import (
    annualized_return,
    calmar_ratio,
    max_drawdown,
    sharpe_ratio,
)
from quant_core.evaluation.splitting import walk_forward_split

from account.config import DEFAULT, AccountConfig
from account.daily import latest_prices, run_one_day
from account.data import CST, Bar, generate_bars, sessions_between
from account.ledger import Ledger
from account.report import build_report

UNIVERSE = ["600000.SH", "000001.SZ", "600519.SH", "000858.SZ", "300750.SZ"]


def run_fold(
    bars: list[Bar], fold_sessions: list[date], *, config: AccountConfig
) -> tuple[pd.Series, Ledger, int]:
    """跑一折的样本外区间：账本从初始资金重新开始，不带上一折的持仓/现金。

    信号仍然能看到该折开始之前的历史行情（visible_bars 按 decision_at
    截断，跟折的边界无关）——重置的是账本状态，不是市场数据可见性。
    """
    ledger = Ledger.opening(config.initial_cash)
    blocked = 0
    nav_by_date: dict[date, Decimal] = {}
    for session in fold_sessions:
        decision_at = datetime.combine(session, time(9, 0), tzinfo=CST)
        result = run_one_day(
            ledger,
            bars,
            trade_date=session,
            decision_at=decision_at,
            sessions=fold_sessions,
            config=config,
        )
        ledger = result.ledger
        if result.blocked_reason:
            blocked += 1
        nav_by_date[session] = ledger.equity(latest_prices(bars, upto=session))
    nav_series = pd.Series({d: float(v) for d, v in nav_by_date.items()}).sort_index()
    return nav_series, ledger, blocked


def fold_metrics(nav_series: pd.Series) -> dict[str, float]:
    daily_returns = nav_series.pct_change().dropna()
    return {
        "annualized_return": annualized_return(daily_returns, periods_per_year=252, method="geometric"),
        "sharpe": sharpe_ratio(daily_returns, periods_per_year=252, method="geometric"),
        "max_drawdown": max_drawdown(daily_returns, method="geometric"),
        "calmar": calmar_ratio(daily_returns, periods_per_year=252),
    }


def main() -> int:
    sessions = sessions_between(date(2026, 1, 1), date(2026, 6, 30))
    bars = generate_bars(UNIVERSE, sessions)

    wf = DEFAULT.walk_forward
    folds = walk_forward_split(
        len(sessions),
        min_train=wf.min_train_sessions,
        min_test=wf.min_test_sessions,
        n_windows=wf.n_windows,
        expanding=wf.expanding,
    )
    if not folds:
        print("样本不足，没有一折满足 min_train/min_test，检查 config.walk_forward")
        return 1

    print(f"walk-forward: {len(folds)} 折，n_windows={wf.n_windows}（区间不够长的折已跳过）")
    print()

    fold_sharpes: list[float] = []
    fold_returns: list[float] = []
    last_ledger: Ledger | None = None
    last_prices: dict[str, Decimal] | None = None
    last_test_end: date | None = None

    for i, fold in enumerate(folds):
        test_sessions = sessions[fold.test_start : fold.test_end]
        nav_series, ledger, blocked = run_fold(bars, test_sessions, config=DEFAULT)
        metrics = fold_metrics(nav_series)
        fold_sharpes.append(metrics["sharpe"])
        fold_returns.append(metrics["annualized_return"])

        nav = ledger.equity(latest_prices(bars, upto=test_sessions[-1]))
        print(
            f"fold {i}  test={test_sessions[0]}..{test_sessions[-1]}"
            f" ({len(test_sessions)} sessions, blocked {blocked})"
        )
        print(
            f"  NAV {nav:.2f} ({float(nav / DEFAULT.initial_cash - 1) * 100:+.2f}%)"
            f"  fills {len(ledger.fills)}  fees {ledger.total_fees:.2f}"
        )
        print(
            f"  annualized return {metrics['annualized_return']:+.2%}"
            f"  sharpe {metrics['sharpe']:.2f}"
            f"  max_dd {metrics['max_drawdown']:.2%}"
            f"  calmar {metrics['calmar']:.2f}"
        )
        print()

        last_ledger = ledger
        last_prices = latest_prices(bars, upto=test_sessions[-1])
        last_test_end = test_sessions[-1]

    sharpe_series = pd.Series(fold_sharpes)
    return_series = pd.Series(fold_returns)
    print(
        f"跨折稳定性：sharpe 均值 {sharpe_series.mean():.2f} 标准差 {sharpe_series.std():.2f}"
        f"  年化收益均值 {return_series.mean():+.2%} 标准差 {return_series.std():.2%}"
    )
    print("标准差越小，说明策略在不同时间段的样本外表现越稳定——这正是")
    print("purged walk-forward 分段要看的东西，而不是一个笼统的全期数字。")
    print()

    # AccountReport 只反映"当前账户状态"，不关心走过了几折——用最近一折
    # （距今最近的样本外窗口）的账本，是对"当前状态"最合理的近似。
    assert last_ledger is not None and last_prices is not None and last_test_end is not None
    report = build_report(
        last_ledger,
        last_prices,
        account_id=DEFAULT.account_id,
        schema_version=DEFAULT.schema_version,
        as_of=datetime.combine(last_test_end, time(15, 0), tzinfo=CST),
    )
    print(report.to_json())
    return 0


if __name__ == "__main__":
    sys.exit(main())
