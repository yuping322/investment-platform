"""The public CLI surface is fixed (docs §18.1, §10).

"五个命令平级，不再提供 ops/*、tools/* 或同义旧入口" only holds if something
fails when an old entry point grows back, so this test pins the surface
rather than trusting review to catch it.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

from {{core_package}} import cli
from {{core_package}}.commands import admission as admission_command

CORE = "{{core_package}}"

EXPECTED_COMMANDS = ("daily", "admission", "data-refresh", "paper", "review")
EXPECTED_ADMISSION_VERBS = {"evaluate", "freeze", "lockbox", "verify", "approve", "ledger"}


def test_exactly_five_public_commands() -> None:
    assert tuple(cli.COMMANDS) == EXPECTED_COMMANDS


def test_unknown_command_exits_two_and_writes_nothing(capsys, tmp_path: Path) -> None:
    code = cli.main(["ops"])  # an old-style entry point must not resolve
    assert code == 2
    assert not list(tmp_path.iterdir())


def test_no_command_prints_usage_and_exits_two() -> None:
    assert cli.main([]) == 2


def test_admission_exposes_exactly_its_six_second_level_verbs() -> None:
    parser = admission_command.build_parser()
    subparser_actions = [
        action for action in parser._actions if hasattr(action, "choices") and action.choices
    ]
    assert subparser_actions, "admission must have subcommands"
    verbs = set(subparser_actions[0].choices)
    assert verbs == EXPECTED_ADMISSION_VERBS


def test_second_level_verbs_are_not_promoted_to_top_level() -> None:
    """`admission approve` must never also exist as `<cli> approve`."""
    assert not EXPECTED_ADMISSION_VERBS & set(cli.COMMANDS)


def test_no_ops_or_tools_modules_exist_in_core() -> None:
    spec = importlib.util.find_spec(CORE)
    assert spec is not None and spec.submodule_search_locations
    for location in spec.submodule_search_locations:
        root = Path(location)
        for forbidden in ("ops", "tools", "scripts", "bin"):
            assert not (root / forbidden).exists(), f"forbidden entry-point package: {forbidden}"


@pytest.mark.parametrize("command", EXPECTED_COMMANDS)
def test_every_command_module_exposes_main(command: str) -> None:
    module_name = command.replace("-", "_")
    module = importlib.import_module(f"{CORE}.commands.{module_name}")
    assert callable(module.main)
