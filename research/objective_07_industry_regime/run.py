from __future__ import annotations

import json

from .project import generate_targets, make_fixture, prepare_data, run_backtest, summarize


def main() -> int:
    data = prepare_data(make_fixture())
    print(json.dumps(summarize(run_backtest(data, generate_targets(data))), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
