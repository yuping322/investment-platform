from __future__ import annotations

import json

from .backtest import run_backtest
from .data import make_fixture, prepare_data
from .report import summarize
from .strategy import generate_targets
from research.real_data.runner import load_objective_data, parse_objective_args


def main() -> int:
    args = parse_objective_args("01")
    prepared = prepare_data(make_fixture()) if args.fixture else load_objective_data("01", args.start, args.end)
    result = run_backtest(prepared, generate_targets(prepared))
    output = summarize(result)
    output["data_mode"] = "fixture" if args.fixture else "real"
    print(json.dumps(output, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
