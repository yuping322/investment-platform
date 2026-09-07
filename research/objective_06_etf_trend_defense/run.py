from __future__ import annotations

import json

from .backtest import run_backtest
from .data import make_fixture, prepare_data
from .report import summarize
from .strategy import generate_targets


def main() -> int:
    prepared = prepare_data(make_fixture())
    targets = generate_targets(prepared)
    result = run_backtest(prepared, targets)
    print(json.dumps(summarize(result), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
