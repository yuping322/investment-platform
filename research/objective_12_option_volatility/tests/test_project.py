from research.objective_12_option_volatility.project import generate_targets, make_fixture, prepare_data


def test_option_risk_fields_and_quotes_are_valid() -> None:
    data = prepare_data(make_fixture(50))
    assert data["ask"].ge(data["bid"]).all()
    assert data[["delta", "gamma", "vega", "margin"]].notna().all().all()


def test_option_target_is_limited() -> None:
    data = prepare_data(make_fixture(80))
    targets = generate_targets(data)
    assert targets.loc[targets["instrument_id"] == "OPTION.01", "target_weight"].abs().max() <= 0.25
    assert (targets.groupby("decision_at")["target_weight"].sum() == 1).all()
