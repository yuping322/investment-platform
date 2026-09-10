"""Discovery, duplicate detection, API compat, resource reading, hashing.

docs §18.2 "发现和打包测试". The duplicate/api-version cases inject a
synthetic sibling package into the already-imported `{{extension_package}}
.strategies` namespace by appending a temp directory to its `__path__` at
runtime -- this exercises the real discovery code path (pkgutil scanning a
multi-entry `__path__`) without needing a second real fixture strategy
shipped in the template.
"""

from __future__ import annotations

import importlib
import textwrap
from pathlib import Path

import pytest

from {{core_package}}.discovery import (
    DuplicateStrategyError,
    discover_strategies,
    load_implementation,
    read_resource_text,
    strategy_package_source_hash,
)
from {{core_package}}.contracts.strategy import ApiVersionError

CORE = "{{core_package}}"
EXT = "{{extension_package}}"


def test_discovers_fixture_momentum() -> None:
    found = discover_strategies(CORE)
    assert ("fixture_momentum", "v1") in found
    descriptor = found[("fixture_momentum", "v1")].descriptor
    assert descriptor.api_version == "strategy_api/1.0"


def test_shared_utils_is_not_discovered_as_a_strategy() -> None:
    found = discover_strategies(CORE)
    package_names = {info.package_name for info in found.values()}
    assert not any(name.endswith("shared_utils") for name in package_names)


def test_load_implementation_returns_a_working_strategy() -> None:
    found = discover_strategies(CORE)
    descriptor = found[("fixture_momentum", "v1")].descriptor
    strategy = load_implementation(descriptor)
    assert hasattr(strategy, "generate")


def test_read_resource_text_reads_the_strategy_card() -> None:
    found = discover_strategies(CORE)
    descriptor = found[("fixture_momentum", "v1")].descriptor
    text = read_resource_text(*descriptor.card_resource)
    assert "fixture_momentum" in text


def test_source_hash_is_stable_across_processes_despite_pycache() -> None:
    """Regression: __pycache__ content must never affect the source hash.

    Importing a package creates .pyc files whose bytes can vary run to run
    (they embed the source mtime); a hash that picks those up would report
    "strategy changed" when nothing about its actual code did.
    """
    found = discover_strategies(CORE)
    package_name = found[("fixture_momentum", "v1")].package_name
    importlib.import_module(package_name)  # ensure __pycache__ exists
    importlib.import_module(f"{package_name}.implementation")
    first = strategy_package_source_hash(package_name)
    second = strategy_package_source_hash(package_name)
    assert first == second


def test_source_hash_is_isolated_per_strategy_package(tmp_path: Path) -> None:
    """Modifying strategy A must never change strategy B's hash."""
    _write_synthetic_strategy(tmp_path, "synth_alpha", "print(1)")
    _write_synthetic_strategy(tmp_path, "synth_beta", "print(2)")
    with _appended_namespace_path(tmp_path):
        hash_alpha_before = strategy_package_source_hash(f"{EXT}.strategies.synth_alpha")
        hash_beta_before = strategy_package_source_hash(f"{EXT}.strategies.synth_beta")

        _write_synthetic_strategy(tmp_path, "synth_alpha", "print(999)")  # mutate A only
        _invalidate_caches()

        hash_alpha_after = strategy_package_source_hash(f"{EXT}.strategies.synth_alpha")
        hash_beta_after = strategy_package_source_hash(f"{EXT}.strategies.synth_beta")

    assert hash_alpha_after != hash_alpha_before
    assert hash_beta_after == hash_beta_before


def test_duplicate_strategy_identity_is_rejected(tmp_path: Path) -> None:
    _write_synthetic_strategy(
        tmp_path, "synth_dup", "print(1)", strategy_id="fixture_momentum", strategy_version="v1"
    )
    with _appended_namespace_path(tmp_path):
        with pytest.raises(DuplicateStrategyError):
            discover_strategies(CORE)


def test_incompatible_api_version_is_rejected(tmp_path: Path) -> None:
    _write_synthetic_strategy(
        tmp_path, "synth_bad_api", "print(1)", api_version="strategy_api/99.0"
    )
    with _appended_namespace_path(tmp_path):
        with pytest.raises(ApiVersionError):
            discover_strategies(CORE)


# --- helpers -----------------------------------------------------------

def _write_synthetic_strategy(
    tmp_path: Path,
    name: str,
    impl_marker: str,
    *,
    strategy_id: str | None = None,
    strategy_version: str = "v1",
    api_version: str = "strategy_api/1.0",
) -> None:
    package_dir = tmp_path / name
    package_dir.mkdir(exist_ok=True)
    (package_dir / "__init__.py").write_text("", encoding="utf-8")
    (package_dir / "plugin.py").write_text(
        textwrap.dedent(f"""
        from {CORE}.contracts.strategy import StrategyPluginDescriptor

        DESCRIPTOR = StrategyPluginDescriptor(
            strategy_id={strategy_id or name!r},
            strategy_version={strategy_version!r},
            api_version={api_version!r},
            implementation_factory="{EXT}.strategies.{name}.implementation:build",
            output_model="target_portfolio",
            card_resource=("{EXT}.strategies.{name}", "cards/v1.yaml"),
            data_requirements_resource=("{EXT}.strategies.{name}", "data_requirements/v1.yaml"),
        )
        """),
        encoding="utf-8",
    )
    (package_dir / "implementation.py").write_text(f"# {impl_marker}\n", encoding="utf-8")


class _appended_namespace_path:
    """Temporarily append tmp_path to the strategies namespace __path__.

    Submodule imports resolve through the parent package's own `__path__`,
    not `sys.path`, so this alone is enough to make a synthetic sibling
    package under tmp_path discoverable by the real discovery code path.
    """

    def __init__(self, tmp_path: Path) -> None:
        self._tmp_path = str(tmp_path)
        self._module = importlib.import_module(f"{EXT}.strategies")

    def __enter__(self) -> None:
        self._module.__path__.append(self._tmp_path)
        _invalidate_caches()

    def __exit__(self, *exc: object) -> None:
        self._module.__path__.remove(self._tmp_path)
        _invalidate_caches()


def _invalidate_caches() -> None:
    importlib.invalidate_caches()
