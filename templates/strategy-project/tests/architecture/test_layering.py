"""Static layering rules (docs §9.3, §18.1).

These scan actual installed source (works for both an editable/source
install and a wheel install, since both expose real filesystem paths via
importlib) rather than trying to trigger a runtime ImportError, so a
violation is caught even if no test happens to exercise the bad path.
"""

from __future__ import annotations

import ast
import importlib.util
from pathlib import Path

CORE = "{{core_package}}"
EXT = "{{extension_package}}"


def _package_py_files(dotted_name: str) -> list[Path]:
    spec = importlib.util.find_spec(dotted_name)
    assert spec is not None, f"cannot find package {dotted_name!r}"
    locations = spec.submodule_search_locations
    assert locations, f"{dotted_name!r} is not a package"
    files: list[Path] = []
    for location in locations:
        files.extend(sorted(Path(location).rglob("*.py")))
    return files


def _imported_names(py_file: Path) -> set[str]:
    tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                names.add(alias.name)
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module)
    return names


def _module_dotted_name(py_file: Path, package_root: Path, package_dotted: str) -> str:
    rel = py_file.relative_to(package_root).with_suffix("")
    parts = [package_dotted, *rel.parts]
    if parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts)


def test_core_never_imports_extension() -> None:
    for py_file in _package_py_files(CORE):
        imported = _imported_names(py_file)
        offenders = {name for name in imported if name == EXT or name.startswith(EXT + ".")}
        assert not offenders, f"{py_file} imports extension module(s): {offenders}"


def test_contracts_do_not_import_workflow_execution_or_review() -> None:
    forbidden_prefixes = (f"{CORE}.workflows", f"{CORE}.execution", f"{CORE}.review")
    spec = importlib.util.find_spec(f"{CORE}.contracts")
    assert spec is not None and spec.submodule_search_locations
    for location in spec.submodule_search_locations:
        for py_file in sorted(Path(location).rglob("*.py")):
            imported = _imported_names(py_file)
            offenders = {
                name for name in imported
                if any(name == prefix or name.startswith(prefix + ".") for prefix in forbidden_prefixes)
            }
            assert not offenders, f"{py_file} (contracts) imports forbidden module(s): {offenders}"


def test_strategy_implementations_never_import_execution_accounting_review_or_activation() -> None:
    forbidden_prefixes = (
        f"{CORE}.execution",
        f"{CORE}.accounting",
        f"{CORE}.review",
        f"{EXT}.activation_policies",
    )
    spec = importlib.util.find_spec(f"{EXT}.strategies")
    assert spec is not None and spec.submodule_search_locations
    for location in spec.submodule_search_locations:
        strategies_root = Path(location)
        for strategy_dir in sorted(p for p in strategies_root.iterdir() if p.is_dir()):
            if not (strategy_dir / "plugin.py").exists():
                continue  # not a strategy package (e.g. shared_utils)
            for py_file in sorted(strategy_dir.rglob("*.py")):
                imported = _imported_names(py_file)
                offenders = {
                    name for name in imported
                    if any(
                        name == prefix or name.startswith(prefix + ".")
                        for prefix in forbidden_prefixes
                    )
                }
                assert not offenders, f"{py_file} imports forbidden module(s): {offenders}"


def test_strategies_never_import_a_sibling_strategys_private_modules() -> None:
    spec = importlib.util.find_spec(f"{EXT}.strategies")
    assert spec is not None and spec.submodule_search_locations
    for location in spec.submodule_search_locations:
        strategies_root = Path(location)
        strategy_dirs = {
            p.name for p in strategies_root.iterdir()
            if p.is_dir() and (p / "plugin.py").exists()
        }
        for strategy_dir_name in sorted(strategy_dirs):
            strategy_dir = strategies_root / strategy_dir_name
            for py_file in sorted(strategy_dir.rglob("*.py")):
                imported = _imported_names(py_file)
                for other in strategy_dirs - {strategy_dir_name}:
                    prefix = f"{EXT}.strategies.{other}"
                    offenders = {
                        name for name in imported
                        if name == prefix or name.startswith(prefix + ".")
                    }
                    assert not offenders, (
                        f"{py_file} (strategy {strategy_dir_name!r}) imports sibling "
                        f"strategy {other!r}: {offenders}"
                    )


def test_review_never_imports_strategies_or_discovery_load_implementation() -> None:
    spec = importlib.util.find_spec(f"{CORE}.review")
    assert spec is not None and spec.submodule_search_locations
    for location in spec.submodule_search_locations:
        for py_file in sorted(Path(location).rglob("*.py")):
            imported = _imported_names(py_file)
            offenders = {
                name for name in imported
                if name.startswith(f"{EXT}.strategies") or name == f"{CORE}.discovery"
            }
            assert not offenders, f"{py_file} (review) imports {offenders}"


def test_no_adjacent_repo_path_hacks() -> None:
    forbidden_tokens = ("sys.path", "runpy", "investment-platform", "PYTHONPATH")
    for dotted in (CORE, EXT):
        for py_file in _package_py_files(dotted):
            text = py_file.read_text(encoding="utf-8")
            for token in forbidden_tokens:
                assert token not in text, f"{py_file} contains forbidden token {token!r}"
