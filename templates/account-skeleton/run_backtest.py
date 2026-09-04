"""跑一遍完整回测，打印净值并写出 AccountReport。

    python3 run_backtest.py

骨架用合成数据，所以这条命令永远能跑，不需要任何凭证或网络。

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

from account.config import DEFAULT
from account.data import CST, generate_bars, sessions_between
from account.daily import latest_prices, run_one_day
from account.ledger import Ledger
from account.report import build_report

UNIVERSE = ["600000.SH", "000001.SZ", "600519.SH", "000858.SZ", "300750.SZ"]


def main() -> int:
    sessions = sessions_between(date(2026, 1, 1), date(2026, 6, 30))
    bars = generate_bars(UNIVERSE, sessions)
    ledger = Ledger.opening(DEFAULT.initial_cash)

    blocked = 0
    nav_by_date: dict[date, Decimal] = {}
    for session in sessions:
        # 决策发生在开盘前，因此只能看到前一日收盘后发布的数据
        decision_at = datetime.combine(session, time(9, 0), tzinfo=CST)
        result = run_one_day(
            ledger,
            bars,
            trade_date=session,
            decision_at=decision_at,
            sessions=sessions,
            config=DEFAULT,
        )
        ledger = result.ledger
        if result.blocked_reason:
            blocked += 1
        nav_by_date[session] = ledger.equity(latest_prices(bars, upto=session))

    prices = latest_prices(bars, upto=sessions[-1])
    report = build_report(
        ledger,
        prices,
        account_id=DEFAULT.account_id,
        schema_version=DEFAULT.schema_version,
        as_of=datetime.combine(sessions[-1], time(15, 0), tzinfo=CST),
    )
    nav = ledger.equity(prices)

    nav_series = pd.Series({d: float(v) for d, v in nav_by_date.items()}).sort_index()
    daily_returns = nav_series.pct_change().dropna()

    ann_ret = annualized_return(daily_returns, periods_per_year=252, method="geometric")
    sharpe = sharpe_ratio(daily_returns, periods_per_year=252, method="geometric")
    mdd = max_drawdown(daily_returns, method="geometric")
    calmar = calmar_ratio(daily_returns, periods_per_year=252)

    print(f"sessions          {len(sessions)}  (blocked {blocked})")
    print(f"fills             {len(ledger.fills)}")
    print(f"fees              {ledger.total_fees:.2f}")
    print(f"realized pnl      {ledger.realized_pnl:.2f}")
    print(f"NAV               {nav:.2f}  ({float(nav / DEFAULT.initial_cash - 1) * 100:+.2f}%)")
    print(f"annualized return {ann_ret:+.2%}  (geometric)")
    print(f"sharpe            {sharpe:.2f}  (geometric)")
    print(f"max drawdown      {mdd:.2%}")
    print(f"calmar            {calmar:.2f}")
    print()
    print(report.to_json())
    return 0


if __name__ == "__main__":
    sys.exit(main())
