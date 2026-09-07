from research.objective_05_cross_asset_trend.project import generate_targets, make_fixture, prepare_data


def test_contract_metadata_is_explicit() -> None:
    data = prepare_data(make_fixture(60))
    assert data["multiplier"].gt(0).all()
    assert data["margin_rate"].between(0, 1).all()


def test_trend_targets_have_cash_and_can_be_long_short() -> None:
    data = prepare_data(make_fixture(80))
    targets = generate_targets(data, window=8)
    assert "CASH.CNY" in set(targets.instrument_id)
    assert (targets.groupby("decision_at")["target_weight"].sum().round(10) == 1).all()
