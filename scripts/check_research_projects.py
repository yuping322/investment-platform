"""Static smoke checks for the twelve research projects.

This checks repository organization and the real-data entrypoint contract.
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RESEARCH = ROOT / "research"
EXPECTED = [
    "objective_01_stock_mean_reversion",
    "objective_02_index_futures_basis",
    "objective_03_convertible_bond_convexity",
    "objective_04_quality_shareholder_return",
    "objective_05_cross_asset_trend",
    "objective_06_etf_trend_defense",
    "objective_07_industry_regime",
    "objective_08_fund_discount",
    "objective_09_intraday_seasonality",
    "objective_10_information_diffusion",
    "objective_11_ah_relative_value",
    "objective_12_option_volatility",
]


def main() -> int:
    required = ("README.md", "config.yaml", "decision.md", "run.py", "tests/__init__.py")
    missing = [
        f"{name}/{relative}"
        for name in EXPECTED
        for relative in required
        if not (RESEARCH / name / relative).exists()
    ]
    if missing:
        raise SystemExit(f"missing project charters: {', '.join(missing)}")
    real_entrypoint_missing = [
        name
        for name in EXPECTED
        if "load_objective_data" not in (RESEARCH / name / "run.py").read_text(encoding="utf-8")
        or "parse_objective_args" not in (RESEARCH / name / "run.py").read_text(encoding="utf-8")
    ]
    if real_entrypoint_missing:
        raise SystemExit(
            f"run.py must expose real data entrypoint: {', '.join(real_entrypoint_missing)}"
        )
    mixed_fixture_code = [
        str(path.relative_to(RESEARCH))
        for name in EXPECTED
        for path in (RESEARCH / name).glob("*.py")
        if "def make_fixture" in path.read_text(encoding="utf-8")
    ]
    if mixed_fixture_code:
        raise SystemExit(
            "synthetic fixture code must stay in research/testing: " + ", ".join(mixed_fixture_code)
        )
    non_real_configs = [
        name
        for name in EXPECTED
        if "data_mode: real_required"
        not in (RESEARCH / name / "config.yaml").read_text(encoding="utf-8")
    ]
    if non_real_configs:
        raise SystemExit(f"config must require real data: {', '.join(non_real_configs)}")
    print(f"research project charters: {len(EXPECTED)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
