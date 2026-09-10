"""Fail-closed checks and compact lineage for real research inputs."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd


def validate_real_data(frame: pd.DataFrame, label: str) -> None:
    lineage = frame.attrs.get("real_data")
    if not isinstance(lineage, dict) or lineage.get("mode") != "real":
        raise ValueError(f"objective {label}: missing real-data provenance")
    if lineage.get("objective") != label:
        raise ValueError(f"objective {label}: provenance objective mismatch")
    observed = set(lineage.get("observed_fields", []))
    nullable_observed = set(lineage.get("nullable_observed_fields", []))
    if unknown_nullable := nullable_observed.difference(observed):
        raise ValueError(
            f"objective {label}: nullable fields are not observed: {sorted(unknown_nullable)}"
        )
    missing = observed.difference(frame.columns)
    if missing:
        raise ValueError(f"objective {label}: observed fields missing: {sorted(missing)}")
    if frame.empty:
        raise ValueError(f"objective {label}: real provider returned no usable rows")
    null_fields = sorted(
        column for column in observed - nullable_observed if frame[column].isna().any()
    )
    if null_fields:
        raise ValueError(f"objective {label}: null observed values: {null_fields}")
    numeric = frame[list(observed - nullable_observed)].select_dtypes(include=["number"])
    if not numeric.empty and not np.isfinite(numeric.to_numpy(dtype=float)).all():
        raise ValueError(f"objective {label}: non-finite observed values")


def describe_real_data(frame: pd.DataFrame) -> dict[str, Any]:
    lineage = dict(frame.attrs["real_data"])
    date_column = "trade_date" if "trade_date" in frame else "session"
    dates = pd.to_datetime(frame[date_column])
    lineage.update(
        {
            "rows": len(frame),
            "start": dates.min().isoformat(),
            "end": dates.max().isoformat(),
        }
    )
    return lineage
