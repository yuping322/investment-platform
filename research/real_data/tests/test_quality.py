from __future__ import annotations

import pandas as pd
import pytest

from research.real_data import akshare_backend as backend
from research.real_data.quality import validate_real_data


def _real_frame() -> pd.DataFrame:
    frame = pd.DataFrame({"trade_date": [pd.Timestamp("2024-01-02")], "close": [10.0]})
    frame.attrs["real_data"] = {
        "mode": "real",
        "objective": "01",
        "observed_fields": ["trade_date", "close"],
    }
    return frame


def test_real_data_requires_lineage() -> None:
    with pytest.raises(ValueError, match="missing real-data provenance"):
        validate_real_data(pd.DataFrame({"close": [10.0]}), "01")


def test_real_data_rejects_missing_observation() -> None:
    frame = _real_frame()
    frame.loc[0, "close"] = float("nan")
    with pytest.raises(ValueError, match="null observed values"):
        validate_real_data(frame, "01")


def test_declared_nullable_observation_accepts_nan() -> None:
    frame = _real_frame()
    frame["bid"] = float("nan")
    frame.attrs["real_data"]["observed_fields"].append("bid")
    frame.attrs["real_data"]["nullable_observed_fields"] = ["bid"]

    validate_real_data(frame, "01")


def test_intraday_adapter_enforces_requested_date_range(monkeypatch) -> None:
    raw = pd.DataFrame(
        {
            "day": ["2026-09-01 09:35:00", "2026-09-02 09:35:00"],
            "open": [10.0, 11.0],
            "close": [10.1, 11.1],
            "volume": [100, 200],
        }
    )
    monkeypatch.setattr(backend, "_ak", lambda: object())
    monkeypatch.setattr(backend, "_cached", lambda *args, **kwargs: raw.copy())
    monkeypatch.setattr(
        backend,
        "_a_share_panel",
        lambda *args, **kwargs: pd.DataFrame({"instrument_id": ["000001.SZ"]}),
    )

    result = backend.intraday_seasonality("20260902", "20260902")

    assert result["session"].dt.strftime("%Y%m%d").unique().tolist() == ["20260902"]


def test_intraday_adapter_rejects_unavailable_range(monkeypatch) -> None:
    raw = pd.DataFrame(
        {
            "day": ["2026-09-01 09:35:00"],
            "open": [10.0],
            "close": [10.1],
            "volume": [100],
        }
    )
    monkeypatch.setattr(backend, "_ak", lambda: object())
    monkeypatch.setattr(backend, "_cached", lambda *args, **kwargs: raw.copy())
    monkeypatch.setattr(
        backend,
        "_a_share_panel",
        lambda *args, **kwargs: pd.DataFrame({"instrument_id": ["000001.SZ"]}),
    )

    with pytest.raises(ValueError, match="minute data covers"):
        backend.intraday_seasonality("20250101", "20250131")


@pytest.mark.parametrize(
    ("timestamp", "expected"),
    [
        ("2026-09-08 10:00:00+08:00", True),
        ("2026-09-08 14:30:00+08:00", True),
        ("2026-09-08 12:00:00+08:00", False),
        ("2026-09-08 22:00:00+08:00", False),
        ("2026-09-06 10:00:00+08:00", False),
    ],
)
def test_cffex_quote_capture_requires_day_session(timestamp: str, expected: bool) -> None:
    assert backend._during_cffex_day_session(pd.Timestamp(timestamp)) is expected
