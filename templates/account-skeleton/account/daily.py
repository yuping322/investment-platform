"""每日流程：把各层串成一天。

fail-closed：任何一步不满足前置条件就不交易，而不是"尽量做一点"。
静默降级比停下来危险得多——它会产生看起来正常的错误结果。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal

from account.config import AccountConfig
from account.data import Bar, amount_panel, close_panel, latest_bars, visible_bars
from account.execute import plan_fills
from account.ledger import Ledger, apply_fill, check_conservation
from account.liquidity import compute_latest_tenure, compute_liquidity_inputs
from account.signal import cross_sectional_rank_scores, momentum_scores
from account.target import top_n_equal_weight


@dataclass(frozen=True)
class DayResult:
    trade_date: date
    ledger: Ledger
    blocked_reason: str | None
    n_fills: int


def run_one_day(
    ledger: Ledger,
    all_bars: list[Bar],
    *,
    trade_date: date,
    decision_at: datetime,
    sessions: list[date],
    config: AccountConfig,
) -> DayResult:
    # 约定 2：先截断到决策时点可见的数据，后续一切从 visible 出发
    visible = visible_bars(all_bars, decision_at)
    if not visible:
        return DayResult(trade_date, ledger, "无可见数据", 0)

    panel = close_panel(visible)
    scores = momentum_scores(panel, lookback_sessions=config.lookback_sessions)
    if not scores:
        return DayResult(trade_date, ledger, "样本不足", 0)

    ranked = cross_sectional_rank_scores(scores)
    # 0.5 = 截面中位数以上，是 config.top_n 之外唯一的选股参数，
    # 写在这里而不是藏进 target.py 的默认值——见 target.py 的说明。
    targets = top_n_equal_weight(ranked, top_n=config.top_n, min_score=0.5)

    # 理想化 MOC 模型：09:00 用前日数据生成目标，当日收盘 bar 决定成交价和
    # 涨跌停状态，收盘后统一入账。它不参与信号计算。真实账户必须补充订单类型、
    # fill_at、部分成交和拒单语义，不能把这里误读成开盘成交。
    today = {b.symbol: b for b in all_bars if b.trade_date == trade_date}
    if not today:
        return DayResult(trade_date, ledger, "当日无行情", 0)

    # 流动性输入（ADV 分位、ADV 绝对值、波动率）同样只用 visible 算出来——
    # 跟信号一样，成本模型也不能偷看决策时点之后才发布的数据。
    amounts = amount_panel(visible)
    adv_absolute, adv_percentile, daily_volatility = compute_liquidity_inputs(
        panel,
        amounts,
        list(panel.keys()),
        adv_window=config.costs.adv_window,
        vol_window=config.costs.vol_window,
    )
    tenure_sessions = compute_latest_tenure([(b.trade_date, b.symbol) for b in visible])

    fills = plan_fills(
        ledger,
        targets,
        today,
        trade_date=trade_date,
        sessions=sessions,
        costs=config.costs,
        rules=config.rules,
        adv_absolute=adv_absolute,
        adv_percentile=adv_percentile,
        daily_volatility=daily_volatility,
        tenure_sessions=tenure_sessions,
    )
    for fill in fills:
        ledger = apply_fill(ledger, fill, cash_precision=config.rules.cash_precision)

    check_conservation(ledger, cash_precision=config.rules.cash_precision)
    return DayResult(trade_date, ledger, None, len(fills))


def latest_prices(all_bars: list[Bar], *, upto: date) -> dict[str, Decimal]:
    bars = latest_bars([b for b in all_bars if b.trade_date <= upto])
    return {symbol: Decimal(str(bar.close)) for symbol, bar in bars.items()}
