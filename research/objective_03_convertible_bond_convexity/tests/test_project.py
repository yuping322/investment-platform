from research.objective_03_convertible_bond_convexity.project import generate_targets, prepare_data
from research.testing.fixtures import make_fixture


def test_callable_bond_is_not_selected() -> None:
    data = prepare_data(make_fixture("03", 80))
    targets = generate_targets(data)
    late = targets[
        targets["decision_at"]
        >= data["trade_date"].max() - (data["trade_date"].max() - data["trade_date"].min()) * 0.15
    ]
    assert not ((late["instrument_id"] == "CB.00") & (late["target_weight"] > 0)).any()


def test_complete_targets_and_time_order() -> None:
    data = prepare_data(make_fixture("03", 80))
    targets = generate_targets(data)
    assert (targets.groupby("decision_at")["target_weight"].sum().round(10) == 1).all()
    assert (targets.effective_from > targets.decision_at).all()
