from __future__ import annotations

import json

from .backtest import run_backtest
from .data import make_fixture, prepare_data
from .report import summarize
from .strategy import generate_targets


def main() -> int:
    data = prepare_data(make_fixture())
    print(json.dumps(summarize(run_backtest(data, generate_targets(data))), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
