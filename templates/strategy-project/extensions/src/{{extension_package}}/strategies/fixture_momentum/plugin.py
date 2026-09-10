"""Lightweight plugin descriptor.

Importing this module must never read data, hit the network, or touch
running state -- it only builds a frozen dataclass.
"""

from __future__ import annotations

from {{core_package}}.contracts.strategy import StrategyPluginDescriptor

_PACKAGE = "{{extension_package}}.strategies.fixture_momentum"

DESCRIPTOR = StrategyPluginDescriptor(
    strategy_id="fixture_momentum",
    strategy_version="v1",
    api_version="strategy_api/1.0",
    implementation_factory=f"{_PACKAGE}.implementation:build",
    output_model="{{strategy_output_model}}",
    card_resource=(_PACKAGE, "cards/v1.yaml"),
    data_requirements_resource=(_PACKAGE, "data_requirements/v1.yaml"),
    capability_tags=("fixture", "cross_sectional_momentum"),
)
