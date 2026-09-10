"""data-refresh workflow: publish an immutable data release.

core never imports a data source module directly; it lazily loads the
factory named by `config.data_source.factory` (injected via the business
profile). This is the same lazy "module:callable" technique discovery uses
for strategies, applied here for the single-data-source case (docs §13).
"""

from __future__ import annotations

import importlib
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from ..artifacts import RunStatus
from ..config import AppConfig
from ..contracts.data_source import ProviderResult
from ..data import DataRelease
from ..data.store import publish_release


@dataclass(frozen=True)
class DataRefreshResult:
    status: RunStatus
    release_id: str | None
    path: str | None
    reason: str | None = None


def _load_provider(factory_path: str) -> Callable[[], ProviderResult]:
    module_path, _, func_name = factory_path.partition(":")
    if not module_path or not func_name:
        raise ValueError(
            f"data_source.factory must be 'module:callable', got {factory_path!r}"
        )
    module = importlib.import_module(module_path)
    return getattr(module, func_name)


def plan(*, config: AppConfig) -> dict:
    provider = _load_provider(config.data_source.factory)
    result = provider()
    known_at = str(result.content.index.min().date())
    release = DataRelease.build(result.source_id, result.source_version, known_at, result.content)
    return {
        "release_id": release.release_id,
        "source": release.source,
        "known_at": release.known_at,
        "sessions": len(release.content),
    }


def run(*, project_root: Path, config: AppConfig) -> DataRefreshResult:
    provider = _load_provider(config.data_source.factory)
    result = provider()
    known_at = str(result.content.index.min().date())
    release = DataRelease.build(result.source_id, result.source_version, known_at, result.content)
    path = publish_release(project_root, config.paths.data_root, release)
    return DataRefreshResult(status=RunStatus.COMPLETE, release_id=release.release_id, path=str(path))
