"""Shared artifact primitives: run/strategy status vocabulary, canonical
JSON hashing, and installed-distribution introspection.

This package underpins every other layer's content-addressed identity
(evaluation freeze, decision ledger, approval records, run manifests) --
`admission`, `lifecycle`, `workflows` and `commands` all import from here,
so it must not import any of them back (docs §9.3 layering).

Historical note: this package existed in an earlier development pass but
was never committed -- the repo-root `.gitignore` had an unanchored
`artifacts/` rule that silently matched this path at any depth and excluded
it from every `git add`. The rule is now anchored to `/artifacts/` (repo
root only); see the commit that reconstructed this package.
"""

from __future__ import annotations

import hashlib
import importlib.metadata
import json
from enum import Enum
from typing import Any


class RunStatus(str, Enum):
    """A run's terminal outcome. Values are the exact strings written into
    manifests and printed by CLI commands -- do not rename without a
    schema version bump (schemas/run_manifest.schema.md).
    """

    COMPLETE = "COMPLETE"
    SKIPPED = "SKIPPED"
    BLOCKED = "BLOCKED"


class StrategyLocalStatus(str, Enum):
    """One strategy's outcome within a single run (docs §9.1). This is a
    per-strategy engineering signal, never an admission decision.
    """

    READY = "READY"
    FAILED = "FAILED"


_EXIT_CODES: dict[RunStatus, int] = {
    RunStatus.COMPLETE: 0,
    RunStatus.SKIPPED: 0,  # non-trading day or idempotency hit -- not a failure
    RunStatus.BLOCKED: 2,
}


def exit_code_for(status: RunStatus) -> int:
    """Map a RunStatus to a process exit code. Fail-closed: an unrecognized
    status (which should never happen -- RunStatus is a closed enum) exits
    non-zero rather than silently succeeding.
    """
    return _EXIT_CODES.get(status, 2)


def canonical_json(payload: dict) -> str:
    """RFC 8785/JCS-style canonical form: sorted keys, no extraneous
    whitespace, UTF-8 (non-ASCII kept literal rather than escaped) --
    matches repo-conventions.md convention #9. `sha256_json` and every
    manifest/plan printer must go through this single function so the same
    payload always serializes to the same bytes.
    """
    return json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"), default=str)


def sha256_json(payload: dict) -> str:
    """SHA-256 hex digest of a payload's canonical JSON form.

    Does not itself strip `*_hash`/`signature` fields (repo-conventions.md
    #9) -- callers that build a content identity (freeze, approval, period
    spec) are responsible for excluding those fields from what they pass
    in, the same way `admission/freeze.py::build_freeze` assembles its own
    `identity` dict rather than hashing a payload that already carries
    `freeze_id`.
    """
    return hashlib.sha256(canonical_json(payload).encode("utf-8")).hexdigest()


def installed_distributions() -> dict[str, str]:
    """Map every installed distribution's declared project name to its
    installed version, read from the real environment.

    Used as the sole source of dependency-lock and evidence-package
    provenance (docs §14 point 9, admission/freeze.py::dependency_lock_sha256)
    precisely so a hardcoded version string can never drift from what is
    actually installed -- see CURRENT_STATE.md fix #9.
    """
    result: dict[str, str] = {}
    for dist in importlib.metadata.distributions():
        name = dist.metadata.get("Name") if dist.metadata else None
        if not name:
            continue
        result[name] = dist.version
    return result


def stable_json(payload: Any) -> str:
    """Pretty-printed, sorted-key JSON for files meant to be read by a
    person (manifests, freeze records) -- distinct from `canonical_json`,
    which is compact and meant for hashing/stdout. Both sort keys the same
    way, so a human reading a persisted file and an agent hashing the same
    payload never disagree about field order.
    """
    return json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False, default=str)


__all__ = [
    "RunStatus",
    "StrategyLocalStatus",
    "canonical_json",
    "exit_code_for",
    "installed_distributions",
    "sha256_json",
    "stable_json",
]
