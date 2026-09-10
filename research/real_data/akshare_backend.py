"""Small, cached AKShare adapters for the twelve research contracts.

The adapters deliberately return the column contracts consumed by the existing
projects.  Provider-specific column names and retry behaviour stay here; the
strategy projects remain provider agnostic.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
CACHE = ROOT / "data" / "real_cache"
DEFAULT_START = "20240101"
DEFAULT_END = "20241231"
CACHE_SCHEMA_VERSION = 1


@dataclass(frozen=True)
class CacheSettings:
    """Per-run cache policy; ContextVar keeps concurrent research runs isolated."""

    refresh: bool = False
    ttl: timedelta = timedelta(hours=24)


_CACHE_SETTINGS: ContextVar[CacheSettings | None] = ContextVar(
    "real_data_cache_settings", default=None
)


@contextmanager
def cache_settings(*, refresh: bool = False, ttl_hours: float = 24.0) -> Iterator[None]:
    if ttl_hours < 0:
        raise ValueError("cache TTL must be non-negative")
    token = _CACHE_SETTINGS.set(
        CacheSettings(refresh=refresh, ttl=timedelta(hours=ttl_hours))
    )
    try:
        yield
    finally:
        _CACHE_SETTINGS.reset(token)


def _with_provenance(
    frame: pd.DataFrame,
    *,
    objective: str,
    datasets: tuple[str, ...],
    observed: tuple[str, ...],
    derived: tuple[str, ...] = (),
    nullable_observed: tuple[str, ...] = (),
    policies: tuple[str, ...] = (),
) -> pd.DataFrame:
    """Attach auditable source metadata without pretending derived values are quotes."""
    frame.attrs["real_data"] = {
        "mode": "real",
        "provider": "AKShare",
        "objective": objective,
        "datasets": list(datasets),
        "observed_fields": list(observed),
        "derived_fields": list(derived),
        "nullable_observed_fields": list(nullable_observed),
        "availability_policies": list(policies),
    }
    return frame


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


def _cache_metadata_path(path: Path) -> Path:
    return path.with_suffix(".json")


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _validate_frame(
    frame: object,
    *,
    name: str,
    required_columns: tuple[str, ...],
    allow_empty: bool = False,
) -> pd.DataFrame:
    if not isinstance(frame, pd.DataFrame):
        raise TypeError(f"{name} did not return a DataFrame")
    if not frame.columns.is_unique:
        raise ValueError(f"provider returned duplicate columns: {name}")
    missing = set(required_columns).difference(frame.columns)
    if missing:
        raise ValueError(f"provider schema drift for {name}; missing columns: {sorted(missing)}")
    if frame.empty and not allow_empty:
        raise ValueError(f"provider returned empty data: {name}")
    return frame


def _read_valid_cache(
    path: Path,
    *,
    name: str,
    required_columns: tuple[str, ...],
    settings: CacheSettings,
    allow_empty: bool = False,
) -> pd.DataFrame | None:
    metadata_path = _cache_metadata_path(path)
    if settings.refresh or not path.exists() or not metadata_path.exists():
        return None
    try:
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        if metadata.get("schema_version") != CACHE_SCHEMA_VERSION:
            return None
        fetched_at = datetime.fromisoformat(str(metadata["fetched_at"]))
        if fetched_at.tzinfo is None:
            return None
        if datetime.now(UTC) - fetched_at.astimezone(UTC) > settings.ttl:
            return None
        if _file_sha256(path) != metadata.get("sha256"):
            raise ValueError(f"cache checksum mismatch: {path.name}")
        frame = _validate_frame(
            pd.read_parquet(path),
            name=name,
            required_columns=required_columns,
            allow_empty=allow_empty,
        )
        if len(frame) != metadata.get("rows") or list(frame.columns) != metadata.get("columns"):
            raise ValueError(f"cache metadata mismatch: {path.name}")
        frame.attrs["cache"] = {**metadata, "cache_hit": True, "path": str(path)}
        return frame
    except (OSError, KeyError, TypeError, json.JSONDecodeError) as exc:
        raise ValueError(f"invalid cache metadata for {path.name}: {exc}") from exc


def _write_cache(path: Path, frame: pd.DataFrame, *, name: str, kwargs: dict[str, object]) -> None:
    fetched_at = datetime.now(UTC)
    temp_path = path.with_suffix(f".{os.getpid()}.tmp.parquet")
    temp_metadata = _cache_metadata_path(path).with_suffix(f".{os.getpid()}.tmp.json")
    try:
        frame.to_parquet(temp_path, index=False)
        metadata = {
            "schema_version": CACHE_SCHEMA_VERSION,
            "dataset": name,
            "request": {key: str(value) for key, value in sorted(kwargs.items())},
            "fetched_at": fetched_at.isoformat(),
            "rows": len(frame),
            "columns": list(frame.columns),
            "sha256": _file_sha256(temp_path),
        }
        temp_metadata.write_text(
            json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        os.replace(temp_path, path)
        os.replace(temp_metadata, _cache_metadata_path(path))
    finally:
        temp_path.unlink(missing_ok=True)
        temp_metadata.unlink(missing_ok=True)


def _cached(
    name: str,
    fn: Callable[[], Any],
    *,
    required_columns: tuple[str, ...] = (),
    allow_empty: bool = False,
    **kwargs: object,
) -> pd.DataFrame:
    path = _cache_path(name, **kwargs)
    settings = _CACHE_SETTINGS.get() or CacheSettings()
    cached = _read_valid_cache(
        path,
        name=name,
        required_columns=required_columns,
        settings=settings,
        allow_empty=allow_empty,
    )
    if cached is not None:
        return cached
    last: Exception | None = None
    for attempt in range(3):
        try:
            frame = _validate_frame(
                fn(),
                name=name,
                required_columns=required_columns,
                allow_empty=allow_empty,
            )
            _write_cache(path, frame, name=name, kwargs=kwargs)
            metadata = json.loads(_cache_metadata_path(path).read_text(encoding="utf-8"))
            frame.attrs["cache"] = {**metadata, "cache_hit": False, "path": str(path)}
            return frame
        except Exception as exc:  # noqa: BLE001 - provider raises inconsistent exception types
            last = exc
            if attempt < 2:
                time.sleep(1.0 + attempt)
    raise RuntimeError(f"AKShare 请求失败: {name}: {last}") from last


def _dates(frame: pd.DataFrame, column: str = "日期") -> pd.Series:
    return pd.to_datetime(frame[column]).dt.normalize()


def _known(dates: pd.Series, hour: int = 16) -> pd.Series:
    return dates.dt.tz_localize("Asia/Shanghai") + pd.Timedelta(hours=hour)


def _cn_id(code: str) -> str:
    exchange = "SH" if code.startswith(("5", "6", "9")) else "SZ"
    return f"{code}.{exchange}"


def _stock(symbol: str, start: str, end: str) -> pd.DataFrame:
    ak = _ak()

    def fetch_range() -> pd.DataFrame:
        exchange_symbol = ("sh" if symbol.startswith(("5", "6", "9")) else "sz") + symbol
        frame = ak.stock_zh_a_daily(
            symbol=exchange_symbol,
            start_date=start,
            end_date=end,
            adjust="",
        )
        return frame.rename(
            columns={
                "date": "日期",
                "open": "开盘",
                "close": "收盘",
                "amount": "成交额",
                "turnover": "换手率",
            }
        )

    return _cached(
        "stock-daily",
        fetch_range,
        required_columns=("日期", "开盘", "收盘", "成交额", "换手率"),
        symbol=symbol,
        start=start,
        end=end,
    )


def _stable_security_order(code: str) -> str:
    return hashlib.sha256(f"investment-platform-pit-v1:{code}".encode()).hexdigest()


def _a_share_listing_master() -> pd.DataFrame:
    """Build an A-share listing history from exchange-published active/delist tables."""
    ak = _ak()
    sh_main = _cached(
        "a-list-sh",
        lambda: ak.stock_info_sh_name_code(symbol="主板A股"),
        required_columns=("证券代码", "证券简称", "上市日期"),
        board="main",
    ).rename(columns={"证券代码": "code", "证券简称": "name", "上市日期": "list_date"})
    sh_star = _cached(
        "a-list-sh",
        lambda: ak.stock_info_sh_name_code(symbol="科创板"),
        required_columns=("证券代码", "证券简称", "上市日期"),
        board="star",
    ).rename(columns={"证券代码": "code", "证券简称": "name", "上市日期": "list_date"})
    sz = _cached(
        "a-list-sz",
        lambda: ak.stock_info_sz_name_code(symbol="A股列表"),
        required_columns=("A股代码", "A股简称", "A股上市日期"),
    ).rename(columns={"A股代码": "code", "A股简称": "name", "A股上市日期": "list_date"})
    sh_delisted = _cached(
        "a-delist-sh",
        lambda: ak.stock_info_sh_delist(symbol="全部"),
        required_columns=("公司代码", "公司简称", "上市日期", "暂停上市日期"),
    ).rename(
        columns={
            "公司代码": "code",
            "公司简称": "name",
            "上市日期": "list_date",
            "暂停上市日期": "delist_date",
        }
    )
    sz_delisted = _cached(
        "a-delist-sz",
        lambda: ak.stock_info_sz_delist(symbol="终止上市公司"),
        required_columns=("证券代码", "证券简称", "上市日期", "终止上市日期"),
    ).rename(
        columns={
            "证券代码": "code",
            "证券简称": "name",
            "上市日期": "list_date",
            "终止上市日期": "delist_date",
        }
    )
    active = pd.concat([sh_main, sh_star, sz], ignore_index=True)
    active["delist_date"] = pd.NaT
    master = pd.concat([active, sh_delisted, sz_delisted], ignore_index=True)
    master["code"] = master["code"].astype(str).str.zfill(6)
    master["list_date"] = pd.to_datetime(master["list_date"], errors="coerce").dt.normalize()
    master["delist_date"] = pd.to_datetime(master["delist_date"], errors="coerce").dt.normalize()
    master = master[master["code"].str.match(r"^[036]\d{5}$")].dropna(subset=["list_date"])
    return (
        master.sort_values(["code", "delist_date"], na_position="last")
        .drop_duplicates("code", keep="first")
        .assign(stable_order=lambda value: value["code"].map(_stable_security_order))
        [["code", "name", "list_date", "delist_date", "stable_order"]]
        .reset_index(drop=True)
    )


def _pit_a_share_candidate_codes(
    master: pd.DataFrame, start: str, end: str, *, sample_size: int
) -> list[str]:
    dates = pd.date_range(start, end, freq="B")
    selected: set[str] = set()
    # Fetch a deterministic buffer. Daily observed prices then remove suspensions
    # and choose the final point-in-time sample without using future returns.
    for date in dates:
        eligible = master[
            (master["list_date"] <= date - pd.Timedelta(days=120))
            & (master["delist_date"].isna() | (master["delist_date"] > date))
        ]
        selected.update(
            eligible.sort_values("stable_order").head(sample_size * 2)["code"].astype(str).tolist()
        )
    if not selected:
        raise RuntimeError(f"no listed A-share candidates for {start}..{end}")
    return sorted(selected)


def _a_share_panel(
    start: str, end: str, *, sample_size: int = 12
) -> pd.DataFrame:
    master = _a_share_listing_master()
    symbols = _pit_a_share_candidate_codes(master, start, end, sample_size=sample_size)
    metadata = master.set_index("code")
    rows: list[pd.DataFrame] = []
    for symbol in symbols:
        raw = _stock(symbol, start, end)
        dates = _dates(raw)
        rows.append(
            pd.DataFrame(
                {
                    "trade_date": dates,
                    "instrument_id": _cn_id(symbol),
                    "open": pd.to_numeric(raw["开盘"]),
                    "close": pd.to_numeric(raw["收盘"]),
                    "amount": pd.to_numeric(raw["成交额"]),
                    "turnover": pd.to_numeric(raw["换手率"], errors="coerce") / 100,
                    "list_date": metadata.loc[symbol, "list_date"],
                    "delist_date": metadata.loc[symbol, "delist_date"],
                    "stable_order": metadata.loc[symbol, "stable_order"],
                    "known_at": _known(dates),
                }
            )
        )
    frame = pd.concat(rows, ignore_index=True)
    frame = frame[
        (frame["trade_date"] >= frame["list_date"] + pd.Timedelta(days=120))
        & (frame["delist_date"].isna() | (frame["trade_date"] < frame["delist_date"]))
        & (frame["open"] > 0)
        & (frame["close"] > 0)
        & (frame["amount"] > 0)
    ].copy()
    frame["eligible"] = False
    chosen_index = (
        frame.sort_values(["trade_date", "stable_order"])
        .groupby("trade_date", sort=False)
        .head(sample_size)
        .index
    )
    frame.loc[chosen_index, "eligible"] = True
    frame = frame[frame["eligible"]].drop(columns="stable_order")
    if frame.empty or frame.groupby("trade_date")["instrument_id"].nunique().max() < 2:
        raise RuntimeError("point-in-time A-share universe has fewer than two tradable securities")
    return frame


def stock_mean_reversion(start: str = DEFAULT_START, end: str = DEFAULT_END) -> pd.DataFrame:
    frame = _a_share_panel(start, end)
    return _with_provenance(
        frame,
        objective="01",
        datasets=(
            "stock_info_sh_name_code",
            "stock_info_sz_name_code",
            "stock_info_sh_delist",
            "stock_info_sz_delist",
            "stock_zh_a_daily",
        ),
        observed=(
            "trade_date",
            "instrument_id",
            "open",
            "close",
            "amount",
            "turnover",
            "list_date",
            "delist_date",
        ),
        derived=("eligible", "known_at"),
        nullable_observed=("delist_date",),
        policies=(
            (
                "point-in-time deterministic research sample uses actual listing/delisting "
                "dates, 120-day seasoning and positive same-day traded amount"
            ),
        ),
    )


def index_futures_basis(start: str = DEFAULT_START, end: str = DEFAULT_END) -> pd.DataFrame:
    ak = _ak()
    schedule_rows: list[dict[str, object]] = []
    for date in _cn_sessions(start, end):
        contracts = _cached(
            "cffex-contract-info",
            lambda date=date: ak.futures_contract_info_cffex(date=date.strftime("%Y%m%d")),
            required_columns=("合约代码", "上市日", "最后交易日", "品种", "查询交易日"),
            date=date.strftime("%Y%m%d"),
        )
        listed = contracts[contracts["品种"].astype(str).eq("IF")].copy()
        listed["list_date"] = pd.to_datetime(listed["上市日"], errors="coerce").dt.normalize()
        listed["expiry"] = pd.to_datetime(listed["最后交易日"], errors="coerce").dt.normalize()
        listed = listed[
            (listed["list_date"] <= date) & (listed["expiry"] >= date)
        ].sort_values(["expiry", "合约代码"])
        if len(listed) < 2:
            continue
        for role, row in zip(("IF.NEAR", "IF.FAR"), listed.iloc[:2].itertuples()):
            schedule_rows.append(
                {
                    "trade_date": date,
                    "instrument_id": role,
                    "contract_id": str(row.合约代码),
                    "list_date": row.list_date,
                    "expiry": row.expiry,
                }
            )
    schedule = pd.DataFrame(schedule_rows)
    if schedule.empty:
        raise RuntimeError("CFFEX returned no daily IF near/far contract schedule")
    prices: dict[pd.Timestamp, pd.DataFrame] = {}
    for date in sorted(schedule["trade_date"].unique()):
        raw = _cffex_option_daily(pd.Timestamp(date)).copy()
        prices[pd.Timestamp(date)] = raw.set_index("instrumentid")
    rows: list[dict[str, object]] = []
    for item in schedule.itertuples(index=False):
        contract_prices = prices[item.trade_date]
        if item.contract_id not in contract_prices.index:
            continue
        quote = contract_prices.loc[item.contract_id]
        rows.append(
            {
                "trade_date": item.trade_date,
                "instrument_id": item.instrument_id,
                "contract_id": item.contract_id,
                "open": pd.to_numeric(quote["openprice"]),
                "close": pd.to_numeric(quote["closeprice"]),
                "pre_settle": pd.to_numeric(quote["presettlementprice"]),
                "settle": pd.to_numeric(quote["settlementprice"]),
                "list_date": item.list_date,
                "expiry": item.expiry,
                "days_to_expiry": max((item.expiry - item.trade_date).days, 1),
                "multiplier": 300,
                "known_at": pd.Timestamp(item.trade_date, tz="Asia/Shanghai")
                + pd.Timedelta(hours=16),
            }
        )
    combined = pd.DataFrame(rows).dropna()
    combined = combined[
        combined[["open", "close", "pre_settle", "settle"]].gt(0).all(axis=1)
    ]
    complete_dates = combined.groupby("trade_date")["instrument_id"].nunique()
    combined = combined[
        combined["trade_date"].isin(complete_dates[complete_dates == 2].index)
    ]
    return _with_provenance(
        combined.sort_values(["trade_date", "instrument_id"]),
        objective="02",
        datasets=(
            "futures_contract_info_cffex",
            "CFFEX official daily settlement XML",
            "CFFEX IF contract specification",
        ),
        observed=(
            "trade_date",
            "instrument_id",
            "contract_id",
            "open",
            "close",
            "pre_settle",
            "settle",
            "list_date",
            "expiry",
        ),
        derived=("days_to_expiry", "known_at"),
        policies=(
            "near/far are selected from contracts actually listed by CFFEX on each trade date",
            "IF multiplier=300 is a contract specification, not a market observation",
        ),
    )


def convertible_bond(start: str = DEFAULT_START, end: str = DEFAULT_END) -> pd.DataFrame:
    ak = _ak()
    master = _cached(
        "convertible-listing-history",
        lambda: ak.bond_zh_cov_info_ths(),
        required_columns=("债券代码", "上市日期", "到期时间"),
    )
    listing = pd.DataFrame(
        {
            "bond_code": master["债券代码"].astype(str).str.zfill(6),
            "list_date": pd.to_datetime(master["上市日期"], errors="coerce").dt.normalize(),
            "maturity_date": pd.to_datetime(master["到期时间"], errors="coerce").dt.normalize(),
        }
    ).dropna(subset=["list_date", "maturity_date"])
    listing["stable_order"] = listing["bond_code"].map(_stable_security_order)
    candidates: set[str] = set()
    for day in pd.date_range(start, end, freq="B"):
        eligible = listing[
            (listing["list_date"] <= day - pd.Timedelta(days=20))
            & (listing["maturity_date"] >= day)
        ]
        candidates.update(eligible.sort_values("stable_order").head(16)["bond_code"])
    listing = listing.drop_duplicates("bond_code").set_index("bond_code")
    output: list[pd.DataFrame] = []
    for bond_code in sorted(candidates):
        exchange = "sh" if bond_code.startswith("11") else "sz"
        info = _cached(
            "convertible-info",
            lambda bond_code=bond_code: ak.bond_zh_cov_info(symbol=bond_code, indicator="基本信息"),  # type: ignore[misc]
            required_columns=("NOTICE_DATE_SH", "NOTICE_DATE_HS"),
            symbol=bond_code,
        )
        terms = info.iloc[0]
        raw = _cached(
            "convertible-daily",
            lambda bond_code=bond_code, exchange=exchange: ak.bond_zh_hs_cov_daily(  # type: ignore[misc]
                symbol=f"{exchange}{bond_code}"
            ),
            required_columns=("date", "open", "close"),
            symbol=bond_code,
        )
        value = _cached(
            "convertible-value",
            lambda bond_code=bond_code: ak.bond_zh_cov_value_analysis(symbol=bond_code),  # type: ignore[misc]
            required_columns=("日期", "转股价值"),
            symbol=bond_code,
        )
        dates = pd.to_datetime(raw["date"]).dt.normalize()
        frame = pd.DataFrame(
            {
                "trade_date": dates,
                "open": pd.to_numeric(raw["open"], errors="coerce"),
                "close": pd.to_numeric(raw["close"], errors="coerce"),
            }
        )
        values = pd.Series(
            pd.to_numeric(value["转股价值"], errors="coerce").to_numpy(),
            index=pd.to_datetime(value["日期"]).dt.normalize(),
        )
        frame["conversion_value"] = frame["trade_date"].map(values)
        notice_dates = pd.to_datetime(
            pd.Series([terms.get("NOTICE_DATE_SH"), terms.get("NOTICE_DATE_HS")]),
            errors="coerce",
        ).dropna()
        notice = notice_dates.min() if not notice_dates.empty else pd.NaT
        frame["callable"] = bool(pd.notna(notice)) & (frame["trade_date"] >= notice)
        frame["list_date"] = listing.loc[bond_code, "list_date"]
        frame["maturity_date"] = listing.loc[bond_code, "maturity_date"]
        frame["stable_order"] = listing.loc[bond_code, "stable_order"]
        frame = frame[
            frame["trade_date"].between(pd.to_datetime(start), pd.to_datetime(end))
        ].dropna(subset=["open", "close", "conversion_value"])
        if frame.empty:
            continue
        frame["instrument_id"] = f"{bond_code}.{'SH' if exchange == 'sh' else 'SZ'}"
        frame["known_at"] = _known(frame["trade_date"])
        output.append(frame)
    if not output:
        raise RuntimeError("没有取得可用的可转债价格与历史转股价值交集")
    combined = pd.concat(output, ignore_index=True)
    combined["eligible"] = False
    eligible_rows = (
        combined[
            (combined["trade_date"] >= combined["list_date"] + pd.Timedelta(days=20))
            & (combined["trade_date"] <= combined["maturity_date"])
            & combined["open"].gt(0)
            & combined["close"].gt(0)
        ]
        .sort_values(["trade_date", "stable_order"])
        .groupby("trade_date", sort=False)
        .head(8)
        .index
    )
    combined.loc[eligible_rows, "eligible"] = True
    combined = combined.drop(columns="stable_order")
    return _with_provenance(
        combined,
        objective="03",
        datasets=(
            "bond_zh_cov_info_ths",
            "bond_zh_hs_cov_daily",
            "bond_zh_cov_value_analysis",
            "bond_zh_cov_info",
        ),
        observed=(
            "trade_date",
            "instrument_id",
            "open",
            "close",
            "conversion_value",
            "list_date",
            "maturity_date",
        ),
        derived=("callable", "eligible", "known_at"),
        policies=(
            "daily universe uses actual listing/maturity dates, 20-day seasoning and observed prices",
            "callable becomes true no earlier than the provider redemption notice date",
        ),
    )


def _financial_metrics(symbol: str) -> pd.DataFrame:
    ak = _ak()
    raw = _cached(
        "financial-indicator",
        lambda: ak.stock_financial_analysis_indicator(symbol=symbol, start_year="2022"),
        required_columns=("日期",),
        symbol=symbol,
    )
    dates = pd.to_datetime(raw["日期"])

    def number(column: str) -> pd.Series:
        if column not in raw:
            return pd.Series(np.nan, index=raw.index, dtype=float)
        return pd.to_numeric(raw[column], errors="coerce")

    exchange_symbol = ("sh" if symbol.startswith(("5", "6", "9")) else "sz") + symbol
    announcements = _cached(
        "financial-report-announcement",
        lambda: ak.stock_financial_report_sina(stock=exchange_symbol, symbol="资产负债表"),
        required_columns=("报告日", "公告日期"),
        symbol=symbol,
    )
    announcement_frame = pd.DataFrame(
        {
            "report_date": pd.to_datetime(announcements["报告日"], errors="coerce"),
            "announcement_date": pd.to_datetime(
                announcements["公告日期"], errors="coerce"
            ),
        }
    ).dropna()
    announcement_frame = (
        announcement_frame.sort_values("announcement_date")
        .drop_duplicates("report_date", keep="first")
        .set_index("report_date")
    )
    frame = pd.DataFrame(
        {
            "report_date": dates,
            "quality": number("净资产收益率(%)") / 100,
            "cash_conversion": number("经营现金净流量与净利润的比率(%)") / 100,
            "leverage": number("资产负债率(%)") / 100,
            "shareholder_return": number("股息发放率(%)") / 100,
        }
    )
    frame["announcement_date"] = frame["report_date"].map(
        announcement_frame["announcement_date"]
    )
    # The provider supplies the exchange announcement date, not an intraday
    # timestamp.  Expose it only from 08:00 on the following calendar day.
    frame["fundamental_known_at"] = frame["announcement_date"] + pd.Timedelta(days=1, hours=8)
    return frame.dropna(
        subset=[
            "quality",
            "cash_conversion",
            "leverage",
            "shareholder_return",
            "announcement_date",
        ]
    )


def quality_shareholder_return(start: str = DEFAULT_START, end: str = DEFAULT_END) -> pd.DataFrame:
    market = _a_share_panel(start, end, sample_size=12)
    output: list[pd.DataFrame] = []
    for instrument_id, prices in market.groupby("instrument_id", sort=True):
        symbol = str(instrument_id).split(".")[0]
        metrics = _financial_metrics(symbol)
        daily = prices[["trade_date", "open", "close"]].copy()
        daily = daily.merge(metrics, how="cross")
        daily = daily[
            (daily["trade_date"] >= daily["fundamental_known_at"])
            & daily["trade_date"].between(pd.to_datetime(start), pd.to_datetime(end))
        ]
        if daily.empty:
            continue
        daily = daily.sort_values(["trade_date", "fundamental_known_at"]).drop_duplicates(
            "trade_date", keep="last"
        )
        daily["instrument_id"] = instrument_id
        daily["known_at"] = _known(daily["trade_date"])
        output.append(
            daily[
                [
                    "trade_date",
                    "instrument_id",
                    "open",
                    "close",
                    "quality",
                    "cash_conversion",
                    "leverage",
                    "shareholder_return",
                    "report_date",
                    "announcement_date",
                    "fundamental_known_at",
                    "known_at",
                ]
            ]
        )
    if not output:
        raise RuntimeError("没有取得可用的财务指标历史数据")
    return _with_provenance(
        pd.concat(output, ignore_index=True),
        objective="04",
        datasets=(
            "stock_zh_a_daily",
            "stock_info_sh_name_code",
            "stock_info_sz_name_code",
            "stock_info_sh_delist",
            "stock_info_sz_delist",
            "stock_financial_analysis_indicator",
            "stock_financial_report_sina",
        ),
        observed=(
            "trade_date",
            "instrument_id",
            "open",
            "close",
            "quality",
            "cash_conversion",
            "leverage",
            "shareholder_return",
            "report_date",
            "announcement_date",
        ),
        derived=("fundamental_known_at", "known_at"),
        policies=(
            (
                "provider announcement date is observed; without intraday time it is usable "
                "at 08:00 Asia/Shanghai on the following calendar day"
            ),
        ),
    )


def _etf(code: str) -> pd.DataFrame:
    ak = _ak()
    exchange = "sh" if code.startswith("5") else "sz"
    return _cached(
        "etf-daily",
        lambda: ak.fund_etf_hist_sina(symbol=f"{exchange}{code}"),
        required_columns=("date", "open", "close", "amount"),
        symbol=code,
    )


def _cn_sessions(start: str, end: str) -> pd.DatetimeIndex:
    ak = _ak()
    raw = _cached(
        "cn-index-sessions",
        lambda: ak.stock_zh_index_daily(symbol="sh000300"),
        required_columns=("date",),
        symbol="sh000300",
    )
    dates = pd.DatetimeIndex(pd.to_datetime(raw["date"]).dt.normalize())
    dates = dates[(dates >= pd.Timestamp(start)) & (dates <= pd.Timestamp(end))]
    if dates.empty:
        raise RuntimeError(f"no Chinese exchange sessions for {start}..{end}")
    return dates.sort_values().unique()


def _etf_category(name: str) -> str:
    if any(token in name for token in ("债", "货币", "现金", "同业存单")):
        return "rates"
    if any(token in name for token in ("黄金", "商品", "有色", "豆粕", "能源化工")):
        return "diversifier"
    return "risk"


def _etf_membership_snapshots(start: str, end: str) -> pd.DataFrame:
    ak = _ak()
    sessions = _cn_sessions(start, end)
    weekly = pd.Series(sessions, index=sessions).groupby(sessions.to_period("W-FRI")).max()
    snapshot_dates = sorted({sessions[0], *weekly.tolist(), sessions[-1]})
    snapshots: list[pd.DataFrame] = []
    for date in snapshot_dates:
        raw = _cached(
            "sse-etf-scale",
            lambda date=date: ak.fund_etf_scale_sse(date=date.strftime("%Y%m%d")),
            required_columns=("基金代码", "基金简称", "统计日期", "基金份额"),
            date=date.strftime("%Y%m%d"),
        )
        frame = pd.DataFrame(
            {
                "membership_as_of": pd.to_datetime(raw["统计日期"]).dt.normalize(),
                "code": raw["基金代码"].astype(str).str.zfill(6),
                "fund_name": raw["基金简称"].astype(str),
                "fund_shares": pd.to_numeric(raw["基金份额"], errors="coerce"),
            }
        ).dropna(subset=["fund_shares"])
        frame["category"] = frame["fund_name"].map(_etf_category)
        # Point-in-time, capacity-aware research universe with representation
        # for risk, rates and diversifying exchange-traded assets.
        selected = pd.concat(
            [
                frame[frame["category"] == "risk"].nlargest(8, "fund_shares"),
                frame[frame["category"] == "rates"].nlargest(4, "fund_shares"),
                frame[frame["category"] == "diversifier"].nlargest(4, "fund_shares"),
            ],
            ignore_index=True,
        ).drop_duplicates("code")
        snapshots.append(selected)
    result = pd.concat(snapshots, ignore_index=True)
    if result.empty:
        raise RuntimeError("SSE returned no point-in-time ETF scale snapshots")
    return result


def _fund_nav_history(code: str, start: str, end: str) -> pd.DataFrame:
    """Read historical ETF NAV/申赎 status from Eastmoney's public endpoint.

    AKShare's wrapper currently assumes a fixed response width; the upstream
    endpoint has added fields, so parsing it here keeps the adapter robust while
    retaining the provider's actual historical NAV and status fields.
    """
    import requests

    def fetch() -> pd.DataFrame:
        base = "https://api.fund.eastmoney.com/f10/lsjz"
        headers = {
            "User-Agent": "Mozilla/5.0",
            "Referer": f"https://fundf10.eastmoney.com/jjjz_{code}.html",
        }
        params: dict[str, str | int] = {
            "fundCode": code,
            "pageIndex": 1,
            "pageSize": 100,
            "startDate": f"{start[:4]}-{start[4:6]}-{start[6:]}",
            "endDate": f"{end[:4]}-{end[4:6]}-{end[6:]}",
            "_": int(time.time() * 1000),
        }
        first = requests.get(base, params=params, headers=headers, timeout=30).json()
        total = int(first.get("TotalCount") or 0)
        page_size = int(first.get("PageSize") or 20)
        pages = max(1, math.ceil(total / page_size))
        rows: list[dict[str, object]] = []
        for page in range(1, pages + 1):
            params["pageIndex"] = page
            payload = (
                first
                if page == 1
                else requests.get(base, params=params, headers=headers, timeout=30).json()
            )
            rows.extend(payload.get("Data", {}).get("LSJZList", []))
        frame = pd.DataFrame(rows)
        if frame.empty:
            raise ValueError(f"基金 {code} 没有历史 NAV")
        return (
            pd.DataFrame(
                {
                    "nav_date": pd.to_datetime(frame["FSRQ"]).dt.normalize(),
                    "nav": pd.to_numeric(frame["DWJZ"], errors="coerce"),
                    "subscription_status": frame.get("SGZT", "").astype(str),
                    "redemption_status": frame.get("SHZT", "").astype(str),
                }
            )
            .dropna(subset=["nav"])
            .drop_duplicates("nav_date")
        )

    return _cached("fund-nav", fetch, code=code, start=start, end=end)


def etf_panel(start: str = DEFAULT_START, end: str = DEFAULT_END) -> pd.DataFrame:
    membership = _etf_membership_snapshots(start, end)
    output: list[pd.DataFrame] = []
    for code in sorted(membership["code"].unique()):
        raw = _etf(code)
        dates = pd.to_datetime(raw["date"]).dt.normalize()
        mask = dates.between(pd.to_datetime(start), pd.to_datetime(end))
        dates = dates.loc[mask]
        output.append(
            pd.DataFrame(
                {
                    "trade_date": dates,
                    "instrument_id": _cn_id(code),
                    "open": pd.to_numeric(raw.loc[mask, "open"]),
                    "close": pd.to_numeric(raw.loc[mask, "close"]),
                    "amount": pd.to_numeric(raw.loc[mask, "amount"]),
                    "known_at": _known(dates),
                }
            )
        )
    prices = pd.concat(output, ignore_index=True).dropna(
        subset=["trade_date", "instrument_id", "open", "close", "amount", "known_at"]
    )
    member_by_date = {
        date: group.set_index("code")[["fund_name", "fund_shares", "category"]]
        for date, group in membership.groupby("membership_as_of")
    }
    static_metadata = (
        membership.sort_values("membership_as_of")
        .drop_duplicates("code", keep="last")
        .set_index("code")[["fund_name", "category"]]
    )
    snapshot_dates = sorted(member_by_date)
    rows: list[pd.DataFrame] = []
    for trade_date, daily in prices.groupby("trade_date", sort=True):
        prior = [date for date in snapshot_dates if date <= trade_date]
        if not prior:
            continue
        snapshot_date = prior[-1]
        members = member_by_date[snapshot_date]
        daily = daily.copy()
        daily["code"] = daily["instrument_id"].str.split(".").str[0]
        daily = daily.join(static_metadata, on="code", how="left")
        daily["fund_shares"] = daily["code"].map(members["fund_shares"])
        daily["membership_as_of"] = snapshot_date
        daily["eligible"] = (
            daily["code"].isin(members.index)
            & daily["amount"].gt(0)
            & daily["open"].gt(0)
            & daily["close"].gt(0)
        )
        rows.append(daily.drop(columns="code"))
    if not rows:
        raise RuntimeError("no tradable ETF rows survived point-in-time membership")
    return pd.concat(rows, ignore_index=True)


def cross_asset_trend(start: str = DEFAULT_START, end: str = DEFAULT_END) -> pd.DataFrame:
    frame = etf_panel(start, end)
    return _with_provenance(
        frame,
        objective="05",
        datasets=("fund_etf_scale_sse", "fund_etf_hist_sina"),
        observed=(
            "trade_date",
            "instrument_id",
            "open",
            "close",
            "amount",
            "fund_name",
            "fund_shares",
            "membership_as_of",
        ),
        derived=("category", "eligible", "known_at"),
        nullable_observed=("fund_shares",),
        policies=(
            "weekly point-in-time SSE fund-share snapshots select liquid risk/rates/diversifier ETFs",
        ),
    )


def etf_trend_defense(start: str = DEFAULT_START, end: str = DEFAULT_END) -> pd.DataFrame:
    return _with_provenance(
        etf_panel(start, end),
        objective="06",
        datasets=("fund_etf_scale_sse", "fund_etf_hist_sina"),
        observed=(
            "trade_date",
            "instrument_id",
            "open",
            "close",
            "amount",
            "fund_name",
            "fund_shares",
            "membership_as_of",
        ),
        derived=("eligible", "known_at"),
        nullable_observed=("fund_shares",),
        policies=("weekly point-in-time SSE fund-share snapshots define the tradable ETF pool",),
    )


INDUSTRIES = {
    "银行": ("IND.BANK", "801780.SI"),
    "半导体": ("IND.SEMI", "801081.SI"),
    "证券": ("IND.BROKER", "801193.SI"),
    "光伏设备": ("IND.NEWENERGY", "801735.SI"),
}


def industry_regime(start: str = DEFAULT_START, end: str = DEFAULT_END) -> pd.DataFrame:
    ak = _ak()
    output: list[pd.DataFrame] = []
    lookback_start = (pd.Timestamp(start) - pd.Timedelta(days=10)).strftime("%Y%m%d")
    membership_snapshot_at = pd.Timestamp.now(tz="Asia/Shanghai").floor("s")
    for name, (instrument, sw_code) in INDUSTRIES.items():
        raw = _cached(
            "industry-daily-ths",
            lambda name=name: ak.stock_board_industry_index_ths(  # type: ignore[misc]
                symbol=name, start_date=start, end_date=end
            ),
            required_columns=("日期", "开盘价", "收盘价"),
            symbol=name,
            start=start,
            end=end,
        )  # type: ignore[misc]
        dates = _dates(raw)
        close = pd.to_numeric(raw["收盘价"])
        members = _cached(
            "sw-industry-members",
            lambda sw_code=sw_code: ak.sw_index_third_cons(symbol=sw_code),
            required_columns=("股票代码", "纳入时间"),
            symbol=sw_code,
        )
        member_meta = pd.DataFrame(
            {
                "instrument_id": members["股票代码"].astype(str).str.upper(),
                "in_date": pd.to_datetime(members["纳入时间"], errors="coerce").dt.normalize(),
            }
        ).dropna()
        member_returns: list[pd.DataFrame] = []
        for member in member_meta.itertuples(index=False):
            code = str(member.instrument_id).split(".")[0]
            try:
                price = _stock(code, lookback_start, end)
            except RuntimeError:
                continue
            member_dates = _dates(price)
            member_close = pd.to_numeric(price["收盘"], errors="coerce")
            member_amount = pd.to_numeric(price["成交额"], errors="coerce")
            member_returns.append(
                pd.DataFrame(
                    {
                        "trade_date": member_dates,
                        "component_id": member.instrument_id,
                        "in_date": member.in_date,
                        "component_return": member_close.pct_change(),
                        "component_amount": member_amount,
                    }
                )
            )
        if not member_returns:
            raise RuntimeError(f"{name} has no usable constituent price history")
        components = pd.concat(member_returns, ignore_index=True)
        components = components[
            (components["trade_date"] >= components["in_date"])
            & components["trade_date"].between(pd.Timestamp(start), pd.Timestamp(end))
            & components["component_amount"].gt(0)
        ].dropna(subset=["component_return"])
        breadth_rows: list[dict[str, object]] = []
        for date, daily in components.groupby("trade_date", sort=True):
            up_count = int(daily["component_return"].gt(0).sum())
            down_count = int(daily["component_return"].lt(0).sum())
            unchanged_count = int(daily["component_return"].eq(0).sum())
            breadth_rows.append(
                {
                    "trade_date": date,
                    "up_count": up_count,
                    "down_count": down_count,
                    "unchanged_count": unchanged_count,
                    "constituent_count": len(daily),
                    "constituent_ids": "|".join(sorted(daily["component_id"].astype(str))),
                }
            )
        breadth = pd.DataFrame(breadth_rows).set_index("trade_date")
        denominator = (breadth["up_count"] + breadth["down_count"]).replace(0, np.nan)
        breadth["breadth"] = (breadth["up_count"] - breadth["down_count"]) / denominator
        output.append(
            pd.DataFrame(
                {
                    "trade_date": dates,
                    "instrument_id": instrument,
                    "open": pd.to_numeric(raw["开盘价"]),
                    "close": close,
                    "up_count": dates.map(breadth["up_count"]),
                    "down_count": dates.map(breadth["down_count"]),
                    "unchanged_count": dates.map(breadth["unchanged_count"]),
                    "constituent_count": dates.map(breadth["constituent_count"]),
                    "constituent_ids": dates.map(breadth["constituent_ids"]),
                    "breadth": dates.map(breadth["breadth"]),
                    "membership_snapshot_at": membership_snapshot_at,
                    "known_at": _known(dates),
                }
            )
        )
    return _with_provenance(
        pd.concat(output, ignore_index=True).dropna(),
        objective="07",
        datasets=("stock_board_industry_index_ths", "sw_index_third_cons", "stock_zh_a_daily"),
        observed=("trade_date", "instrument_id", "open", "close", "membership_snapshot_at"),
        derived=(
            "up_count",
            "down_count",
            "unchanged_count",
            "constituent_count",
            "constituent_ids",
            "breadth",
            "known_at",
        ),
        policies=(
            "breadth counts are computed from observed returns of provider constituents after their inclusion dates",
            "AKShare exposes current SW members and inclusion dates but no removal history; snapshot time is retained",
        ),
    )


def fund_discount(start: str = DEFAULT_START, end: str = DEFAULT_END) -> pd.DataFrame:
    # Both legs are real: exchange close and historical ETF unit NAV.  NAV is
    # shifted to the next trading day because the source publishes it after the
    # NAV date's close.
    membership = _etf_membership_snapshots(start, end)
    first_snapshot = membership["membership_as_of"].min()
    candidates = membership[membership["membership_as_of"] == first_snapshot].nlargest(
        10, "fund_shares"
    )
    selected = candidates.iloc[0]
    code = str(selected["code"])
    etf = _etf(code)
    dates = pd.to_datetime(etf["date"]).dt.normalize()
    etf = etf.assign(trade_date=dates).set_index("trade_date")
    nav = _fund_nav_history(code, start, end).sort_values("nav_date").reset_index(drop=True)
    sessions = pd.DatetimeIndex(etf.index.sort_values().unique())
    positions = sessions.searchsorted(pd.DatetimeIndex(nav["nav_date"]), side="right")
    valid = positions < len(sessions)
    nav = nav.loc[valid].copy()
    nav["trade_date"] = sessions[positions[valid]]
    frame = etf.reset_index().merge(nav, on="trade_date", how="inner")
    frame = frame[frame["trade_date"].between(pd.to_datetime(start), pd.to_datetime(end))].dropna(
        subset=["open", "close", "nav"]
    )
    trade_dates = pd.Series(frame["trade_date"].to_numpy())
    available = ~frame["redemption_status"].str.contains("暂停|关闭", na=False)
    result = pd.DataFrame(
        {
            "trade_date": trade_dates,
            "instrument_id": _cn_id(code),
            "fund_name": str(selected["fund_name"]),
            "membership_as_of": first_snapshot,
            "open": frame["open"].to_numpy(),
            "close": frame["close"].to_numpy(),
            "nav": frame["nav"].to_numpy(),
            "nav_date": frame["nav_date"].to_numpy(),
            "nav_known_at": _known(trade_dates, hour=8).to_numpy(),
            "redemption_available": available.to_numpy(),
        }
    )
    return _with_provenance(
        result,
        objective="08",
        datasets=(
            "fund_etf_scale_sse",
            "fund_etf_hist_sina",
            "Eastmoney fund historical NAV",
        ),
        observed=(
            "trade_date",
            "instrument_id",
            "fund_name",
            "membership_as_of",
            "open",
            "close",
            "nav",
            "nav_date",
            "redemption_available",
        ),
        derived=("nav_known_at",),
        policies=(
            "the largest eligible SSE ETF by point-in-time published fund shares is selected",
            "NAV dated T is first usable at 08:00 on the next exchange session",
        ),
    )


def intraday_seasonality(
    start: str, end: str, *, candidate_size: int = 12, pool_size: int = 3
) -> pd.DataFrame:
    if candidate_size < pool_size or pool_size <= 0:
        raise ValueError("candidate_size must be at least the positive pool_size")
    ak = _ak()
    daily_candidates = _a_share_panel(start, end, sample_size=candidate_size)
    candidate_ids = sorted(daily_candidates["instrument_id"].unique())
    pieces: list[pd.DataFrame] = []
    for instrument_id in candidate_ids:
        code = str(instrument_id).split(".")[0]
        vendor_symbol = ("sh" if str(instrument_id).endswith(".SH") else "sz") + code
        try:
            raw = _cached(
                "stock-minute-5m",
                lambda vendor_symbol=vendor_symbol: ak.stock_zh_a_minute(  # type: ignore[misc]
                    symbol=vendor_symbol, period="5", adjust=""
                ),
                required_columns=("day", "open", "close", "volume"),
                symbol=vendor_symbol,
                period="5",
            )
        except RuntimeError:
            continue
        timestamps = pd.to_datetime(raw["day"])
        if timestamps.dt.tz is None:
            timestamps = timestamps.dt.tz_localize("Asia/Shanghai")
        else:
            timestamps = timestamps.dt.tz_convert("Asia/Shanghai")
        close = pd.to_numeric(raw["close"], errors="coerce")
        piece = pd.DataFrame(
            {
                "timestamp": timestamps,
                "instrument_id": instrument_id,
                "open": pd.to_numeric(raw["open"], errors="coerce"),
                "close": close,
                "amount": pd.to_numeric(raw["volume"], errors="coerce") * close,
            }
        )
        piece["session"] = piece["timestamp"].dt.normalize()
        pieces.append(piece.dropna(subset=["open", "close", "amount"]))
    if not pieces:
        raise RuntimeError("AKShare returned no usable five-minute candidate history")
    candidates = pd.concat(pieces, ignore_index=True)
    session_amount = candidates.pivot_table(
        index="session", columns="instrument_id", values="amount", aggfunc="sum"
    ).sort_index()
    prior_amount = session_amount.shift(1)
    start_ts = pd.Timestamp(start, tz="Asia/Shanghai")
    end_ts = pd.Timestamp(end, tz="Asia/Shanghai") + pd.Timedelta(days=1)
    requested = candidates[
        (candidates["timestamp"] >= start_ts) & (candidates["timestamp"] < end_ts)
    ]
    selected_rows: list[pd.DataFrame] = []
    for session, daily in requested.groupby("session", sort=True):
        available = sorted(daily["instrument_id"].unique())
        scores = (
            prior_amount.loc[session].reindex(available)
            if session in prior_amount.index
            else pd.Series(index=available, dtype=float)
        )
        chosen = sorted(
            available,
            key=lambda value: (
                -float(scores[value]) if pd.notna(scores[value]) else float("inf"),
                _stable_security_order(value),
            ),
        )[:pool_size]
        picked = daily[daily["instrument_id"].isin(chosen)].copy()
        picked["prior_session_amount"] = picked["instrument_id"].map(scores)
        selected_rows.append(picked)
    frame = pd.concat(selected_rows, ignore_index=True) if selected_rows else pd.DataFrame()
    if frame.empty:
        available_start = candidates["timestamp"].min()
        available_end = candidates["timestamp"].max()
        raise ValueError(
            f"09 requested {start}..{end}, but AKShare minute data covers "
            f"{available_start}..{available_end}"
        )
    bar_keys = frame[["session", "timestamp"]].drop_duplicates().sort_values(
        ["session", "timestamp"]
    )
    bar_keys["bar"] = bar_keys.groupby("session").cumcount()
    frame = frame.merge(bar_keys, on=["session", "timestamp"], how="left")
    return _with_provenance(
        frame[
            [
                "session",
                "timestamp",
                "bar",
                "instrument_id",
                "open",
                "close",
                "amount",
                "prior_session_amount",
            ]
        ],
        objective="09",
        datasets=(
            "stock_info_sh_name_code",
            "stock_info_sz_name_code",
            "stock_info_sh_delist",
            "stock_info_sz_delist",
            "stock_zh_a_daily",
            "stock_zh_a_minute",
        ),
        observed=("session", "timestamp", "instrument_id", "open", "close", "amount"),
        derived=("bar", "prior_session_amount"),
        policies=(
            "point-in-time listing and positive daily trading define twelve candidates",
            "each session selects up to three candidates using only prior-session five-minute turnover",
        ),
    )


def information_diffusion(start: str = "20260901", end: str = "20260907") -> pd.DataFrame:
    ak = _ak()
    market = _a_share_panel(start, end, sample_size=12)
    rows: list[pd.DataFrame] = []
    event_days = pd.date_range(start, end, freq="B")
    notices: dict[pd.Timestamp, pd.DataFrame] = {}
    for day in event_days:
        notices[day.normalize()] = _cached(
            "notices",
            lambda day=day: ak.stock_notice_report(symbol="全部", date=day.strftime("%Y%m%d")),  # type: ignore[misc]
            required_columns=("代码", "公告标题"),
            date=day.strftime("%Y%m%d"),
        )  # type: ignore[misc]
    for instrument_id, prices in market.groupby("instrument_id", sort=True):
        symbol = str(instrument_id).split(".")[0]
        prices = prices.sort_values("trade_date")
        dates = prices["trade_date"].reset_index(drop=True)
        event: list[bool] = []
        strength: list[float] = []
        notice_titles: list[str] = []
        for position, day in enumerate(dates):
            source_day = dates.iloc[position - 1] if position > 0 else pd.NaT
            notice = (
                notices.get(source_day, pd.DataFrame()) if pd.notna(source_day) else pd.DataFrame()
            )
            if notice.empty:
                event.append(False)
                strength.append(0.0)
                notice_titles.append("")
                continue
            selected = notice[notice["代码"].astype(str).str.zfill(6) == symbol]
            event.append(not selected.empty)
            strength.append(float(np.log1p(len(selected)) / 5))
            notice_titles.append(" | ".join(selected["公告标题"].astype(str).tolist()))
        rows.append(
            pd.DataFrame(
                {
                    "trade_date": dates,
                    "instrument_id": instrument_id,
                    "open": prices["open"].to_numpy(),
                    "close": prices["close"].to_numpy(),
                    "event_available": event,
                    "event_strength": strength,
                    "notice_titles": notice_titles,
                    "known_at": _known(dates).to_numpy(),
                }
            )
        )
    return _with_provenance(
        pd.concat(rows, ignore_index=True),
        objective="10",
        datasets=(
            "stock_info_sh_name_code",
            "stock_info_sz_name_code",
            "stock_info_sh_delist",
            "stock_info_sz_delist",
            "stock_zh_a_daily",
            "stock_notice_report",
        ),
        observed=("trade_date", "instrument_id", "open", "close", "notice_titles"),
        derived=("event_available", "event_strength", "known_at"),
        policies=(
            "point-in-time listing eligibility and positive traded amount define the daily universe",
            "notices dated T are exposed to the strategy on the following stock session",
        ),
    )


def _normalise_company_name(value: object) -> str:
    name = re.sub(r"[\s　*ＡA]+", "", str(value)).upper()
    for suffix in ("股份有限公司", "有限公司", "股份", "集团"):
        name = name.removesuffix(suffix)
    return name


def _ah_pair_candidates(start: str, end: str, *, sample_size: int = 5) -> list[tuple[str, str]]:
    ak = _ak()
    h_names = _cached(
        "ah-name-list",
        lambda: ak.stock_zh_ah_name(),
        required_columns=("代码", "名称"),
    ).rename(columns={"代码": "h_code", "名称": "h_name"})
    a_master = _a_share_listing_master().rename(columns={"code": "a_code", "name": "a_name"})
    h_names["match_name"] = h_names["h_name"].map(_normalise_company_name)
    a_master["match_name"] = a_master["a_name"].map(_normalise_company_name)
    pairs = h_names.merge(a_master, on="match_name", how="inner")
    pairs = pairs[
        (pairs["list_date"] <= pd.Timestamp(end))
        & (pairs["delist_date"].isna() | (pairs["delist_date"] >= pd.Timestamp(start)))
    ].copy()
    pairs["pair_order"] = [
        _stable_security_order(f"{a_code}:{h_code}")
        for a_code, h_code in zip(pairs["a_code"], pairs["h_code"])
    ]
    pairs = pairs.sort_values("pair_order").drop_duplicates(["a_code", "h_code"])
    return [
        (str(row.a_code).zfill(6), str(row.h_code).zfill(5))
        for row in pairs.head(sample_size * 3).itertuples()
    ]


def _a_corporate_actions(ak: Any, code: str) -> pd.DataFrame:
    required = ("公告日期", "除权除息日", "派息", "送股", "转增")

    def fetch() -> pd.DataFrame:
        frame = ak.stock_history_dividend_detail(symbol=code, indicator="分红")
        # AKShare returns a column-less empty frame when Sina explicitly says
        # that the company has no dividend history. Preserve that real result
        # with a typed schema; non-empty schema drift still fails validation.
        return pd.DataFrame(columns=required) if frame.empty else frame

    raw = _cached(
        "a-dividend-actions",
        fetch,
        required_columns=required,
        allow_empty=True,
        provider="sina",
        symbol=code,
    )
    result = pd.DataFrame(
        {
            "trade_date": pd.to_datetime(raw["除权除息日"], errors="coerce").dt.normalize(),
            "cash_dividend": pd.to_numeric(raw["派息"], errors="coerce").fillna(0) / 10,
            "share_factor": 1
            + (
                pd.to_numeric(raw["送股"], errors="coerce").fillna(0)
                + pd.to_numeric(raw["转增"], errors="coerce").fillna(0)
            )
            / 10,
        }
    ).dropna(subset=["trade_date"])
    return result.groupby("trade_date", as_index=False).agg(
        cash_dividend=("cash_dividend", "sum"), share_factor=("share_factor", "prod")
    )


def _h_cash_dividend_hkd(description: object) -> float:
    text = str(description)
    hkd = re.search(r"港币\s*([0-9.]+)\s*元", text)
    if hkd:
        return float(hkd.group(1))
    direct = re.search(r"每股派(?:港币)?\s*([0-9.]+)\s*元", text)
    return float(direct.group(1)) if direct and "人民币" not in text else 0.0


def _h_corporate_actions(ak: Any, code: str) -> pd.DataFrame:
    required = ("分红方案", "除净日")

    def fetch() -> pd.DataFrame:
        frame = ak.stock_hk_dividend_payout_em(symbol=code)
        return pd.DataFrame(columns=required) if frame.empty else frame

    raw = _cached(
        "h-dividend-actions",
        fetch,
        required_columns=required,
        allow_empty=True,
        symbol=code,
    )
    result = pd.DataFrame(
        {
            "trade_date": pd.to_datetime(raw["除净日"], errors="coerce").dt.normalize(),
            "cash_dividend_hkd": raw["分红方案"].map(_h_cash_dividend_hkd),
            # The public payout table rarely contains stock distributions. If
            # present, parse per-share or per-10-share bonus stock explicitly.
            "share_factor": raw["分红方案"].map(
                lambda value: 1
                + (
                    float(match.group(1)) / (10 if "每10股" in str(value) else 1)
                    if (match := re.search(r"(?:送|派送)([0-9.]+)股", str(value)))
                    else 0
                )
            ),
        }
    ).dropna(subset=["trade_date"])
    return result.groupby("trade_date", as_index=False).agg(
        cash_dividend_hkd=("cash_dividend_hkd", "sum"), share_factor=("share_factor", "prod")
    )


def ah_relative_value(start: str = "20250101", end: str = "20251231") -> pd.DataFrame:
    ak = _ak()
    fx = _cached(
        "hkd-cny-boc",
        lambda: ak.currency_boc_sina(symbol="港币", start_date=start, end_date=end),
        required_columns=("日期", "中行汇买价", "中行钞卖价/汇卖价"),
        symbol="港币",
        start=start,
        end=end,
    )
    fx_dates = pd.to_datetime(fx["日期"]).dt.normalize()
    fx_frame = pd.DataFrame(
        {
            "fx_buy": pd.to_numeric(fx["中行汇买价"]).to_numpy() / 100,
            "fx_sell": pd.to_numeric(fx["中行钞卖价/汇卖价"]).to_numpy() / 100,
        },
        index=fx_dates,
    ).sort_index()
    fx_frame["fx_open"] = (fx_frame["fx_buy"] + fx_frame["fx_sell"]) / 2
    fx_frame["fx_close"] = fx_frame["fx_open"]
    output: list[pd.DataFrame] = []
    for a_code, h_code in _ah_pair_candidates(start, end):
        try:
            a = _stock(a_code, start, end)
            h = _cached(
                "hk-daily",
                lambda h_code=h_code: ak.stock_hk_daily(symbol=h_code),  # type: ignore[misc]
                required_columns=("date", "open", "close"),
                symbol=h_code,
            )  # type: ignore[misc]
        except RuntimeError:
            continue
        a_dates = _dates(a)
        h_dates = pd.to_datetime(h["date"]).dt.normalize()
        a_prices = pd.DataFrame(
            {
                "a_open": pd.to_numeric(a["开盘"]).to_numpy(),
                "a_close": pd.to_numeric(a["收盘"]).to_numpy(),
            },
            index=a_dates,
        )
        h_prices = pd.DataFrame(
            {
                "h_open": pd.to_numeric(h["open"]).to_numpy(),
                "h_close": pd.to_numeric(h["close"]).to_numpy(),
            },
            index=h_dates,
        )
        dates = a_prices.index.union(h_prices.index)
        dates = dates[(dates >= pd.Timestamp(start)) & (dates <= pd.Timestamp(end))]
        joined = a_prices.reindex(dates).join(h_prices.reindex(dates)).join(fx_frame.reindex(dates))
        joined["a_session"] = joined["a_close"].notna()
        joined["h_session"] = joined["h_close"].notna()
        fill_columns = [
            "a_open",
            "a_close",
            "h_open",
            "h_close",
            "fx_buy",
            "fx_sell",
            "fx_open",
            "fx_close",
        ]
        joined[fill_columns] = joined[fill_columns].ffill()
        joined = joined.dropna().reset_index(names="trade_date")
        if joined.empty:
            # The current A/H name list can contain securities whose H share
            # listed after the requested historical window.
            continue
        a_actions = _a_corporate_actions(ak, a_code).set_index("trade_date")
        h_actions = _h_corporate_actions(ak, h_code).set_index("trade_date")
        joined["a_cash_dividend_cny"] = joined["trade_date"].map(
            a_actions["cash_dividend"]
        ).fillna(0)
        joined["a_share_factor"] = joined["trade_date"].map(
            a_actions["share_factor"]
        ).fillna(1)
        joined["h_cash_dividend_hkd"] = joined["trade_date"].map(
            h_actions["cash_dividend_hkd"]
        ).fillna(0)
        joined["h_share_factor"] = joined["trade_date"].map(
            h_actions["share_factor"]
        ).fillna(1)
        joined["joint_session"] = joined["a_session"] & joined["h_session"]
        joined["pair"] = f"AH.{a_code}.{h_code}"
        joined["a_instrument_id"] = _cn_id(a_code)
        joined["h_instrument_id"] = f"{h_code}.HK"
        joined["known_at"] = _known(joined["trade_date"], hour=17)
        output.append(joined)
        if len(output) >= 5:
            break
    if len(output) < 2:
        raise RuntimeError("fewer than two dynamically discovered A/H pairs have usable history")
    return _with_provenance(
        pd.concat(output, ignore_index=True),
        objective="11",
        datasets=(
            "stock_zh_ah_name",
            "stock_info_sh_name_code",
            "stock_info_sz_name_code",
            "stock_zh_a_daily",
            "stock_hk_daily",
            "stock_history_dividend_detail",
            "stock_hk_dividend_payout_em",
            "currency_boc_sina",
        ),
        observed=(
            "trade_date",
            "pair",
            "a_instrument_id",
            "h_instrument_id",
            "a_open",
            "a_close",
            "h_open",
            "h_close",
            "fx_open",
            "fx_close",
            "fx_buy",
            "fx_sell",
            "a_session",
            "h_session",
            "a_cash_dividend_cny",
            "a_share_factor",
            "h_cash_dividend_hkd",
            "h_share_factor",
        ),
        derived=("joint_session", "known_at"),
        policies=(
            "A/H pairs are discovered from the provider list and exchange listing history",
            "union calendar carries the closed market while only joint sessions permit rebalancing",
            "cash dividends and stock distributions are applied on provider ex-dates",
            "long-only A/H relative-value rotation; no historical borrow field is invented",
        ),
    )


def _norm_cdf(value: float) -> float:
    return 0.5 * (1.0 + math.erf(value / math.sqrt(2.0)))


def _bs_price(
    spot: float,
    strike: float,
    years: float,
    rate: float,
    sigma: float,
    call_put: str,
) -> float:
    d1 = (math.log(spot / strike) + (rate + sigma * sigma / 2) * years) / (
        sigma * math.sqrt(years)
    )
    d2 = d1 - sigma * math.sqrt(years)
    if call_put == "C":
        return spot * _norm_cdf(d1) - strike * math.exp(-rate * years) * _norm_cdf(d2)
    return strike * math.exp(-rate * years) * _norm_cdf(-d2) - spot * _norm_cdf(-d1)


def _implied_vol(
    price: float,
    spot: float,
    strike: float,
    years: float,
    rate: float,
    call_put: str,
) -> float:
    if min(price, spot, strike, years) <= 0:
        return float("nan")
    sigma = 0.3
    for _ in range(40):
        d1 = (math.log(spot / strike) + (rate + sigma * sigma / 2) * years) / (
            sigma * math.sqrt(years)
        )
        value = _bs_price(spot, strike, years, rate, sigma, call_put)
        vega = spot * math.sqrt(years) * math.exp(-d1 * d1 / 2) / math.sqrt(2 * math.pi)
        if vega < 1e-8:
            break
        sigma = max(0.01, min(3.0, sigma - (value - price) / vega))
    return sigma


def _cffex_option_daily(date: pd.Timestamp) -> pd.DataFrame:
    import xml.etree.ElementTree as element_tree

    import requests

    def fetch() -> pd.DataFrame:
        url = (
            "http://www.cffex.com.cn/sj/hqsj/rtj/"
            f"{date.strftime('%Y%m')}/{date.strftime('%d')}/index.xml"
        )
        response = requests.get(url, timeout=30)
        response.raise_for_status()
        root = element_tree.fromstring(response.content)
        return pd.DataFrame(
            [{child.tag: child.text for child in row} for row in root.findall("dailydata")]
        )

    return _cached(
        "cffex-daily-settlement",
        fetch,
        required_columns=(
            "instrumentid",
            "openprice",
            "closeprice",
            "presettlementprice",
            "settlementprice",
            "volume",
            "openinterest",
            "productid",
            "delta",
        ),
        date=date.strftime("%Y%m%d"),
    )


def _canonical_option_id(value: object) -> str:
    match = re.fullmatch(r"(?i)io(\d{4})-?([CP])-?(\d+)", str(value).strip())
    if not match:
        raise ValueError(f"invalid CFFEX IO option id: {value}")
    month, call_put, strike = match.groups()
    return f"IO{month}-{call_put.upper()}-{strike}.CFFEX"


def _option_live_quotes(ak: Any, contracts: pd.DataFrame, date: pd.Timestamp) -> pd.DataFrame:
    columns = ["option_id", "bid", "ask", "bid_size", "ask_size", "quote_observed_at"]
    today = pd.Timestamp.now(tz="Asia/Shanghai").tz_localize(None).normalize()
    if date.normalize() != today:
        return pd.DataFrame(columns=columns)
    quote_observed_at = pd.Timestamp.now(tz="Asia/Shanghai").floor("min")
    rows: list[dict[str, object]] = []
    for month in sorted(contracts["contract_month"].unique()):
        raw = _cached(
            "io-live-chain",
            lambda month=month: ak.option_cffex_hs300_spot_sina(symbol=f"io{month}"),
            required_columns=(
                "看涨合约-标识",
                "看涨合约-买价",
                "看涨合约-卖价",
                "看跌合约-标识",
                "看跌合约-买价",
                "看跌合约-卖价",
            ),
            month=month,
            quote_observed_at=quote_observed_at.isoformat(),
        )
        for side in ("看涨", "看跌"):
            for _, item in raw.iterrows():
                rows.append(
                    {
                        "option_id": _canonical_option_id(item[f"{side}合约-标识"]),
                        "bid": pd.to_numeric(item[f"{side}合约-买价"]),
                        "ask": pd.to_numeric(item[f"{side}合约-卖价"]),
                        "bid_size": pd.to_numeric(item.get(f"{side}合约-买量", 0)),
                        "ask_size": pd.to_numeric(item.get(f"{side}合约-卖量", 0)),
                        "quote_observed_at": quote_observed_at,
                    }
                )
    return pd.DataFrame(rows, columns=columns).drop_duplicates("option_id", keep="last")


def _during_cffex_day_session(timestamp: pd.Timestamp) -> bool:
    local = timestamp.tz_convert("Asia/Shanghai") if timestamp.tzinfo else timestamp.tz_localize(
        "Asia/Shanghai"
    )
    minute = local.hour * 60 + local.minute
    return local.weekday() < 5 and (
        9 * 60 + 30 <= minute <= 11 * 60 + 30 or 13 * 60 <= minute <= 15 * 60
    )


def capture_option_quote_snapshot() -> pd.DataFrame:
    """Capture one complete, in-session IO level-1 snapshot into the audited cache."""
    observed_at = pd.Timestamp.now(tz="Asia/Shanghai").floor("min")
    if not _during_cffex_day_session(observed_at):
        raise RuntimeError("IO quote snapshots may only be captured during the CFFEX day session")
    ak = _ak()
    trade_date = observed_at.tz_localize(None).normalize()
    metadata = _cached(
        "cffex-contract-info",
        lambda: ak.futures_contract_info_cffex(date=trade_date.strftime("%Y%m%d")),
        required_columns=("合约代码", "上市日", "最后交易日", "品种", "查询交易日"),
        date=trade_date.strftime("%Y%m%d"),
    )
    contracts = metadata[metadata["品种"].astype(str).str.upper().eq("IO")].copy()
    if contracts.empty:
        raise RuntimeError(f"CFFEX returned no listed IO contracts for {trade_date.date()}")
    contracts["option_id"] = contracts["合约代码"].map(_canonical_option_id)
    parsed = contracts["option_id"].str.extract(
        r"IO(?P<contract_month>\d{4})-(?P<call_put>[CP])-(?P<strike>\d+)"
    )
    contracts = pd.concat(
        [contracts[["option_id"]].reset_index(drop=True), parsed.reset_index(drop=True)], axis=1
    )
    contracts["strike"] = pd.to_numeric(contracts["strike"])
    quotes = _option_live_quotes(ak, contracts, trade_date)
    snapshot = contracts.merge(quotes, on="option_id", how="left")
    executable = (
        snapshot["bid"].gt(0)
        & snapshot["ask"].gt(snapshot["bid"])
        & snapshot["quote_observed_at"].notna()
    )
    if not executable.all():
        missing = snapshot.loc[~executable, "option_id"].head(5).tolist()
        raise RuntimeError(
            f"IO snapshot is incomplete: {int(executable.sum())}/{len(snapshot)}; missing {missing}"
        )
    snapshot["trade_date"] = trade_date
    snapshot["has_executable_quote"] = True
    return _with_provenance(
        snapshot,
        objective="12",
        datasets=("futures_contract_info_cffex", "option_cffex_hs300_spot_sina"),
        observed=(
            "trade_date",
            "option_id",
            "contract_month",
            "call_put",
            "strike",
            "bid",
            "ask",
            "bid_size",
            "ask_size",
            "quote_observed_at",
        ),
        derived=("has_executable_quote",),
        policies=("capture is permitted only during the CFFEX day trading session",),
    )


def _government_yield_curve(ak: Any, start: str, end: str) -> pd.DataFrame:
    required = ("曲线名称", "日期", "3月", "6月", "1年")
    lookback = (pd.Timestamp(start) - pd.Timedelta(days=14)).strftime("%Y%m%d")
    raw = _cached(
        "china-government-yield-curve",
        lambda: ak.bond_china_yield(start_date=lookback, end_date=end),
        required_columns=required,
        start=lookback,
        end=end,
    )
    result = raw[raw["曲线名称"].astype(str).eq("中债国债收益率曲线")].rename(
        columns={"日期": "rate_date", "3月": "curve_3m", "6月": "curve_6m", "1年": "curve_1y"}
    )
    result = result[["rate_date", "curve_3m", "curve_6m", "curve_1y"]].copy()
    result["rate_date"] = (
        pd.to_datetime(result["rate_date"]).dt.normalize().astype("datetime64[ns]")
    )
    for column in ("curve_3m", "curve_6m", "curve_1y"):
        result[column] = pd.to_numeric(result[column], errors="coerce") / 100
    result = result.dropna().sort_values("rate_date").drop_duplicates("rate_date")
    if result.empty:
        raise RuntimeError(f"ChinaBond returned no government yield curve for {start}..{end}")
    return result


def option_volatility(start: str, end: str) -> pd.DataFrame:
    ak = _ak()
    daily_rows: list[pd.DataFrame] = []
    metadata_rows: list[pd.DataFrame] = []
    for date in _cn_sessions(start, end):
        daily = _cffex_option_daily(date)
        daily = daily[daily["productid"].astype(str).str.upper().eq("IO")].copy()
        if daily.empty:
            continue
        metadata = _cached(
            "cffex-contract-info",
            lambda date=date: ak.futures_contract_info_cffex(date=date.strftime("%Y%m%d")),
            required_columns=("合约代码", "上市日", "最后交易日", "品种", "查询交易日"),
            date=date.strftime("%Y%m%d"),
        )
        daily["trade_date"] = date
        daily_rows.append(daily)
        metadata_rows.append(metadata[metadata["品种"].astype(str).str.upper().eq("IO")])
    if not daily_rows:
        raise RuntimeError(f"CFFEX returned no IO settlement chain for {start}..{end}")
    raw = pd.concat(daily_rows, ignore_index=True)
    metadata = pd.concat(metadata_rows, ignore_index=True)
    raw["option_id"] = raw["instrumentid"].map(_canonical_option_id)
    metadata["option_id"] = metadata["合约代码"].map(_canonical_option_id)
    metadata = metadata.rename(columns={"上市日": "list_date", "最后交易日": "expiry"})
    metadata["list_date"] = pd.to_datetime(metadata["list_date"]).dt.normalize()
    metadata["expiry"] = pd.to_datetime(metadata["expiry"]).dt.normalize()
    metadata = metadata[["option_id", "list_date", "expiry"]].drop_duplicates("option_id")
    underlying = _cached(
        "index-daily",
        lambda: ak.stock_zh_index_daily(symbol="sh000300"),
        required_columns=("date", "close"),
        symbol="sh000300",
    )
    spot = pd.Series(
        pd.to_numeric(underlying["close"]).to_numpy(),
        index=pd.to_datetime(underlying["date"]).dt.normalize(),
    )
    frame = pd.DataFrame(
        {
            "trade_date": (
                pd.to_datetime(raw["trade_date"]).dt.normalize().astype("datetime64[ns]")
            ),
            "option_id": raw["option_id"],
            "open": pd.to_numeric(raw["openprice"], errors="coerce"),
            "close": pd.to_numeric(raw["closeprice"], errors="coerce"),
            "pre_settle": pd.to_numeric(raw["presettlementprice"], errors="coerce"),
            "settle": pd.to_numeric(raw["settlementprice"], errors="coerce"),
            "volume": pd.to_numeric(raw["volume"]),
            "open_interest": pd.to_numeric(raw["openinterest"]),
            "exchange_delta": pd.to_numeric(raw["delta"], errors="coerce"),
        }
    ).merge(metadata, on="option_id", how="left")
    frame["spot"] = frame["trade_date"].map(spot)
    parsed = frame["option_id"].str.extract(
        r"IO(?P<contract_month>\d{4})-(?P<call_put>[CP])-(?P<strike>\d+)"
    )
    frame = pd.concat([frame, parsed], axis=1)
    frame["strike"] = pd.to_numeric(frame["strike"])
    frame["days_to_expiry"] = (frame["expiry"] - frame["trade_date"]).dt.days
    frame = frame[frame["days_to_expiry"] >= 0].dropna(
        subset=["open", "close", "pre_settle", "settle", "spot", "list_date", "expiry"]
    )
    frame = pd.merge_asof(
        frame.sort_values("trade_date"),
        _government_yield_curve(ak, start, end),
        left_on="trade_date",
        right_on="rate_date",
        direction="backward",
    )
    frame["rate_tenor"] = pd.cut(
        frame["days_to_expiry"],
        bins=[-1, 92, 183, float("inf")],
        labels=["3M", "6M", "1Y"],
    ).astype(str)
    curve_columns = {"3M": "curve_3m", "6M": "curve_6m", "1Y": "curve_1y"}
    frame["risk_free_rate"] = [
        frame.at[index, curve_columns[value]] for index, value in frame["rate_tenor"].items()
    ]
    years = (frame["days_to_expiry"] / 365).clip(lower=1 / 365)
    frame["implied_vol"] = [
        _implied_vol(float(p), float(s), float(k), float(y), float(r), str(cp))
        for p, s, k, y, r, cp in zip(
            frame["settle"],
            frame["spot"],
            frame["strike"],
            years,
            frame["risk_free_rate"],
            frame["call_put"],
        )
    ]
    spot_vol = spot.sort_index().pct_change().rolling(20).std() * math.sqrt(252)
    frame["realized_vol"] = frame["trade_date"].map(spot_vol)
    d1 = (
        np.log(frame["spot"] / frame["strike"])
        + (frame["risk_free_rate"] + frame["implied_vol"] ** 2 / 2) * years
    ) / (
        frame["implied_vol"] * np.sqrt(years)
    )
    call_delta = d1.map(_norm_cdf)
    frame["delta"] = np.where(frame["call_put"].eq("C"), call_delta, call_delta - 1)
    frame["gamma"] = np.exp(-(d1**2) / 2) / (
        frame["spot"] * frame["implied_vol"] * np.sqrt(years) * math.sqrt(2 * math.pi)
    )
    frame["vega"] = frame["spot"] * np.sqrt(years) * np.exp(-(d1**2) / 2) / math.sqrt(2 * math.pi)
    frame["multiplier"] = 100
    quote_date = frame["trade_date"].max()
    frame = frame.merge(_option_live_quotes(ak, frame, quote_date), on="option_id", how="left")
    quote_columns = ["bid", "ask", "bid_size", "ask_size", "quote_observed_at"]
    frame.loc[frame["trade_date"] != quote_date, quote_columns] = np.nan
    quote_time = pd.to_datetime(frame["quote_observed_at"], utc=True).dt.tz_convert(
        "Asia/Shanghai"
    )
    quote_minute = quote_time.dt.hour * 60 + quote_time.dt.minute
    quote_during_session = quote_minute.between(9 * 60 + 30, 11 * 60 + 30) | quote_minute.between(
        13 * 60, 15 * 60
    )
    frame["has_executable_quote"] = (
        frame["bid"].gt(0)
        & frame["ask"].gt(frame["bid"])
        & frame["quote_observed_at"].notna()
        & quote_time.dt.tz_localize(None).dt.normalize().eq(frame["trade_date"])
        & quote_during_session.fillna(False)
    )
    frame["known_at"] = _known(frame["trade_date"])
    frame = frame.dropna(
        subset=["implied_vol", "realized_vol", "delta", "gamma", "vega", "risk_free_rate"]
    )
    result = frame[
        [
            "trade_date",
            "option_id",
            "contract_month",
            "call_put",
            "strike",
            "list_date",
            "expiry",
            "days_to_expiry",
            "multiplier",
            "open",
            "close",
            "pre_settle",
            "settle",
            "volume",
            "open_interest",
            "bid",
            "ask",
            "bid_size",
            "ask_size",
            "quote_observed_at",
            "has_executable_quote",
            "spot",
            "rate_date",
            "curve_3m",
            "curve_6m",
            "curve_1y",
            "rate_tenor",
            "risk_free_rate",
            "implied_vol",
            "realized_vol",
            "exchange_delta",
            "delta",
            "gamma",
            "vega",
            "known_at",
        ]
    ]
    return _with_provenance(
        result,
        objective="12",
        datasets=(
            "CFFEX official daily settlement XML",
            "futures_contract_info_cffex",
            "option_cffex_hs300_spot_sina",
            "stock_zh_index_daily",
            "bond_china_yield",
            "CFFEX IO contract specification",
        ),
        observed=(
            "trade_date",
            "option_id",
            "list_date",
            "expiry",
            "open",
            "close",
            "pre_settle",
            "settle",
            "volume",
            "open_interest",
            "bid",
            "ask",
            "bid_size",
            "ask_size",
            "quote_observed_at",
            "spot",
            "rate_date",
            "curve_3m",
            "curve_6m",
            "curve_1y",
            "exchange_delta",
        ),
        nullable_observed=(
            "bid",
            "ask",
            "bid_size",
            "ask_size",
            "quote_observed_at",
            "exchange_delta",
        ),
        derived=(
            "contract_month",
            "call_put",
            "strike",
            "days_to_expiry",
            "multiplier",
            "has_executable_quote",
            "rate_tenor",
            "risk_free_rate",
            "implied_vol",
            "realized_vol",
            "delta",
            "gamma",
            "vega",
            "known_at",
        ),
        policies=(
            "the complete CFFEX-listed IO chain is loaded for every requested exchange session",
            "settlement and pre-settlement are official observations; multiplier=100 is a contract specification",
            "ChinaBond government 3M/6M/1Y tenor is selected from actual days to expiry",
            "bid/ask is a live snapshot only; a historical trade without an observed quote must fail closed",
        ),
    )
