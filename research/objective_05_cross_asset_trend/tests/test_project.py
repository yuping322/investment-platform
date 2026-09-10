from research.objective_05_cross_asset_trend.project import generate_targets, prepare_data
from research.testing.fixtures import make_fixture


def test_contract_metadata_is_explicit() -> None:
    data = prepare_data(make_fixture("05", 60))
    assert data["open"].gt(0).all()
    assert set(data["category"]) == {"risk", "rates"}


def test_trend_targets_have_cash_and_can_be_long_short() -> None:
    data = prepare_data(make_fixture("05", 80))
    targets = generate_targets(data, window=8)
    assert "CASH.CNY" in set(targets.instrument_id)
    assert (targets.groupby("decision_at")["target_weight"].sum().round(10) == 1).all()
    assert targets["target_weight"].ge(0).all()
