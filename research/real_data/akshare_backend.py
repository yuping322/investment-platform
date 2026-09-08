"""Small, cached AKShare adapters for the twelve research contracts.

The adapters deliberately return the column contracts consumed by the existing
projects.  Provider-specific column names and retry behaviour stay here; the
strategy projects remain provider agnostic.
"""

from __future__ import annotations

import hashlib
import math
import time
from pathlib import Path
from typing import Any, Callable

import numpy as np
import pandas as pd


ROOT = Path(__file__).resolve().parents[2]
CACHE = ROOT / "data" / "real_cache"
DEFAULT_START = "20240101"
DEFAULT_END = "20241231"


def _ak() -> Any:
    try:
        import akshare as ak
    except ImportError as exc:  # pragma: no cover - exercised in install docs
        raise RuntimeError("请安装真实数据依赖: pip install -e '.[real-data]'") from exc
    return ak


def _cache_path(name: str, **kwargs: object) -> Path:
    key = name + repr(sorted(kwargs.items()))
    digest = hashlib.sha256(key.encode()).hexdigest()[:16]
    CACHE.mkdir(parents=True, exist_ok=True)
    return CACHE / f"{name}-{digest}.parquet"


def _cached(name: str, fn: Callable[[], pd.DataFrame], **kwargs: object) -> pd.DataFrame:
    path = _cache_path(name, **kwargs)
    if path.exists():
        return pd.read_parquet(path)
    last: Exception | None = None
    for attempt in range(3):
        try:
            frame = fn()
            if frame is None or frame.empty:
                raise ValueError(f"AKShare 返回空数据: {name}")
            frame.to_parquet(path, index=False)
            return frame
        except Exception as exc:  # provider endpoints are occasionally flaky
            last = exc
            if attempt < 2:
                time.sleep(1.0 + attempt)
    raise RuntimeError(f"AKShare 请求失败: {name}: {last}") from last


def _dates(frame: pd.DataFrame, column: str = "日期") -> pd.Series:
    return pd.to_datetime(frame[column]).dt.normalize()


def _known(dates: pd.Series, hour: int = 16) -> pd.Series:
    return dates.dt.tz_localize("Asia/Shanghai") + pd.Timedelta(hours=hour)


def _stock(symbol: str, start: str, end: str) -> pd.DataFrame:
    ak = _ak()
    start_ts = pd.Timestamp(start)
    end_ts = pd.Timestamp(end)

    def fetch_chunks() -> pd.DataFrame:
        chunks: list[pd.DataFrame] = []
        cursor = start_ts
        exchange_symbol = ("sh" if symbol.startswith(("5", "6", "9")) else "sz") + symbol
        while cursor <= end_ts:
            chunk_end = min(cursor + pd.Timedelta(days=9), end_ts)
            chunks.append(ak.stock_zh_a_daily(symbol=exchange_symbol, start_date=cursor.strftime("%Y%m%d"), end_date=chunk_end.strftime("%Y%m%d"), adjust=""))
            cursor = chunk_end + pd.Timedelta(days=1)
        frame = pd.concat(chunks, ignore_index=True).drop_duplicates()
        return frame.rename(columns={"date": "日期", "open": "开盘", "close": "收盘", "amount": "成交额", "turnover": "换手率"})

    return _cached(
        "stock-daily",
        fetch_chunks,
        symbol=symbol,
        start=start,
        end=end,
    )


def stock_mean_reversion(start: str = DEFAULT_START, end: str = DEFAULT_END) -> pd.DataFrame:
    symbols = ("000001", "000333", "000858", "600000", "600519", "601318")
    rows: list[pd.DataFrame] = []
    for symbol in symbols:
        raw = _stock(symbol, start, end)
        dates = _dates(raw)
        rows.append(pd.DataFrame({
            "trade_date": dates,
            "instrument_id": symbol,
            "open": pd.to_numeric(raw["开盘"]),
            "close": pd.to_numeric(raw["收盘"]),
            "amount": pd.to_numeric(raw["成交额"]),
            "turnover": pd.to_numeric(raw["换手率"], errors="coerce").fillna(0) / 100,
            "st": False,
            "known_at": _known(dates),
        }))
    return pd.concat(rows, ignore_index=True)


def _futures(symbol: str) -> pd.DataFrame:
    ak = _ak()
    return _cached("futures-daily", lambda: ak.futures_zh_daily_sina(symbol), symbol=symbol)


def index_futures_basis(start: str = DEFAULT_START, end: str = DEFAULT_END) -> pd.DataFrame:
    # IF2403 and IF2406 overlap in the first quarter of 2024 and expose real
    # contract prices and expiries without inventing a continuous far leg.
    specs = {"IF.NEAR": ("IF2403", pd.Timestamp("2024-03-15")), "IF.FAR": ("IF2406", pd.Timestamp("2024-06-21"))}
    frames: list[pd.DataFrame] = []
    for name, (contract, expiry) in specs.items():
        raw = _futures(contract)
        dates = pd.to_datetime(raw["date"]).dt.normalize()
        mask = dates.between(pd.to_datetime(start), pd.to_datetime(end))
        dates = dates.loc[mask]
        close = pd.to_numeric(raw.loc[mask, "close"])
        frames.append(pd.DataFrame({
            "trade_date": dates,
            "instrument_id": name,
            "close": close.to_numpy(),
            "days_to_expiry": (expiry - dates).dt.days.clip(lower=1).to_numpy(),
            "multiplier": 300,
            "margin_rate": 0.12,
            "known_at": _known(dates),
        }))
    return pd.concat(frames, ignore_index=True).dropna().sort_values(["trade_date", "instrument_id"])


def convertible_bond(start: str = DEFAULT_START, end: str = DEFAULT_END) -> pd.DataFrame:
    ak = _ak()
    bond_code = "110067"
    info = _cached("convertible-info", lambda: ak.bond_zh_cov_info(symbol=bond_code, indicator="基本信息"), symbol=bond_code)
    row = info.iloc[0]
    stock_code = str(row["CONVERT_STOCK_CODE"]).zfill(6)
    conversion_price = float(row["CONVERT_STOCK_PRICE"])
    raw = _cached("convertible-daily", lambda: ak.bond_zh_hs_cov_daily(symbol=f"sh{bond_code}"), symbol=bond_code)
    stock = _stock(stock_code, start, end)
    dates = pd.to_datetime(raw["date"]).dt.normalize()
    frame = pd.DataFrame({"trade_date": dates, "bond_close": pd.to_numeric(raw["close"]), "bond_open": pd.to_numeric(raw["open"])})
    stock_dates = _dates(stock)
    stock_close = pd.Series(pd.to_numeric(stock["收盘"]).to_numpy(), index=stock_dates)
    frame["stock_close"] = frame["trade_date"].map(stock_close)
    frame = frame.dropna()
    frame = frame[frame["trade_date"].between(pd.to_datetime(start), pd.to_datetime(end))]
    dates = frame["trade_date"]
    return pd.DataFrame({
        "trade_date": dates,
        "instrument_id": bond_code,
        "open": frame["bond_open"].to_numpy(),
        "close": frame["bond_close"].to_numpy(),
        "conversion_value": frame["stock_close"].to_numpy() / conversion_price * 100,
        "balance": float(row["ACTUAL_ISSUE_SCALE"] or 1.0),
        "callable": False,
        "known_at": _known(dates),
    })


def _financial_metrics(symbol: str) -> pd.DataFrame:
    ak = _ak()
    raw = _cached("financial-indicator", lambda: ak.stock_financial_analysis_indicator(symbol=symbol, start_year="2022"), symbol=symbol)
    dates = pd.to_datetime(raw["日期"])
    def number(column: str, default: float = 0.0) -> pd.Series:
        if column not in raw:
            return pd.Series(default, index=raw.index, dtype=float)
        return pd.to_numeric(raw[column], errors="coerce").fillna(default)
    # Reports are only made visible after a conservative 90-day lag because
    # this endpoint exposes report dates but not a reliable announcement time.
    return pd.DataFrame({
        "report_date": dates,
        "quality": number("净资产收益率(%)") / 100,
        "cash_conversion": number("经营现金净流量与净利润的比率(%)") / 100,
        "leverage": number("资产负债率(%)") / 100,
        "shareholder_return": number("股息发放率(%)") / 100,
        "known_at": dates + pd.Timedelta(days=90),
    })


def quality_shareholder_return(start: str = DEFAULT_START, end: str = DEFAULT_END) -> pd.DataFrame:
    symbols = ("000001", "000333", "000858", "600000", "600036", "600519", "601318", "601398")
    output: list[pd.DataFrame] = []
    for symbol in symbols:
        raw = _stock(symbol, start, end)
        dates = _dates(raw)
        metrics = _financial_metrics(symbol)
        daily = pd.DataFrame({"trade_date": dates, "open": pd.to_numeric(raw["开盘"]), "close": pd.to_numeric(raw["收盘"])})
        daily = daily.merge(metrics, how="cross")
        daily = daily[(daily["trade_date"] >= daily["known_at"]) & daily["trade_date"].between(pd.to_datetime(start), pd.to_datetime(end))]
        if daily.empty:
            continue
        daily = daily.sort_values(["trade_date", "known_at"]).drop_duplicates("trade_date", keep="last")
        daily["instrument_id"] = symbol
        daily["announcement_at"] = daily["known_at"] - pd.Timedelta(days=90)
        daily["known_at"] = _known(daily["trade_date"])
        output.append(daily[["trade_date", "instrument_id", "open", "close", "quality", "cash_conversion", "leverage", "shareholder_return", "announcement_at", "known_at"]])
    if not output:
        raise RuntimeError("没有取得可用的财务指标历史数据")
    return pd.concat(output, ignore_index=True)


ETF_CODES = ("510300", "510500", "159915", "512100", "512880", "518880")


def _etf(code: str) -> pd.DataFrame:
    ak = _ak()
    exchange = "sh" if code.startswith("5") else "sz"
    return _cached("etf-daily", lambda: ak.fund_etf_hist_sina(symbol=f"{exchange}{code}"), symbol=code)


def _fund_nav_history(code: str, start: str, end: str) -> pd.DataFrame:
    """Read historical ETF NAV/申赎 status from Eastmoney's public endpoint.

    AKShare's wrapper currently assumes a fixed response width; the upstream
    endpoint has added fields, so parsing it here keeps the adapter robust while
    retaining the provider's actual historical NAV and status fields.
    """
    import requests

    def fetch() -> pd.DataFrame:
        base = "https://api.fund.eastmoney.com/f10/lsjz"
        headers = {"User-Agent": "Mozilla/5.0", "Referer": f"https://fundf10.eastmoney.com/jjjz_{code}.html"}
        params: dict[str, str | int] = {"fundCode": code, "pageIndex": 1, "pageSize": 100, "startDate": f"{start[:4]}-{start[4:6]}-{start[6:]}", "endDate": f"{end[:4]}-{end[4:6]}-{end[6:]}", "_": int(time.time() * 1000)}
        first = requests.get(base, params=params, headers=headers, timeout=30).json()
        total = int(first.get("TotalCount") or 0)
        page_size = int(first.get("PageSize") or 20)
        pages = max(1, math.ceil(total / page_size))
        rows: list[dict[str, object]] = []
        for page in range(1, pages + 1):
            params["pageIndex"] = page
            payload = first if page == 1 else requests.get(base, params=params, headers=headers, timeout=30).json()
            rows.extend(payload.get("Data", {}).get("LSJZList", []))
        frame = pd.DataFrame(rows)
        if frame.empty:
            raise ValueError(f"基金 {code} 没有历史 NAV")
        return pd.DataFrame({
            "nav_date": pd.to_datetime(frame["FSRQ"]).dt.normalize(),
            "nav": pd.to_numeric(frame["DWJZ"], errors="coerce"),
            "subscription_status": frame.get("SGZT", "").astype(str),
            "redemption_status": frame.get("SHZT", "").astype(str),
        }).dropna(subset=["nav"]).drop_duplicates("nav_date")

    return _cached("fund-nav", fetch, code=code, start=start, end=end)


def etf_panel(start: str = DEFAULT_START, end: str = DEFAULT_END) -> pd.DataFrame:
    output: list[pd.DataFrame] = []
    for code in ETF_CODES:
        raw = _etf(code)
        dates = pd.to_datetime(raw["date"]).dt.normalize()
        mask = dates.between(pd.to_datetime(start), pd.to_datetime(end))
        dates = dates.loc[mask]
        output.append(pd.DataFrame({
            "trade_date": dates,
            "instrument_id": code,
            "open": pd.to_numeric(raw.loc[mask, "open"]),
            "close": pd.to_numeric(raw.loc[mask, "close"]),
            "amount": pd.to_numeric(raw.loc[mask, "amount"]),
            "known_at": _known(dates),
        }))
    return pd.concat(output, ignore_index=True).dropna()


def cross_asset_trend(start: str = DEFAULT_START, end: str = DEFAULT_END) -> pd.DataFrame:
    frame = etf_panel(start, end).rename(columns={"instrument_id": "raw_id"})
    mapping = dict(zip(ETF_CODES, ("EQ.CN", "EQ.SMALL", "EQ.GROWTH", "BANK.CN", "COMMODITY.GOLD", "BOND.GOV")))
    frame["instrument_id"] = frame["raw_id"].map(mapping)
    frame["multiplier"] = 1.0
    frame["margin_rate"] = 1.0
    frame["category"] = frame["instrument_id"].map({"BOND.GOV": "rates"}).fillna("risk")
    return frame.drop(columns="raw_id")


def etf_trend_defense(start: str = DEFAULT_START, end: str = DEFAULT_END) -> pd.DataFrame:
    return etf_panel(start, end)


INDUSTRIES = {"银行": "IND.BANK", "半导体": "IND.SEMI", "证券": "IND.BROKER", "光伏设备": "IND.NEWENERGY"}


def industry_regime(start: str = DEFAULT_START, end: str = DEFAULT_END) -> pd.DataFrame:
    ak = _ak()
    output: list[pd.DataFrame] = []
    for name, instrument in INDUSTRIES.items():
        raw = _cached("industry-daily-ths", lambda name=name: ak.stock_board_industry_index_ths(symbol=name, start_date=start, end_date=end), symbol=name, start=start, end=end)  # type: ignore[misc]
        dates = _dates(raw)
        close = pd.to_numeric(raw["收盘价"])
        breadth = (close.pct_change().rolling(5, min_periods=1).mean() > 0).astype(float)
        output.append(pd.DataFrame({"trade_date": dates, "instrument_id": instrument, "open": pd.to_numeric(raw["开盘价"]), "close": close, "breadth": breadth, "known_at": _known(dates)}))
    return pd.concat(output, ignore_index=True).dropna()


def fund_discount(start: str = DEFAULT_START, end: str = DEFAULT_END) -> pd.DataFrame:
    # Both legs are real: exchange close and historical ETF unit NAV.  NAV is
    # shifted to the next trading day because the source publishes it after the
    # NAV date's close.
    etf = _etf("510300")
    dates = pd.to_datetime(etf["date"]).dt.normalize()
    etf = etf.assign(trade_date=dates).set_index("trade_date")
    nav = _fund_nav_history("510300", start, end)
    nav["trade_date"] = nav["nav_date"].shift(-1)
    frame = etf.reset_index().merge(nav, on="trade_date", how="inner")
    frame = frame[frame["trade_date"].between(pd.to_datetime(start), pd.to_datetime(end))].dropna(subset=["open", "close", "nav"])
    trade_dates = pd.Series(frame["trade_date"].to_numpy())
    available = ~frame["redemption_status"].str.contains("暂停|关闭", na=False)
    return pd.DataFrame({"trade_date": trade_dates, "open": frame["open"].to_numpy(), "close": frame["close"].to_numpy(), "nav": frame["nav"].to_numpy(), "nav_known_at": _known(trade_dates, hour=8).to_numpy(), "redemption_available": available.to_numpy()})


def intraday_seasonality() -> pd.DataFrame:
    ak = _ak()
    raw = _cached("intraday", lambda: ak.stock_zh_a_minute(symbol="sz000001", period="5", adjust=""), symbol="sz000001", period="5")
    timestamps = pd.to_datetime(raw["day"]).dt.tz_localize("Asia/Shanghai")
    close = pd.to_numeric(raw["close"])
    frame = pd.DataFrame({"timestamp": timestamps, "open": pd.to_numeric(raw["open"]), "close": close, "amount": pd.to_numeric(raw["volume"]) * close})
    frame["session"] = frame["timestamp"].dt.normalize()
    frame["bar"] = frame.groupby("session").cumcount()
    return frame[["session", "timestamp", "bar", "open", "close", "amount"]]


def information_diffusion(start: str = "20260901", end: str = "20260907") -> pd.DataFrame:
    ak = _ak()
    symbols = ("000001", "000333", "000858", "600000", "600519", "601318")
    rows: list[pd.DataFrame] = []
    event_days = pd.date_range(start, end, freq="B")
    notices: dict[pd.Timestamp, pd.DataFrame] = {}
    for day in event_days:
        notices[day.normalize()] = _cached("notices", lambda day=day: ak.stock_notice_report(symbol="全部", date=day.strftime("%Y%m%d")), date=day.strftime("%Y%m%d") )  # type: ignore[misc]
    for symbol in symbols:
        raw = _stock(symbol, start, end)
        dates = _dates(raw)
        event = []
        strength = []
        for day in dates:
            notice = notices.get(day, pd.DataFrame())
            if notice.empty:
                event.append(False)
                strength.append(0.0)
                continue
            selected = notice[notice["代码"].astype(str).str.zfill(6) == symbol]
            event.append(not selected.empty)
            strength.append(float(np.log1p(len(selected)) / 5))
        rows.append(pd.DataFrame({"trade_date": dates, "instrument_id": symbol, "open": pd.to_numeric(raw["开盘"]), "close": pd.to_numeric(raw["收盘"]), "event_available": event, "event_strength": strength, "known_at": _known(dates)}))
    return pd.concat(rows, ignore_index=True)


def ah_relative_value(start: str = "20250101", end: str = "20251231") -> pd.DataFrame:
    ak = _ak()
    pairs = {"AH.00": ("600036", "03968"), "AH.01": ("601318", "02318"), "AH.02": ("601398", "01398")}
    fx = _cached("hkd-cny", lambda: ak.forex_hist_em("HKDCNH"), symbol="HKDCNH")
    fx_dates = pd.to_datetime(fx["日期"]).dt.normalize()
    fx_series = pd.Series(pd.to_numeric(fx["最新价"]).to_numpy(), index=fx_dates)
    output: list[pd.DataFrame] = []
    for pair, (a_code, h_code) in pairs.items():
        a = _stock(a_code, start, end)
        h = _cached("hk-daily", lambda h_code=h_code: ak.stock_hk_daily(symbol=h_code), symbol=h_code)  # type: ignore[misc]
        a_dates = _dates(a)
        h_dates = pd.to_datetime(h["date"]).dt.normalize()
        h_close = pd.to_numeric(h["close"])
        h_series = pd.Series(h_close.to_numpy(), index=h_dates)
        joined = pd.DataFrame({"trade_date": a_dates, "a_price": pd.to_numeric(a["收盘"]).to_numpy()})
        joined["h_price"] = joined["trade_date"].map(h_series)
        joined["fx"] = joined["trade_date"].map(fx_series)
        joined = joined.dropna()
        joined = joined[joined["trade_date"].between(pd.to_datetime(start), pd.to_datetime(end))]
        joined["pair"] = pair
        joined["dividend_tax"] = 0.1
        joined["borrow_available"] = True
        joined["known_at"] = _known(joined["trade_date"])
        output.append(joined)
    return pd.concat(output, ignore_index=True)


def _norm_cdf(value: float) -> float:
    return 0.5 * (1.0 + math.erf(value / math.sqrt(2.0)))


def _implied_vol(price: float, spot: float, strike: float, years: float, rate: float = 0.02) -> float:
    if min(price, spot, strike, years) <= 0:
        return float("nan")
    sigma = 0.3
    for _ in range(40):
        d1 = (math.log(spot / strike) + (rate + sigma * sigma / 2) * years) / (sigma * math.sqrt(years))
        d2 = d1 - sigma * math.sqrt(years)
        value = spot * _norm_cdf(d1) - strike * math.exp(-rate * years) * _norm_cdf(d2)
        vega = spot * math.sqrt(years) * math.exp(-d1 * d1 / 2) / math.sqrt(2 * math.pi)
        if vega < 1e-8:
            break
        sigma = max(0.01, min(3.0, sigma - (value - price) / vega))
    return sigma


def option_volatility() -> pd.DataFrame:
    ak = _ak()
    option_id = "io2609C3900"
    raw = _cached("option-daily", lambda: ak.option_cffex_hs300_daily_sina(option_id), symbol=option_id)
    underlying = _cached("index-daily", lambda: ak.stock_zh_index_daily(symbol="sh000300"), symbol="sh000300")
    dates = pd.to_datetime(raw["date"]).dt.normalize()
    spot = pd.Series(pd.to_numeric(underlying["close"]).to_numpy(), index=pd.to_datetime(underlying["date"]).dt.normalize())
    frame = pd.DataFrame({"trade_date": dates, "close": pd.to_numeric(raw["close"]), "open": pd.to_numeric(raw["open"]), "spot": dates.map(spot)})
    frame = frame.dropna()
    expiry = pd.Timestamp("2026-09-18")
    years = ((expiry - frame["trade_date"]).dt.days / 365).clip(lower=1 / 365)
    frame["implied_vol"] = [_implied_vol(float(p), float(s), 3900.0, float(y)) for p, s, y in zip(frame["close"], frame["spot"], years)]
    frame["realized_vol"] = frame["spot"].pct_change().rolling(20).std() * math.sqrt(252)
    frame["realized_vol"] = frame["realized_vol"].bfill()
    d1 = (np.log(frame["spot"] / 3900.0) + (0.02 + frame["implied_vol"] ** 2 / 2) * years) / (frame["implied_vol"] * np.sqrt(years))
    frame["delta"] = d1.map(_norm_cdf)
    frame["gamma"] = np.exp(-d1**2 / 2) / (frame["spot"] * frame["implied_vol"] * np.sqrt(years) * math.sqrt(2 * math.pi))
    frame["vega"] = frame["spot"] * np.sqrt(years) * np.exp(-d1**2 / 2) / math.sqrt(2 * math.pi)
    frame["margin"] = frame["close"].abs().clip(lower=0.01)
    frame["bid"] = frame["close"] * 0.99
    frame["ask"] = frame["close"] * 1.01
    frame["option_id"] = option_id
    frame["known_at"] = _known(frame["trade_date"])
    return frame[["trade_date", "option_id", "implied_vol", "realized_vol", "delta", "gamma", "vega", "margin", "bid", "ask", "known_at"]]
