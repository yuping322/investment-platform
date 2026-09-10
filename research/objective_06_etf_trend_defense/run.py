from __future__ import annotations

import json

from research.real_data.runner import add_data_evidence, load_objective_data, parse_objective_args
from research.testing.fixtures import make_fixture

from .backtest import run_backtest
from .data import prepare_data
from .report import summarize
from .strategy import generate_targets


def main() -> int:
    args = parse_objective_args("06")
    prepared = (
        prepare_data(make_fixture("06"))
        if args.fixture
        else load_objective_data(
            "06", args.start, args.end, refresh=args.refresh, cache_ttl_hours=args.cache_ttl_hours
        )
    )
    targets = generate_targets(prepared)
    result = run_backtest(prepared, targets)
    output = summarize(result)
    add_data_evidence(output, prepared, fixture=args.fixture)
    print(json.dumps(output, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
