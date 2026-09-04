"""跑一遍完整回测，打印净值并写出 AccountReport。

    python3 run_backtest.py

骨架用合成数据，所以这条命令永远能跑，不需要任何凭证或网络。
"""

from __future__ import annotations

import sys
from datetime import date, datetime, time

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

    prices = latest_prices(bars, upto=sessions[-1])
    report = build_report(
        ledger,
        prices,
        account_id=DEFAULT.account_id,
        schema_version=DEFAULT.schema_version,
        as_of=datetime.combine(sessions[-1], time(15, 0), tzinfo=CST),
    )
    nav = ledger.equity(prices)
    ret = (nav / DEFAULT.initial_cash - 1) * 100

    print(f"sessions      {len(sessions)}  (blocked {blocked})")
    print(f"fills         {len(ledger.fills)}")
    print(f"fees          {ledger.total_fees:.2f}")
    print(f"realized pnl  {ledger.realized_pnl:.2f}")
    print(f"NAV           {nav:.2f}  ({ret:+.2f}%)")
    print()
    print(report.to_json())
    return 0


if __name__ == "__main__":
    sys.exit(main())
