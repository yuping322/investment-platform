"""Capture an audited, in-session snapshot of the complete listed CFFEX IO chain."""

from __future__ import annotations

import argparse
import json

from research.real_data.akshare_backend import cache_settings, capture_option_quote_snapshot
from research.real_data.quality import describe_real_data, validate_real_data


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refresh", action="store_true", help="force a new provider request")
    args = parser.parse_args()
    with cache_settings(refresh=args.refresh, ttl_hours=0):
        snapshot = capture_option_quote_snapshot()
    validate_real_data(snapshot, "12")
    evidence = describe_real_data(snapshot)
    evidence.update(
        {
            "contracts": int(snapshot["option_id"].nunique()),
            "months": sorted(snapshot["contract_month"].unique().tolist()),
            "bid_ask_complete": bool(snapshot["has_executable_quote"].all()),
        }
    )
    print(json.dumps(evidence, ensure_ascii=False, indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
