from research.objective_11_ah_relative_value.project import generate_targets, make_fixture, prepare_data


def test_fx_and_tax_are_explicit() -> None:
    data = prepare_data(make_fixture(50))
    assert data.fx.gt(0).all()
    assert data.dividend_tax.between(0, 1).all()


def test_pair_targets_have_opposite_legs() -> None:
    data = prepare_data(make_fixture(80))
    targets = generate_targets(data, window=8, threshold=0)
    assert targets.loc[targets["instrument_id"] != "CASH.CNY", "target_weight"].abs().max() <= 0.2
    assert (targets.groupby("decision_at")["target_weight"].sum().round(10) == 1).all()
    assert (targets["instrument_id"] == "CASH.CNY").any()
    for _, group in targets.groupby("decision_at"):
        legs = group.set_index("instrument_id")["target_weight"]
        for pair in ("AH.00", "AH.01", "AH.02"):
            assert abs(float(legs[f"{pair}.A"] + legs[f"{pair}.H"])) < 1e-12
