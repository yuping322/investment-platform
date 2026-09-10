"""Namespace-once registration, direct-subpackage scanning.

Mechanism (docs §8.2):

1. An extension wheel registers one strategy namespace entry point in its
   pyproject.toml (`[project.entry-points."{{core_package}}.strategies"]`).
2. core reads only that namespace entry point.
3. core scans the namespace package's *direct* child subpackages using the
   standard `pkgutil` mechanism -- it never recurses, so `helpers/`,
   `tests/`, `fixtures/` and other internal subdirectories are never
   mistaken for strategies.
4. Each direct subpackage that contains a `plugin.py` module exposing a
   module-level `DESCRIPTOR` is treated as one strategy. A subpackage
   without `plugin.py` (e.g. a shared `factor_utils` helper) is silently
   skipped -- it is not an error.
5. core builds a `(strategy_id, strategy_version)` index and rejects
   duplicates.

Adding a new strategy means adding one package under the namespace; it never
requires touching core CLI, a centralized registry, other strategies, or the
extension's pyproject.toml (the namespace entry point is registered once).

Source-mode and wheel-mode discovery use the exact same code path (Python's
own import and entry-point machinery), so the two are equivalent by
construction rather than by a separately maintained parity test.
"""

from __future__ import annotations

import importlib
import importlib.metadata
import importlib.resources
import pkgutil
from dataclasses import dataclass
from types import ModuleType

from ..contracts.strategy import StrategyPluginDescriptor, StrategyProtocol


class DuplicateStrategyError(ValueError):
    """The same (strategy_id, strategy_version) was registered twice."""


class NamespaceNotRegisteredError(ValueError):
    """No extension declares the expected namespace entry point group."""


@dataclass(frozen=True)
class DiscoveredStrategy:
    descriptor: StrategyPluginDescriptor
    package_name: str  # dotted module path of the strategy subpackage
    distribution_name: str  # the extension distribution that registered it


def namespace_group(core_package: str) -> str:
    return f"{core_package}.strategies"


def _iter_namespace_modules(core_package: str) -> list[tuple[ModuleType, str]]:
    group = namespace_group(core_package)
    eps = importlib.metadata.entry_points(group=group)
    if not eps:
        raise NamespaceNotRegisteredError(
            f"no entry point registered in group {group!r}; an extension wheel "
            f'must declare [project.entry-points."{group}"]'
        )
    modules: list[tuple[ModuleType, str]] = []
    for ep in eps:
        module = ep.load()
        if not hasattr(module, "__path__"):
            raise NamespaceNotRegisteredError(
                f"entry point {ep.name!r} in group {group!r} points at "
                f"{ep.value!r}, which is not a package"
            )
        modules.append((module, ep.dist.name if ep.dist else ep.name))
    return modules


def discover_strategies(core_package: str) -> dict[tuple[str, str], DiscoveredStrategy]:
    result: dict[tuple[str, str], DiscoveredStrategy] = {}
    for namespace_module, distribution_name in _iter_namespace_modules(core_package):
        for _finder, name, is_pkg in pkgutil.iter_modules(
            namespace_module.__path__, prefix=namespace_module.__name__ + "."
        ):
            short_name = name.rsplit(".", 1)[-1]
            if not is_pkg or short_name.startswith("_"):
                continue
            try:
                plugin_module = importlib.import_module(f"{name}.plugin")
            except ModuleNotFoundError as exc:
                if exc.name == f"{name}.plugin":
                    continue  # not a strategy package -- e.g. a shared helper package
                raise
            descriptor = getattr(plugin_module, "DESCRIPTOR", None)
            if not isinstance(descriptor, StrategyPluginDescriptor):
                raise TypeError(
                    f"{name}.plugin must expose a module-level DESCRIPTOR: "
                    f"StrategyPluginDescriptor"
                )
            descriptor.check_api_version()
            identity = descriptor.identity
            if identity in result:
                raise DuplicateStrategyError(
                    f"duplicate strategy identity {identity}: already registered from "
                    f"{result[identity].package_name}, again from {name}"
                )
            result[identity] = DiscoveredStrategy(
                descriptor=descriptor, package_name=name, distribution_name=distribution_name
            )
    return result


def load_implementation(descriptor: StrategyPluginDescriptor) -> StrategyProtocol:
    """Lazily import and instantiate a strategy's implementation factory."""
    module_path, _, factory_name = descriptor.implementation_factory.partition(":")
    if not module_path or not factory_name:
        raise ValueError(
            f"implementation_factory must be 'module:callable', got "
            f"{descriptor.implementation_factory!r}"
        )
    module = importlib.import_module(module_path)
    factory = getattr(module, factory_name)
    instance = factory()
    if not isinstance(instance, StrategyProtocol):
        raise TypeError(
            f"{descriptor.implementation_factory} did not return a StrategyProtocol "
            f"implementation"
        )
    return instance


def read_resource_text(package: str, resource: str) -> str:
    """Read a card/data-requirements resource from an installed or source tree.

    Uses importlib.resources so this works identically from a wheel/zip
    install and from a source checkout.
    """
    return importlib.resources.files(package).joinpath(resource).read_text(encoding="utf-8")


def strategy_package_source_hash(package_name: str) -> str:
    """SHA-256 over every file under one strategy package.

    Computed per strategy package: modifying strategy A must never change
    strategy B's hash. Works from both a wheel/zip install and a source
    checkout via importlib.resources' Traversable API.
    """
    import hashlib

    root = importlib.resources.files(package_name)
    digest = hashlib.sha256()
    for rel_path in sorted(_walk_resource_paths(root)):
        digest.update(rel_path.encode("utf-8"))
        target = root
        for part in rel_path.split("/"):
            target = target.joinpath(part)
        digest.update(target.read_bytes())
    return digest.hexdigest()


_HASH_EXCLUDED_DIR_NAMES = frozenset({"__pycache__", ".pytest_cache"})
_HASH_EXCLUDED_SUFFIXES = frozenset({".pyc", ".pyo"})


def _walk_resource_paths(root, prefix: str = "") -> list[str]:
    """List every file under `root`, excluding compiled-bytecode caches.

    `__pycache__` content is not source: its .pyc files embed the source
    mtime, so simply importing the package between two hash calculations
    can change bytes that have nothing to do with the strategy's actual
    code -- silently breaking "same code -> same hash".
    """
    paths: list[str] = []
    for entry in sorted(root.iterdir(), key=lambda item: item.name):
        if entry.is_dir():
            if entry.name in _HASH_EXCLUDED_DIR_NAMES:
                continue
            rel = f"{prefix}{entry.name}"
            paths.extend(_walk_resource_paths(entry, prefix=f"{rel}/"))
        else:
            if any(entry.name.endswith(suffix) for suffix in _HASH_EXCLUDED_SUFFIXES):
                continue
            paths.append(f"{prefix}{entry.name}")
    return paths
