from __future__ import annotations

import argparse
import json

from ..workflows import review as review_workflow
from ._common import add_common_arguments, project_root, resolve_app_config


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Read-only review of a published run -- never calls strategy code"
    )
    parser.add_argument("--run-id", required=True)
    add_common_arguments(parser)
    args = parser.parse_args(argv)

    config, merged, sources = resolve_app_config(args)
    root = project_root()

    if args.plan:
        from ..artifacts import canonical_json, sha256_json
        from ..config import config_payload

        payload = {
            "command": "review", "run_id": args.run_id, "config_sha256": sha256_json(merged),
            "config_sources": sources, "resolved_config": config_payload(config),
            "stages": ["read_manifest"], "would_write": [],
        }
        print(canonical_json(payload))
        return 0

    try:
        summary = review_workflow.run(
            project_root=root, runs_root=config.paths.runs_root, run_id=args.run_id
        )
    except review_workflow.RunNotFoundError as exc:
        print(json.dumps({"status": "BLOCKED", "reason": str(exc)}))
        return 2

    print(json.dumps({
        "run_id": summary.run_id, "trade_date": summary.trade_date, "status": summary.status,
        "strategy_local_status": summary.strategy_local_status, "daily_pnl": summary.daily_pnl,
    }))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
