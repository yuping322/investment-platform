"""Shared CLI plumbing. Command modules only parse args and assemble
dependencies; the fixed stage order lives in workflows (docs §10).
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from ..artifacts import canonical_json, sha256_json
from ..config import AppConfig, config_payload, resolve


def add_common_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--profile", default="default", help="named business profile")
    parser.add_argument(
        "--set", dest="set", action="append", default=[], metavar="KEY=VALUE",
        help="override an allowlisted config key",
    )
    parser.add_argument(
        "--plan", action="store_true",
        help="print the run plan and exit; zero writes to business data or state directories",
    )


def resolve_app_config(args: argparse.Namespace) -> tuple[AppConfig, dict, dict]:
    return resolve(profile_id=args.profile, sets=list(args.set))


def project_root() -> Path:
    return Path.cwd()


def generated_run_id(command: str, trade_date: str | None, config_hash: str) -> str:
    date_part = trade_date or "undated"
    return f"{command}_{date_part}_{config_hash[:12]}"


def emit_plan(
    *,
    command: str,
    config: AppConfig,
    resolved_config: dict,
    sources: dict,
    trade_date: str | None,
    stages: list[str],
    targets: list[str],
) -> int:
    """Print a run plan and return exit code 0. Never writes any file.

    This is the enforcement point for "`--plan` 必须对业务数据和状态目录零写入":
    it is a pure function from args to stdout.
    """
    payload = {
        "command": command,
        "trade_date": trade_date,
        "config_sha256": sha256_json(resolved_config),
        "config_sources": sources,
        "resolved_config": config_payload(config),
        "stages": stages,
        "would_write": targets,
    }
    print(canonical_json(payload))
    return 0


def load_json_arg(raw: str | None) -> dict:
    if raw is None:
        return {}
    return json.loads(raw)
