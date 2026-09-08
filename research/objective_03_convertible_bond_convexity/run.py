from __future__ import annotations

import json

from .project import generate_targets, make_fixture, prepare_data, run_backtest, summarize
from research.real_data.runner import load_objective_data, parse_objective_args


def main() -> int:
    args = parse_objective_args("03")
    data = prepare_data(make_fixture()) if args.fixture else load_objective_data("03", args.start, args.end)
    output = summarize(run_backtest(data, generate_targets(data)))
    output["data_mode"] = "fixture" if args.fixture else "real"
    print(json.dumps(output, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
