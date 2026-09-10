from __future__ import annotations

import json

from research.real_data.runner import add_data_evidence, load_objective_data, parse_objective_args
from research.testing.fixtures import make_fixture

from .backtest import run_backtest
from .data import prepare_data
from .report import summarize
from .strategy import generate_targets


def main() -> int:
    args = parse_objective_args("10")
    data = (
        prepare_data(make_fixture("10"))
        if args.fixture
        else load_objective_data(
            "10", args.start, args.end, refresh=args.refresh, cache_ttl_hours=args.cache_ttl_hours
        )
    )
    output = summarize(run_backtest(data, generate_targets(data)))
    add_data_evidence(output, data, fixture=args.fixture)
    print(json.dumps(output, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
