from __future__ import annotations

import json

from .backtest import run_backtest
from .data import make_fixture, prepare_data
from .report import summarize
from .strategy import generate_targets
from research.real_data.runner import load_objective_data, parse_objective_args


def main() -> int:
    args = parse_objective_args("04")
    data = prepare_data(make_fixture()) if args.fixture else load_objective_data("04", args.start, args.end)
    output = summarize(run_backtest(data, generate_targets(data)))
    output["data_mode"] = "fixture" if args.fixture else "real"
    print(json.dumps(output, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
