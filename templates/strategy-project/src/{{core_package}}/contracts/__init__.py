"""Stable protocols and invariants shared by core and extensions.

Nothing in this package may import `workflows`, `execution`, `accounting`,
`review`, `activation`, or any concrete extension module (see
docs/architecture/strategy-project-template-system.md §9.3).
"""

from .data_source import DataSourceDescriptor, ProviderResult
from .output_models import SignalBatch, SignalRecord, TargetPortfolioIntent
from .strategy import (
    SUPPORTED_STRATEGY_API_VERSIONS,
    ApiVersionError,
    StrategyPluginDescriptor,
    StrategyProtocol,
)

__all__ = [
    "DataSourceDescriptor",
    "ProviderResult",
    "SignalBatch",
    "SignalRecord",
    "TargetPortfolioIntent",
    "SUPPORTED_STRATEGY_API_VERSIONS",
    "ApiVersionError",
    "StrategyPluginDescriptor",
    "StrategyProtocol",
]
