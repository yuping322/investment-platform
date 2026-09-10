"""Immutable data release storage: publish once, select deterministically.

Formal inputs never use a mutable "latest" pointer (docs §14). Selecting a
release for a trade_date is not that: it is a deterministic function of
`known_at`/content coverage, not a floating reference that can change
meaning after the fact. If more than one release would satisfy a
trade_date, selection is refused as ambiguous rather than silently picking
one.
"""

from __future__ import annotations

import json
from pathlib import Path
from uuid import uuid4

import pandas as pd

from . import DataRelease, is_non_trading_day, pit_check

# Staging lives in one flat, reserved directory. It must never be nested
# under the published tree: `release_id` legitimately contains "/", so a
# name built from it would create intermediate directories that survive the
# rename, and a publish that died mid-write would leave a half-written
# release.json that discovery would treat as a real release.
STAGING_DIR_NAME = ".staging"


class NoMatchingReleaseError(ValueError):
    pass


class AmbiguousReleaseError(ValueError):
    pass


class ReleaseAlreadyPublishedError(ValueError):
    pass


def releases_dir(project_root: Path, data_root: str) -> Path:
    return project_root / data_root / "releases"


def publish_release(project_root: Path, data_root: str, release: DataRelease) -> Path:
    target = releases_dir(project_root, data_root) / release.release_id
    if target.exists():
        existing = json.loads((target / "release.json").read_text(encoding="utf-8"))
        if existing["content_sha256"] != release.content_sha256:
            raise ReleaseAlreadyPublishedError(
                f"release {release.release_id} already published with different content"
            )
        return target  # idempotent hit: identical content already published
    staging = releases_dir(project_root, data_root) / STAGING_DIR_NAME / uuid4().hex
    staging.mkdir(parents=True, exist_ok=True)
    release.content.to_csv(staging / "prices.csv")
    manifest = {
        "release_id": release.release_id,
        "source": release.source,
        "source_version": release.source_version,
        "known_at": release.known_at,
        "content_sha256": release.content_sha256,
        "first_date": str(release.content.index.min().date()),
        "last_date": str(release.content.index.max().date()),
    }
    (staging / "release.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True), encoding="utf-8"
    )
    target.parent.mkdir(parents=True, exist_ok=True)
    staging.rename(target)  # atomic publish
    # The now-empty `.staging/` parent is left in place on purpose: removing
    # it would race with a concurrent publish writing into it.
    return target


def load_release(path: Path) -> DataRelease:
    manifest = json.loads((path / "release.json").read_text(encoding="utf-8"))
    content = pd.read_csv(path / "prices.csv", index_col=0, parse_dates=True)
    content.index.name = "trade_date"
    return DataRelease(
        release_id=manifest["release_id"],
        source=manifest["source"],
        source_version=manifest["source_version"],
        known_at=manifest["known_at"],
        content=content,
        content_sha256=manifest["content_sha256"],
    )


def find_release_for(
    project_root: Path, data_root: str, trade_date: str, *, require_session: bool = True
) -> DataRelease:
    """Deterministically resolve the release applicable to `trade_date`.

    `require_session=False` also accepts a release whose covered span
    includes `trade_date` even though that date is not one of its sessions
    (a weekend/holiday). Callers use it to tell "this is a non-trading day"
    apart from "no usable release exists" -- the first is SKIPPED, the
    second is BLOCKED. `pit_known_at_missing` is never waived either way.
    """
    base = releases_dir(project_root, data_root)
    if not base.exists():
        raise NoMatchingReleaseError(f"no releases published under {base}")
    candidates: list[DataRelease] = []
    # release_id may contain "/" (e.g. "source/version/hash"), so a
    # published release's manifest can be nested several levels below
    # `base` -- search recursively rather than assuming one level deep.
    # Anything under the reserved staging directory is by definition not
    # published yet (it may be a half-written release from a process that
    # died mid-publish) and must never be selectable.
    for manifest_path in sorted(base.rglob("release.json")):
        if STAGING_DIR_NAME in manifest_path.relative_to(base).parts:
            continue
        release = load_release(manifest_path.parent)
        reasons = pit_check(release, trade_date)
        if not reasons:
            candidates.append(release)
        elif (
            not require_session
            and "pit_known_at_missing" not in reasons
            and is_non_trading_day(release, trade_date)
        ):
            candidates.append(release)
    if not candidates:
        raise NoMatchingReleaseError(f"no published release satisfies PIT for {trade_date}")
    if len(candidates) > 1:
        ids = [c.release_id for c in candidates]
        raise AmbiguousReleaseError(
            f"{len(candidates)} releases satisfy {trade_date}: {ids}; pass an explicit release id"
        )
    return candidates[0]
