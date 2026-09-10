from research.objective_07_industry_regime.project import generate_targets, prepare_data
from research.testing.fixtures import make_fixture


def test_industry_targets_are_complete() -> None:
    data = prepare_data(make_fixture("07", 80))
    targets = generate_targets(data, window=8)
    assert (targets.groupby("decision_at")["target_weight"].sum().round(10) == 1).all()


def test_effective_date_is_later() -> None:
    data = prepare_data(make_fixture("07", 80))
    targets = generate_targets(data, window=8)
    assert (targets.effective_from > targets.decision_at).all()
