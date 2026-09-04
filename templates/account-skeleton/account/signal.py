"""信号层。

⚠️ 这里的信号是**玩具**，不是 alpha。20 日动量是教科书例子，用来演示
数据怎么流过这一层，不代表它有效。复制骨架后请整个替换掉本文件。

真实仓库在这里放该账户的收益机制，并在 docs/ 里冻结它的章程
（经济假设、交易资产、频率、持有期、准入门槛、停止条件）。

时序动量与截面排序调用 quant-core（`quant_core.indicators` /
`quant_core.factors`），不重新实现——这正是 quant-core 存在的理由：
"20 日动量"和"截面排序"是确定型计算，两个团队独立实现只会得到同一个
答案，不需要账户自己再写一遍。见
investment-platform/docs/architecture/repo-conventions.md 第 2 节。
"""

from __future__ import annotations

from datetime import date

import pandas as pd
from quant_core.factors.cross_section import cross_rank
from quant_core.indicators.trend import momentum


def momentum_scores(
    panel: dict[str, list[tuple[date, float]]],
    *,
    lookback_sessions: int,
) -> dict[str, float]:
    """N 个 session 的动量得分，委托给 quant_core.indicators.trend.momentum。

    样本不足的标的直接不参与，不做填充——这是账户自己的资格判断，不是
    quant-core 的职责（quant-core 只负责给定数据后算出动量，不判断某支
    标的够不够格参与选股）。
    """
    scores: dict[str, float] = {}
    for symbol, series in panel.items():
        if len(series) < lookback_sessions + 1:
            continue
        dates, values = zip(*series, strict=True)
        close = pd.Series(values, index=list(dates))
        mom = momentum(close, window=lookback_sessions)
        latest = mom.iloc[-1]
        if pd.isna(latest) or close.iloc[-1 - lookback_sessions] <= 0:
            continue
        # 归一化成收益率，口径与旧实现一致：momentum / 起点价格
        scores[symbol] = float(latest / close.iloc[-1 - lookback_sessions])
    return scores


def cross_sectional_rank_scores(scores: dict[str, float]) -> dict[str, float]:
    """把原始动量得分转换成截面百分位排名，委托给
    quant_core.factors.cross_section.cross_rank。

    单日截面：cross_rank 要求一个 (date x symbol) 的宽面板，这里用只有
    一行的面板调用它，为的是让账户和 quant-core 之间的调用约定跟多日
    调用完全一致，不为"只有一天"另开一条路径。
    """
    if not scores:
        return {}
    panel = pd.DataFrame([scores])
    ranked = cross_rank(panel)
    return ranked.iloc[0].dropna().to_dict()
