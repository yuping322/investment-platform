from __future__ import annotations

from research.objective_10_information_diffusion.data import prepare_data
from research.objective_10_information_diffusion.strategy import generate_targets
from research.testing.fixtures import make_fixture


def test_event_is_used_only_after_next_session() -> None:
    data = prepare_data(make_fixture("10", 60))
    targets = generate_targets(data)
    assert (targets["effective_from"] > targets["decision_at"]).all()


def test_targets_include_cash_when_no_event_selected() -> None:
    data = prepare_data(make_fixture("10", 60))
    targets = generate_targets(data, hold_days=99)
    assert (targets.groupby("decision_at")["target_weight"].sum() == 1).all()
