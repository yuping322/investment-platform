"""`--plan` must not touch business data or state directories (docs §18.3).

Runs each planning-capable command with `--plan` from an empty working
directory and asserts nothing at all appeared on disk -- not just that the
configured `var/` roots are absent, since a zero-write claim that only
checks the paths we remembered to look at is not a zero-write claim.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from {{core_package}} import cli

PLAN_INVOCATIONS = [
    ("daily", ["daily", "--date", "2026-02-19", "--plan"]),
    ("paper", ["paper", "--date", "2026-02-19", "--plan"]),
    ("data-refresh", ["data-refresh", "--plan"]),
    ("review", ["review", "--run-id", "does_not_exist", "--plan"]),
    (
        "admission evaluate",
        ["admission", "evaluate", "--strategy-id", "fixture_momentum",
         "--strategy-version", "v1", "--trade-date", "2026-02-19", "--plan"],
    ),
    (
        "admission freeze",
        ["admission", "freeze", "--strategy-id", "fixture_momentum",
         "--strategy-version", "v1", "--trade-date", "2026-02-19", "--plan"],
    ),
    (
        "admission lockbox",
        ["admission", "lockbox", "--strategy-id", "fixture_momentum",
         "--strategy-version", "v1", "--reason", "planning", "--plan"],
    ),
]


@pytest.mark.parametrize("label,argv", PLAN_INVOCATIONS, ids=[item[0] for item in PLAN_INVOCATIONS])
def test_plan_writes_nothing(label: str, argv: list[str], tmp_path: Path, capsys, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    before = sorted(os.listdir(tmp_path))
    assert before == []

    exit_code = cli.main(argv)

    assert exit_code == 0, f"{label} --plan should exit 0"
    assert sorted(os.listdir(tmp_path)) == [], f"{label} --plan wrote to the working directory"

    printed = capsys.readouterr().out.strip()
    assert printed, f"{label} --plan printed nothing"
    json.loads(printed)  # a plan must be machine-readable
