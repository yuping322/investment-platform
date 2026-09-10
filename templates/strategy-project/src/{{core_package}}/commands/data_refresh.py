from __future__ import annotations

import argparse
import json

from ..artifacts import exit_code_for
from ..workflows import data_refresh as data_refresh_workflow
from ._common import add_common_arguments, emit_plan, project_root, resolve_app_config


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate or verify an immutable data release")
    add_common_arguments(parser)
    args = parser.parse_args(argv)

    config, merged, sources = resolve_app_config(args)
    root = project_root()

    if args.plan:
        plan = data_refresh_workflow.plan(config=config)
        return emit_plan(
            command="data-refresh", config=config, resolved_config=merged, sources=sources,
            trade_date=None, stages=["fetch", "normalize", "validate", "publish"],
            targets=[f"{config.paths.data_root}/releases/{plan['release_id']}/"],
        )

    result = data_refresh_workflow.run(project_root=root, config=config)
    print(json.dumps({
        "status": result.status.value, "release_id": result.release_id, "path": result.path,
        "reason": result.reason,
    }))
    return exit_code_for(result.status)


if __name__ == "__main__":
    raise SystemExit(main())
