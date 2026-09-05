"""流动性输入层：给 execute.py 的成本模型和可交易性判据准备 ADV、波动率、
新股在市时长。

ADV（近 N 日平均成交额）的窗口长度、以及"用哪个字段算成交额"是本仓库的
业务选择（见 config.py::Costs 的说明），但"给定 ADV 序列，截面分位怎么
排"用 quant_core.factors.cross_section.cross_rank——这一步是纯数学，
不该账户自己再写一遍排序逻辑。

daily_volatility 是给 quant_core.execution.cost.almgren_chriss_impact
用的窗口日收益标准差，用 quant_core.evaluation.performance.simple_returns
算收益率序列，标准差本身是 pandas 内置操作，没有对应的 quant-core 导出
函数（不是"确定型计算值得共享"的量级）。

新股在市时长用 quant_core.timeseries.pit.trading_days_since_first_seen
算——"距首次出现过了几个交易日"是纯计数，"够不够格买"（阈值定多少）
留给 execute.py 按 config.py::Rules.new_listing_cooldown_sessions 判断。
"""

from __future__ import annotations

from datetime import date

import pandas as pd
from quant_core.evaluation.performance import simple_returns
from quant_core.factors.cross_section import cross_rank
from quant_core.timeseries.pit import trading_days_since_first_seen


def compute_liquidity_inputs(
    close_panel: dict[str, list[tuple[date, float]]],
    amount_panel: dict[str, list[tuple[date, float]]],
    universe: list[str],
    *,
    adv_window: int,
    vol_window: int,
) -> tuple[dict[str, float], dict[str, float], dict[str, float]]:
    """给定只到决策时点为止可见的数据，算三样东西：

    - adv_absolute: 近 adv_window 日平均成交额（CNY），给
      almgren_chriss_impact 的 adv_20d 用。
    - adv_percentile: adv_absolute 在 universe 内的截面分位（0,1]，给
      tiered_slippage 的分档查表用。
    - daily_volatility: 近 vol_window 日收益标准差，给
      almgren_chriss_impact 的 daily_volatility 用。

    样本不足（成交额/收盘价历史不够一个窗口）的标的不出现在返回的字典
    里——调用方（execute.py）要自己决定样本不足时怎么办，这不是本函数
    的职责（一致的"资格判断留给调用方"原则，同 signal.py 的说明）。
    """
    adv_absolute: dict[str, float] = {}
    for symbol in universe:
        series = amount_panel.get(symbol, [])
        if len(series) < adv_window:
            continue
        recent = [v for _, v in series[-adv_window:]]
        adv_absolute[symbol] = sum(recent) / len(recent)

    adv_percentile: dict[str, float] = {}
    if adv_absolute:
        ranked = cross_rank(pd.DataFrame([adv_absolute])).iloc[0].dropna()
        adv_percentile = ranked.to_dict()

    daily_volatility: dict[str, float] = {}
    for symbol in universe:
        series = close_panel.get(symbol, [])
        if len(series) < vol_window + 1:
            continue
        dates, values = zip(*series, strict=True)
        close = pd.Series(values, index=list(dates))
        returns = simple_returns(close).dropna().tail(vol_window)
        if len(returns) < vol_window:
            continue
        daily_volatility[symbol] = float(returns.std())

    return adv_absolute, adv_percentile, daily_volatility


def compute_latest_tenure(bars_long: list[tuple[date, str]]) -> dict[str, int]:
    """给定只到决策时点为止可见的 (trade_date, symbol) 长表，算每个标的
    最新一条可见记录距其首次出现过了几个交易日。

    调用 quant_core.timeseries.pit.trading_days_since_first_seen 算全表
    的逐行 tenure，这里只是取每个标的最后一行——"最后一行"要按日期取
    （不能假设输入已按标的分组排序），所以用 groupby + idxmax。
    """
    if not bars_long:
        return {}
    dates = pd.Series([d for d, _ in bars_long])
    symbols = pd.Series([s for _, s in bars_long])
    tenure = trading_days_since_first_seen(dates, symbols)
    frame = pd.DataFrame({"date": dates, "symbol": symbols, "tenure": tenure})
    latest_idx = frame.groupby("symbol")["date"].idxmax()
    return frame.loc[latest_idx].set_index("symbol")["tenure"].to_dict()
