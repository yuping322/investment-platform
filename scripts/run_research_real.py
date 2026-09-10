"""Run the twelve research projects against cached real-market data.

Examples::

    set -a; source /path/to/analysis_v2/.env; set +a
    python scripts/run_research_real.py --objectives 01,06,11
    python scripts/run_research_real.py --all --start 20240101 --end 20241231

The script never prints credentials.  AKShare is the default provider because
it does not require a token; Tushare remains an optional provider for future
adapters and is read only from ``TUSHARE_TOKEN``/``ANALYSIS_TUSHARE_TOKEN``.
"""

from __future__ import annotations

import argparse
import importlib
import json
import time
from collections.abc import Callable
from typing import Any

import numpy as np
import pandas as pd

from research.real_data.quality import describe_real_data
from research.real_data.runner import REAL_RANGES, load_objective_data

Runner = Callable[[pd.DataFrame], pd.DataFrame]


def _run_01(data: pd.DataFrame) -> pd.DataFrame:
    from research.objective_01_stock_mean_reversion.backtest import run_backtest
    from research.objective_01_stock_mean_reversion.strategy import generate_targets

    return run_backtest(data, generate_targets(data))


def _run_02(data: pd.DataFrame) -> pd.DataFrame:
    module = importlib.import_module("research.objective_02_index_futures_basis.project")
    return module.run_backtest(data, module.generate_targets(data))


def _run_03(data: pd.DataFrame) -> pd.DataFrame:
    module = importlib.import_module("research.objective_03_convertible_bond_convexity.project")
    return module.run_backtest(data, module.generate_targets(data))


def _run_04(data: pd.DataFrame) -> pd.DataFrame:
    from research.objective_04_quality_shareholder_return.backtest import run_backtest
    from research.objective_04_quality_shareholder_return.strategy import generate_targets

    return run_backtest(data, generate_targets(data))


def _run_05(data: pd.DataFrame) -> pd.DataFrame:
    module = importlib.import_module("research.objective_05_cross_asset_trend.project")
    return module.run_backtest(data, module.generate_targets(data))


def _run_06(data: pd.DataFrame) -> pd.DataFrame:
    from research.objective_06_etf_trend_defense.backtest import run_backtest
    from research.objective_06_etf_trend_defense.strategy import generate_targets

    return run_backtest(data, generate_targets(data))


def _run_07(data: pd.DataFrame) -> pd.DataFrame:
    module = importlib.import_module("research.objective_07_industry_regime.project")
    return module.run_backtest(data, module.generate_targets(data))


def _run_08(data: pd.DataFrame) -> pd.DataFrame:
    module = importlib.import_module("research.objective_08_fund_discount.project")
    return module.run_backtest(data, module.generate_targets(data))


def _run_09(data: pd.DataFrame) -> pd.DataFrame:
    module = importlib.import_module("research.objective_09_intraday_seasonality.project")
    return module.run_backtest(data, module.generate_targets(data))


def _run_10(data: pd.DataFrame) -> pd.DataFrame:
    from research.objective_10_information_diffusion.backtest import run_backtest
    from research.objective_10_information_diffusion.strategy import generate_targets

    return run_backtest(data, generate_targets(data))


def _run_11(data: pd.DataFrame) -> pd.DataFrame:
    module = importlib.import_module("research.objective_11_ah_relative_value.project")
    return module.run_backtest(data, module.generate_targets(data))


def _run_12(data: pd.DataFrame) -> pd.DataFrame:
    module = importlib.import_module("research.objective_12_option_volatility.project")
    return module.run_backtest(data, module.generate_targets(data))


RUNNERS: dict[str, Runner] = {
    "01": _run_01,
    "02": _run_02,
    "03": _run_03,
    "04": _run_04,
    "05": _run_05,
    "06": _run_06,
    "07": _run_07,
    "08": _run_08,
    "09": _run_09,
    "10": _run_10,
    "11": _run_11,
    "12": _run_12,
}
LIMITATIONS = {
    "01": "按真实上市/退市状态和成交额构造逐日研究池；仍是确定性抽样，不代表全市场容量组合。",
    "02": "逐日发现真实在市 IF 近月/次近月并使用结算价；尚未建保证金和完整换月执行。",
    "03": "逐日动态转债池使用真实价格、转股价值、期限和赎回公告；条款版本链仍不完整。",
    "04": "使用真实财务公告日期；来源只有日期没有日内时刻，保守延迟至次日08:00。",
    "05": "按历史上交所份额快照动态选择 ETF，仅做多；ETF 仍是跨资产期货的代理表达。",
    "06": "按历史份额快照构建动态 ETF 池；尚未模拟所有停牌和申赎异常执行。",
    "07": "涨跌家数来自真实申万成分股日线；源缺历史剔除日，仍有成分幸存者偏差。",
    "08": "动态选择当时份额最大的 ETF 并使用真实历史 NAV；尚无历史 IOPV 和申赎结算链。",
    "09": "按前一日成交额动态选股；分钟接口只覆盖近期窗口，不足以做长期样本外结论。",
    "10": "动态股票池和公告标题真实；源缺精确公告时刻，统一延迟到下一股票交易日。",
    "11": "真实 A/H 公司行为、双市场日历和换汇价差已入账；未模拟额度、税务和资金结算。",
    "12": "完整 IO 结算链、元数据和中债国债曲线已接入；公共源没有历史可执行 bid/ask。",
}
STRICT_BLOCKERS = {
    "01": "缺少全市场历史流通市值、ST/停牌/涨跌停等完整逐日准入快照。",
    "02": "缺少结算价逐日盯市、保证金变化和换月执行。",
    "03": "缺少完整条款版本、余额变化及下修/回售事件链。",
    "04": "缺少逐公告精确时间和全市场无幸存者偏差财务快照。",
    "05": "ETF 表达不能替代期货版本的保证金与连续合约验证。",
    "06": "缺少完整历史产品退市、停牌和申赎异常执行状态。",
    "07": "缺少申万成分历史剔除日期，不能消除成分幸存者偏差。",
    "08": "尚未模拟申赎冻结、到账、失败和真实 IOPV 执行路径。",
    "09": "分钟样本不足完整历史和多重检验要求。",
    "10": "公告接口缺少逐条可得时间和公告去重审计字段。",
    "11": "缺少跨境额度、税率、资金到账和换汇结算状态。",
    "12": "缺少历史 bid/ask，以及合约调整、行权结算和 Delta 对冲执行链。",
}


def _prepare(
    label: str, start: str, end: str, *, refresh: bool, cache_ttl_hours: float
) -> pd.DataFrame:
    return load_objective_data(
        label, start, end, refresh=refresh, cache_ttl_hours=cache_ttl_hours
    )


def _summary(result: pd.DataFrame) -> dict[str, Any]:
    required = ["gross_return", "cost", "net_return", "nav"]
    if result.empty or not set(required).issubset(result.columns):
        raise ValueError("backtest returned no complete result rows")
    numeric = result[required].apply(pd.to_numeric, errors="coerce")
    finite = bool(np.isfinite(numeric.to_numpy(dtype=float)).all())
    if not finite:
        raise ValueError("backtest produced non-finite return or NAV values")
    net = result["net_return"]
    return {
        "rows": len(result),
        "start": str(result.index.min()),
        "end": str(result.index.max()),
        "total_return": float(result["nav"].iloc[-1] - 1),
        "mean_cost": float(result["cost"].mean()),
        "finite": finite,
        "net_observations": int(net.notna().sum()),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--objectives", default="01,02,03,04,05,06,07,08,09,10,11,12")
    parser.add_argument("--all", action="store_true", help="run all twelve objectives")
    parser.add_argument("--start", default="20240101")
    parser.add_argument("--end", default="20241231")
    parser.add_argument("--refresh", action="store_true", help="ignore cache and fetch again")
    parser.add_argument("--cache-ttl-hours", type=float, default=24.0)
    parser.add_argument(
        "--strict-production", action="store_true", help="对全部项目的生产级缺口 fail-closed"
    )
    args = parser.parse_args()
    labels = (
        [f"{int(value):02d}" for value in args.objectives.split(",")]
        if not args.all
        else [f"{i:02d}" for i in range(1, 13)]
    )
    report: dict[str, Any] = {"provider": "akshare", "results": {}}
    for label in labels:
        started = time.monotonic()
        start, end = REAL_RANGES[label] if args.all else (args.start, args.end)
        try:
            prepared = _prepare(
                label,
                start,
                end,
                refresh=args.refresh,
                cache_ttl_hours=args.cache_ttl_hours,
            )
            result = RUNNERS[label](prepared)
            status = (
                "blocked_production_requirements" if args.strict_production else "passed_real_data"
            )
            item: dict[str, Any] = {
                "status": status,
                "start": start,
                "end": end,
                "data_rows": len(prepared),
                "summary": _summary(result),
                "data_evidence": describe_real_data(prepared),
                "limitations": LIMITATIONS[label],
                "elapsed_seconds": round(time.monotonic() - started, 2),
            }
            if status == "blocked_production_requirements":
                item["blocker"] = STRICT_BLOCKERS[label]
            report["results"][label] = item
        except Exception as exc:  # noqa: BLE001 - batch report must retain every outcome
            report["results"][label] = {
                "status": "failed",
                "start": start,
                "end": end,
                "error": f"{type(exc).__name__}: {exc}",
                "elapsed_seconds": round(time.monotonic() - started, 2),
            }
    print(json.dumps(report, ensure_ascii=False, indent=2, default=str))
    return (
        0 if all(item["status"] == "passed_real_data" for item in report["results"].values()) else 1
    )


if __name__ == "__main__":
    raise SystemExit(main())
