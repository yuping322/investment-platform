"""Immutable run storage: staging + atomic publish + idempotency key +
no-overwrite (docs §10, §18.4).

Mirrors `data/store.py`'s publish discipline for the same reason: staging
must live in one flat, reserved directory rather than nested under the
published tree, because a `run_id` (like `release_id`) can legally contain
"/" and a half-written publish must never be discoverable as a real run
(see CURRENT_STATE.md fix #5, the same bug class this module must not
repeat).
"""

from __future__ import annotations

import json
from pathlib import Path
from uuid import uuid4

from . import sha256_json, stable_json

STAGING_DIR_NAME = ".staging"
_IDEMPOTENCY_FILENAME = ".idempotency.json"


class RunConflictError(ValueError):
    """A `run_id` is already published with a different idempotency key.

    The existing run is never touched when this is raised -- the caller's
    new `files`/`idempotency_payload` are simply refused.
    """


def _run_dir(project_root: Path, runs_root: str, run_id: str) -> Path:
    return project_root / runs_root / run_id


def _idempotency_path(run_dir: Path) -> Path:
    return run_dir / _IDEMPOTENCY_FILENAME


def publish(
    *,
    project_root: Path,
    runs_root: str,
    run_id: str,
    files: dict[str, str],
    idempotency_payload: dict,
) -> tuple[Path, bool]:
    """Publish one immutable run directory.

    Returns ``(published_dir, hit)``. ``hit`` is True when an identical
    ``idempotency_payload`` was already published under this ``run_id`` --
    the caller's `files` are not rewritten (docs §10: an idempotency hit is
    a no-op, never a second write). A `run_id` already published under a
    *different* idempotency key raises `RunConflictError` and leaves the
    existing run untouched -- a caller must never be able to silently
    overwrite a published run by reusing its id with different inputs.
    """
    target = _run_dir(project_root, runs_root, run_id)
    idempotency_hash = sha256_json(idempotency_payload)

    if target.exists():
        idem_path = _idempotency_path(target)
        if not idem_path.exists():
            raise RunConflictError(
                f"run_id {run_id!r} is already published without a recorded "
                f"idempotency key; refusing to publish over it"
            )
        existing_hash = json.loads(idem_path.read_text(encoding="utf-8"))["idempotency_sha256"]
        if existing_hash != idempotency_hash:
            raise RunConflictError(
                f"run_id {run_id!r} is already published with different inputs "
                f"(existing idempotency_sha256={existing_hash}, new={idempotency_hash})"
            )
        return target, True

    staging_root = project_root / runs_root / STAGING_DIR_NAME
    staging = staging_root / uuid4().hex
    staging.mkdir(parents=True, exist_ok=True)
    for relative_path, content in files.items():
        file_path = staging / relative_path
        file_path.parent.mkdir(parents=True, exist_ok=True)
        file_path.write_text(content, encoding="utf-8")
    (staging / _IDEMPOTENCY_FILENAME).write_text(
        stable_json({"idempotency_sha256": idempotency_hash}), encoding="utf-8"
    )
    target.parent.mkdir(parents=True, exist_ok=True)
    staging.rename(target)  # atomic publish
    # The now-empty `.staging/` parent is left in place on purpose (same
    # rationale as data/store.py): removing it would race with a concurrent
    # publish writing into it.
    return target, False


def load_manifest(run_dir: Path) -> dict:
    """Read back a published run's `manifest.json`."""
    return json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))


def iter_published_runs(project_root: Path, runs_root: str) -> list[Path]:
    """List every published run directory under `runs_root`, oldest first
    by directory name.

    The one place "what counts as a published run" is decided: excludes
    the reserved staging directory and anything that does not (yet) carry
    a `manifest.json` -- a half-published run must never be mistaken for a
    real one. `accounting` (position carry-forward) and `review` (the
    cross-run ledger) both read through this rather than each re-deriving
    the same filter.
    """
    root = project_root / runs_root
    if not root.exists():
        return []
    return sorted(
        child for child in root.iterdir()
        if child.is_dir() and child.name != STAGING_DIR_NAME and (child / "manifest.json").is_file()
    )


__all__ = [
    "STAGING_DIR_NAME",
    "RunConflictError",
    "iter_published_runs",
    "load_manifest",
    "publish",
]
