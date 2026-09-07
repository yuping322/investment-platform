from research.objective_09_intraday_seasonality.project import generate_targets, make_fixture, prepare_data


def test_decision_is_before_effective_bar() -> None:
    data = prepare_data(make_fixture(3))
    targets = generate_targets(data)
    assert (targets.effective_from > targets.decision_at).all()


def test_bars_are_unique_and_ordered() -> None:
    data = prepare_data(make_fixture(3))
    assert data.timestamp.is_monotonic_increasing
    assert not data.duplicated(["session", "bar"]).any()
