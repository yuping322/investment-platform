import pytest

from research.objective_02_index_futures_basis.project import generate_targets, prepare_data
from research.testing.fixtures import make_fixture


def test_pair_is_delta_neutral_in_fixture() -> None:
    data = prepare_data(make_fixture("02", 80))
    targets = generate_targets(data, entry_z=0.1)
    grouped = (
        targets[targets.instrument_id != "CASH.CNY"].groupby("decision_at")["target_weight"].sum()
    )
    assert (grouped.round(10) == 0).all()


def test_contract_expiry_and_margin_are_present() -> None:
    data = prepare_data(make_fixture("02", 80))
    assert data["days_to_expiry"].gt(0).all()
    assert data["multiplier"].eq(300).all()


def test_zero_settlement_is_rejected() -> None:
    raw = make_fixture("02", 40)
    raw.loc[0, "settle"] = 0.0

    with pytest.raises(ValueError, match="must be positive"):
        prepare_data(raw)
