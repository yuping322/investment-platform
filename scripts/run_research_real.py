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

import pandas as pd

from research.real_data import akshare_backend as real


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


ADAPTERS: dict[str, Callable[[str, str], pd.DataFrame]] = {
    "01": real.stock_mean_reversion,
    "02": real.index_futures_basis,
    "03": real.convertible_bond,
    "04": real.quality_shareholder_return,
    "05": real.cross_asset_trend,
    "06": real.etf_trend_defense,
    "07": real.industry_regime,
    "08": real.fund_discount,
    "10": real.information_diffusion,
    "11": real.ah_relative_value,
}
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
REAL_RANGES = {
    "01": ("20240101", "20240331"),
    "02": ("20240101", "20240331"),
    "03": ("20240101", "20240331"),
    "04": ("20240101", "20240331"),
    "05": ("20240101", "20240331"),
    "06": ("20240101", "20240331"),
    "07": ("20240101", "20240331"),
    "08": ("20240101", "20240331"),
    "09": ("20260901", "20260907"),
    "10": ("20260901", "20260907"),
    "11": ("20250101", "20250930"),
    "12": ("20260301", "20260907"),
}
LIMITATIONS = {
    "01": "ST 标记按当前选定非ST universe 处理，未回溯历史 ST 状态。",
    "02": "使用 IF2403/IF2406 的真实重叠区间，不构造连续合约。",
    "03": "转股价值由真实正股收盘和当前可转股价计算，赎回状态按条款静态过滤。",
    "04": "财务报告字段采用报告日后90天保守可见假设，未使用公告逐条发布时间。",
    "05": "跨资产使用真实 ETF 价格作为可交易代理，乘数/保证金为研究配置。",
    "06": "使用真实 ETF 日线；动态成分和停牌状态尚未回溯。",
    "07": "行业指数价格来自同花顺接口，breadth 是指数自身滚动方向代理。",
    "08": "NAV 是沪深300指数按首日比例归一化的代理，不是历史 IOPV/申赎 NAV。",
    "09": "AKShare 当前只返回可用的短窗口 5 分钟行情，不足以做长期样本外结论。",
    "10": "公告使用 AKShare 当日公告汇总；公告强度由公告数量派生。",
    "11": "港股/汇率为真实历史行情；借券可得性和股息税是显式研究假设。",
    "12": "期权收盘价真实；历史 bid/ask 由收盘价加减1%构造，IV/Greeks 为模型反推，仍是MVP代理。",
}


def _prepare(label: str, start: str, end: str) -> pd.DataFrame:
    if label == "09":
        raw = real.intraday_seasonality()
    elif label == "12":
        raw = real.option_volatility()
    else:
        raw = ADAPTERS[label](start, end)
    module_name = {
        "01": "research.objective_01_stock_mean_reversion.data",
        "02": "research.objective_02_index_futures_basis.project",
        "03": "research.objective_03_convertible_bond_convexity.project",
        "04": "research.objective_04_quality_shareholder_return.data",
        "05": "research.objective_05_cross_asset_trend.project",
        "06": "research.objective_06_etf_trend_defense.data",
        "07": "research.objective_07_industry_regime.project",
        "08": "research.objective_08_fund_discount.project",
        "09": "research.objective_09_intraday_seasonality.project",
        "10": "research.objective_10_information_diffusion.data",
        "11": "research.objective_11_ah_relative_value.project",
        "12": "research.objective_12_option_volatility.project",
    }[label]
    return importlib.import_module(module_name).prepare_data(raw)


def _summary(result: pd.DataFrame) -> dict[str, Any]:
    net = result["net_return"]
    return {
        "rows": int(len(result)),
        "start": str(result.index.min()),
        "end": str(result.index.max()),
        "total_return": float(result["nav"].iloc[-1] - 1),
        "mean_cost": float(result["cost"].mean()),
        "finite": bool(result[["gross_return", "cost", "net_return", "nav"]].apply(pd.to_numeric).notna().all().all()),
        "net_observations": int(net.notna().sum()),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--objectives", default="01,02,03,04,05,06,07,08,09,10,11,12")
    parser.add_argument("--all", action="store_true", help="run all twelve objectives")
    parser.add_argument("--start", default="20240101")
    parser.add_argument("--end", default="20241231")
    args = parser.parse_args()
    labels = [f"{int(value):02d}" for value in args.objectives.split(",")] if not args.all else [f"{i:02d}" for i in range(1, 13)]
    report: dict[str, Any] = {"provider": "akshare", "results": {}}
    for label in labels:
        started = time.monotonic()
        start, end = REAL_RANGES[label] if args.all else (args.start, args.end)
        try:
            prepared = _prepare(label, start, end)
            result = RUNNERS[label](prepared)
            report["results"][label] = {"status": "passed_with_assumptions", "start": start, "end": end, "data_rows": int(len(prepared)), "summary": _summary(result), "limitations": LIMITATIONS[label], "elapsed_seconds": round(time.monotonic() - started, 2)}
        except Exception as exc:  # keep all twelve outcomes visible in one run
            report["results"][label] = {"status": "failed", "start": start, "end": end, "error": f"{type(exc).__name__}: {exc}", "elapsed_seconds": round(time.monotonic() - started, 2)}
    print(json.dumps(report, ensure_ascii=False, indent=2, default=str))
    return 0 if all(item["status"] == "passed_with_assumptions" for item in report["results"].values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
