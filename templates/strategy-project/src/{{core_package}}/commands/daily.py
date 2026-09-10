from __future__ import annotations

import argparse
import json

from ..artifacts import exit_code_for, sha256_json
from ..workflows import daily as daily_workflow
from ._common import add_common_arguments, emit_plan, generated_run_id, project_root, resolve_app_config


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Daily orchestration entry -- the only command a production scheduler may call"
    )
    parser.add_argument("--date", required=True, help="trade date, YYYY-MM-DD")
    parser.add_argument("--run-id")
    add_common_arguments(parser)
    args = parser.parse_args(argv)

    config, merged, sources = resolve_app_config(args)
    root = project_root()
    config_hash = sha256_json(merged)

    if args.plan:
        plan = daily_workflow.build_plan(config=config, trade_date=args.date)
        return emit_plan(
            command="daily", config=config, resolved_config=merged, sources=sources,
            trade_date=args.date, stages=plan["stages"],
            targets=[f"{config.paths.runs_root}/<run_id>/manifest.json"],
        )

    run_id = args.run_id or generated_run_id("daily", args.date, config_hash)
    result = daily_workflow.run(project_root=root, config=config, trade_date=args.date, run_id=run_id)
    print(json.dumps({
        "run_id": result.run_id, "status": result.status.value, "trade_date": result.trade_date,
        "manifest_path": result.manifest_path, "reason": result.reason,
        "idempotent_hit": result.idempotent_hit,
    }))
    return exit_code_for(result.status)


if __name__ == "__main__":
    raise SystemExit(main())
