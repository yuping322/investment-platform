from research.objective_08_fund_discount.project import generate_targets, prepare_data
from research.testing.fixtures import make_fixture


def test_nav_is_available_before_decision() -> None:
    data = prepare_data(make_fixture("08", 60))
    assert (
        data.nav_known_at.dt.tz_convert("Asia/Shanghai").dt.normalize()
        <= data.trade_date.dt.tz_localize("Asia/Shanghai")
    ).all()


def test_discount_targets_have_cash_leg() -> None:
    data = prepare_data(make_fixture("08", 60))
    targets = generate_targets(data)
    assert "CASH.CNY" in set(targets.instrument_id)
    assert (targets.groupby("decision_at")["target_weight"].sum().round(10) == 1).all()
