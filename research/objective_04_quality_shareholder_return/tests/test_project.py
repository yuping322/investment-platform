from __future__ import annotations

from research.objective_04_quality_shareholder_return.data import make_fixture, prepare_data
from research.objective_04_quality_shareholder_return.strategy import generate_targets


def test_future_fundamental_change_does_not_change_prior_target() -> None:
    base = prepare_data(make_fixture(100))
    changed = base.copy()
    changed.loc[changed["trade_date"] > changed["trade_date"].min() + (changed["trade_date"].max() - changed["trade_date"].min()) * 0.7, "quality"] += 100
    first = generate_targets(base)
    second = generate_targets(changed)
    cutoff = sorted(first["decision_at"].unique())[2]
    assert first[first["decision_at"] <= cutoff].reset_index(drop=True).equals(second[second["decision_at"] <= cutoff].reset_index(drop=True))


def test_targets_are_complete() -> None:
    data = prepare_data(make_fixture(100))
    targets = generate_targets(data)
    assert (targets.groupby("decision_at")["target_weight"].sum().round(10) == 1).all()
