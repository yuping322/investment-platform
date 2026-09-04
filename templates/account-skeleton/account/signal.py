"""信号层。

⚠️ 这里的信号是**玩具**，不是 alpha。20 日动量是教科书例子，用来演示
数据怎么流过这一层，不代表它有效。复制骨架后请整个替换掉本文件。

真实仓库在这里放该账户的收益机制，并在 docs/ 里冻结它的章程
（经济假设、交易资产、频率、持有期、准入门槛、停止条件）。
"""

from __future__ import annotations

from datetime import date


def momentum_scores(
    panel: dict[str, list[tuple[date, float]]],
    *,
    lookback_sessions: int,
) -> dict[str, float]:
    """N 个 session 的累计收益。样本不足的标的直接不参与，不做填充。"""
    scores: dict[str, float] = {}
    for symbol, series in panel.items():
        if len(series) < lookback_sessions + 1:
            continue
        first = series[-(lookback_sessions + 1)][1]
        last = series[-1][1]
        if first <= 0:
            continue
        scores[symbol] = last / first - 1.0
    return scores
