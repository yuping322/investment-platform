"""Immutable data releases and PIT-bounded views.

Data layer order (docs §13):

    strategy data requirements
        -> requirements union by selected releases
        -> provider fetch -> normalize -> validate -> PIT check
        -> immutable data release
        -> bounded data view passed to strategy

Strategies only ever see a `DataView`, never a raw provider response or a
file path. `known_at <= as_of` is the only PIT rule the template enforces by
construction: a `DataView` is built by slicing a release up to (and
including) `as_of`, so it is structurally impossible for a strategy to see a
later row.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass

import pandas as pd

MIN_WARMUP_SESSIONS = 15  # fixture window: enough for a 10-day momentum calc


@dataclass(frozen=True)
class DataRelease:
    """One immutable, content-hashed snapshot of fixture close prices."""

    release_id: str
    source: str
    source_version: str
    known_at: str  # ISO date: earliest date this version may legally be used
    content: pd.DataFrame  # index: trading day (ascending), columns: symbol
    content_sha256: str

    @staticmethod
    def build(source: str, source_version: str, known_at: str, content: pd.DataFrame) -> "DataRelease":
        payload = content.sort_index().to_csv().encode("utf-8")
        content_hash = hashlib.sha256(payload).hexdigest()
        release_id = f"{source}/{source_version}/{content_hash[:16]}"
        return DataRelease(
            release_id=release_id,
            source=source,
            source_version=source_version,
            known_at=known_at,
            content=content.sort_index(),
            content_sha256=content_hash,
        )


@dataclass(frozen=True)
class DataView:
    """A PIT-bounded slice of one release, handed to a strategy."""

    as_of: str
    closes: pd.DataFrame  # only rows with index <= as_of


class PitViolationError(ValueError):
    """The requested as_of date is not legally observable in this release."""


def is_non_trading_day(release: DataRelease, as_of: str) -> bool:
    """True when `as_of` falls inside the release's covered span but is not
    one of its sessions -- i.e. a weekend/holiday rather than a data gap.

    The release's own index is the trading calendar here. A date *outside*
    the covered span is not a non-trading day: it is missing data, and must
    stay a hard block rather than being silently skipped.
    """
    stamp = pd.Timestamp(as_of)
    if stamp in release.content.index:
        return False
    index = release.content.index
    return bool(len(index)) and index.min() <= stamp <= index.max()


def pit_check(release: DataRelease, as_of: str) -> list[str]:
    """Return reason codes for data/PIT problems; empty list means clean."""
    reasons: list[str] = []
    if pd.Timestamp(as_of) < pd.Timestamp(release.known_at):
        reasons.append("pit_known_at_missing")
    if pd.Timestamp(as_of) not in release.content.index:
        reasons.append("data_gap")
    else:
        window = release.content.loc[:as_of]
        if len(window) < MIN_WARMUP_SESSIONS:
            reasons.append("data_insufficient_window")
    return reasons


def build_bounded_view(release: DataRelease, as_of: str) -> DataView:
    reasons = pit_check(release, as_of)
    if reasons:
        raise PitViolationError(
            f"cannot build data view for as_of={as_of}: {reasons}"
        )
    return DataView(as_of=as_of, closes=release.content.loc[:as_of])
