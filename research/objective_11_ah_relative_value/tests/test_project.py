from research.objective_11_ah_relative_value.project import generate_targets, prepare_data
from research.testing.fixtures import make_fixture


def test_fx_and_tax_are_explicit() -> None:
    data = prepare_data(make_fixture("11", 50))
    assert data.fx_open.gt(0).all()
    assert data.h_close_cny.gt(0).all()


def test_pair_targets_have_opposite_legs() -> None:
    data = prepare_data(make_fixture("11", 80))
    targets = generate_targets(data, window=8, threshold=0)
    assert targets.loc[targets["instrument_id"] != "CASH.CNY", "target_weight"].abs().max() <= 0.2
    assert (targets.groupby("decision_at")["target_weight"].sum().round(10) == 1).all()
    assert (targets["instrument_id"] == "CASH.CNY").any()
    assert targets["target_weight"].ge(0).all()
