from __future__ import annotations

import json

import pandas as pd
import pytest

from research.real_data import akshare_backend as backend


def test_cache_writes_metadata_and_reuses_verified_file(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(backend, "CACHE", tmp_path)
    calls = 0

    def fetch() -> pd.DataFrame:
        nonlocal calls
        calls += 1
        return pd.DataFrame({"date": ["2026-09-08"], "close": [10.0]})

    with backend.cache_settings(ttl_hours=24):
        first = backend._cached("prices", fetch, required_columns=("date", "close"), symbol="X")
        second = backend._cached("prices", fetch, required_columns=("date", "close"), symbol="X")

    assert calls == 1
    assert first.attrs["cache"]["cache_hit"] is False
    assert second.attrs["cache"]["cache_hit"] is True
    metadata = json.loads(next(tmp_path.glob("*.json")).read_text())
    assert metadata["dataset"] == "prices"
    assert metadata["fetched_at"].endswith("+00:00")
    assert metadata["rows"] == 1
    assert len(metadata["sha256"]) == 64


def test_refresh_and_zero_ttl_force_provider_fetch(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(backend, "CACHE", tmp_path)
    calls = 0

    def fetch() -> pd.DataFrame:
        nonlocal calls
        calls += 1
        return pd.DataFrame({"value": [calls]})

    backend._cached("snapshot", fetch)
    with backend.cache_settings(refresh=True):
        refreshed = backend._cached("snapshot", fetch)
    with backend.cache_settings(ttl_hours=0):
        expired = backend._cached("snapshot", fetch)

    assert calls == 3
    assert refreshed.loc[0, "value"] == 2
    assert expired.loc[0, "value"] == 3


def test_cache_checksum_corruption_fails_closed(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(backend, "CACHE", tmp_path)
    backend._cached("snapshot", lambda: pd.DataFrame({"value": [1]}))
    metadata_path = next(tmp_path.glob("*.json"))
    metadata = json.loads(metadata_path.read_text())
    metadata["sha256"] = "0" * 64
    metadata_path.write_text(json.dumps(metadata))

    with pytest.raises(ValueError, match="checksum mismatch"):
        backend._cached("snapshot", lambda: pd.DataFrame({"value": [2]}))


def test_provider_schema_is_validated_before_cache_write(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(backend, "CACHE", tmp_path)
    with pytest.raises(RuntimeError, match="missing columns"):
        backend._cached(
            "prices",
            lambda: pd.DataFrame({"date": ["2026-09-08"]}),
            required_columns=("date", "close"),
        )
    assert not list(tmp_path.glob("*.parquet"))


def test_typed_empty_provider_result_can_be_cached(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(backend, "CACHE", tmp_path)
    calls = 0

    def fetch() -> pd.DataFrame:
        nonlocal calls
        calls += 1
        return pd.DataFrame(columns=["date", "cash_dividend"])

    first = backend._cached(
        "empty-actions",
        fetch,
        required_columns=("date", "cash_dividend"),
        allow_empty=True,
    )
    second = backend._cached(
        "empty-actions",
        fetch,
        required_columns=("date", "cash_dividend"),
        allow_empty=True,
    )

    assert first.empty and second.empty
    assert calls == 1
    assert second.attrs["cache"]["cache_hit"] is True
