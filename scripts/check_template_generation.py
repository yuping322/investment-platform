"""Template self-test (docs strategy-project-template-system.md §18.6).

Generates at least two differently-named, different-output-model temporary
projects from templates/strategy-project/, and for each:

1. scans for leftover placeholder residue (the generator already does this,
   checked again here as a completion gate);
2. builds a venv and installs quant-core + both project wheels in editable
   mode;
3. runs the project's own pytest suite (architecture, contracts,
   integration -- including the wheel-mode discovery parity check and the
   full admission chain);
4. runs ruff over the generated source;
5. exercises the CLI: help, `daily --plan` (zero side effects), a real
   fixture data-refresh/daily/paper/review cycle, and an admission
   evaluate/verify cycle.

This is both the template's CI gate and Batch 6 "try-generation and
convergence": if it passes for two independently-named, independently-
output-modeled projects, the template's mechanisms (placeholder
substitution, namespace discovery, config layering, admission judge,
lifecycle) are demonstrated project-shape-independent, not just correct for
one fixed name.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import tempfile
import venv
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SCAFFOLD = REPO_ROOT / "scripts" / "scaffold_strategy_project.py"
TOKEN_RE = re.compile(r"\{\{[a-zA-Z_][a-zA-Z0-9_]*\}\}")

PROJECTS = [
    {
        "project_id": "proj_alpha", "core_package": "proj_alpha_core",
        "extension_package": "proj_alpha_extensions", "cli_name": "proj-alpha",
        "strategy_output_model": "target_portfolio", "asset_domain": "equity",
    },
    {
        "project_id": "proj_beta", "core_package": "proj_beta_core",
        "extension_package": "proj_beta_extensions", "cli_name": "proj-beta",
        "strategy_output_model": "signal_batch", "asset_domain": "futures",
    },
]


class CheckFailure(RuntimeError):
    pass


def run(cmd: list[str], **kwargs) -> subprocess.CompletedProcess:
    result = subprocess.run(cmd, capture_output=True, text=True, **kwargs)
    if result.returncode != 0:
        raise CheckFailure(
            f"command failed ({result.returncode}): {' '.join(cmd)}\n"
            f"--- stdout ---\n{result.stdout}\n--- stderr ---\n{result.stderr}"
        )
    return result


def generate(spec: dict, output: Path) -> None:
    args = [sys.executable, str(SCAFFOLD)]
    for key, value in spec.items():
        args += [f"--{key.replace('_', '-')}", value]
    args += ["--output", str(output)]
    run(args)


def scan_residue(project_dir: Path) -> list[str]:
    residue = []
    for path in project_dir.rglob("*"):
        if TOKEN_RE.search(str(path.relative_to(project_dir))):
            residue.append(f"path:{path}")
        if path.is_file():
            try:
                text = path.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                continue
            if TOKEN_RE.search(text):
                residue.append(f"content:{path}")
    return residue


def build_venv(venv_dir: Path) -> Path:
    venv.EnvBuilder(with_pip=True).create(venv_dir)
    return venv_dir / "bin"


def install(project_dir: Path, venv_bin: Path) -> None:
    run([str(venv_bin / "pip"), "install", "--quiet", "-e", str(project_dir),
         "-e", str(project_dir / "extensions"), "pytest", "ruff"])


def run_pytest(project_dir: Path, venv_bin: Path) -> None:
    run([str(venv_bin / "pytest"), "-q"], cwd=str(project_dir))


def run_ruff(project_dir: Path, venv_bin: Path) -> None:
    run([str(venv_bin / "ruff"), "check", "src", "extensions/src", "tests"], cwd=str(project_dir))


def exercise_cli(project_dir: Path, venv_bin: Path, spec: dict) -> None:
    cli = str(venv_bin / spec["cli_name"])
    run([cli, "daily", "--help"], cwd=str(project_dir))
    run([cli, "admission", "--help"], cwd=str(project_dir))

    plan = run([cli, "daily", "--date", "2026-02-19", "--plan"], cwd=str(project_dir))
    json.loads(plan.stdout)  # must be well-formed, zero-write JSON

    var_before = project_dir / "var"
    if var_before.exists():
        raise CheckFailure(f"--plan wrote to {var_before}")

    run([cli, "data-refresh"], cwd=str(project_dir))
    daily_result = json.loads(run([cli, "daily", "--date", "2026-02-19"], cwd=str(project_dir)).stdout)
    if daily_result["status"] != "COMPLETE":
        raise CheckFailure(f"daily run did not complete: {daily_result}")

    # A scheduler calls `daily` every calendar day: a weekend must be
    # SKIPPED (exit 0), never a hard block, and an identical rerun must hit
    # the published run instead of producing a second one.
    weekend = json.loads(run([cli, "daily", "--date", "2026-02-21"], cwd=str(project_dir)).stdout)
    if weekend["status"] != "SKIPPED":
        raise CheckFailure(f"non-trading day should be SKIPPED, got: {weekend}")

    rerun = json.loads(run([cli, "daily", "--date", "2026-02-19"], cwd=str(project_dir)).stdout)
    if rerun["status"] != "SKIPPED" or not rerun["idempotent_hit"]:
        raise CheckFailure(f"identical rerun should be a SKIPPED idempotency hit, got: {rerun}")
    if rerun["run_id"] != daily_result["run_id"]:
        raise CheckFailure(f"rerun produced a different run_id: {rerun}")

    releases_root = project_dir / "var" / "data" / "releases"
    stray_staging = [p for p in releases_root.rglob("*") if p.is_dir() and p.name.startswith(".staging-")]
    if stray_staging:
        raise CheckFailure(f"leftover staging directories after publish: {stray_staging}")

    review_result = json.loads(
        run([cli, "review", "--run-id", daily_result["run_id"]], cwd=str(project_dir)).stdout
    )
    if review_result["status"] != "COMPLETE":
        raise CheckFailure(f"review did not read back COMPLETE: {review_result}")

    evaluate_result = json.loads(
        run([cli, "admission", "evaluate", "--strategy-id", "fixture_momentum",
             "--strategy-version", "v1", "--trade-date", "2026-02-19"], cwd=str(project_dir)).stdout
    )
    verify_result = json.loads(
        run([cli, "admission", "verify", "--freeze-id", evaluate_result["freeze_id"]],
            cwd=str(project_dir)).stdout
    )
    if verify_result["status"] != "COMPLETE":
        raise CheckFailure(f"admission verify did not find its own freeze: {verify_result}")


def check_one(spec: dict, workdir: Path) -> None:
    project_dir = workdir / spec["project_id"]
    print(f"[{spec['project_id']}] generating ({spec['strategy_output_model']}) ...")
    generate(spec, project_dir)

    residue = scan_residue(project_dir)
    if residue:
        raise CheckFailure(f"[{spec['project_id']}] leftover placeholders: {residue}")

    print(f"[{spec['project_id']}] building venv ...")
    venv_bin = build_venv(workdir / f"{spec['project_id']}-venv")
    install(project_dir, venv_bin)

    print(f"[{spec['project_id']}] pytest ...")
    run_pytest(project_dir, venv_bin)

    print(f"[{spec['project_id']}] ruff ...")
    run_ruff(project_dir, venv_bin)

    print(f"[{spec['project_id']}] CLI + fixture chain + admission ...")
    exercise_cli(project_dir, venv_bin, spec)

    print(f"[{spec['project_id']}] OK")


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="strategy-project-selftest-") as tmp:
        workdir = Path(tmp)
        try:
            for spec in PROJECTS:
                check_one(spec, workdir)
        except CheckFailure as exc:
            print(str(exc), file=sys.stderr)
            return 1
    print(f"template self-test passed for {len(PROJECTS)} generated projects")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
