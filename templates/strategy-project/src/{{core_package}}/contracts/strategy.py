"""The strategy plugin protocol and descriptor.

A strategy package identity is (strategy_id, strategy_version). Descriptors
are lightweight: importing `plugin.py` must never read data, hit the
network, or touch running state (docs §8, "plugin.py 只暴露轻量描述符").
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol, runtime_checkable

from .output_models import OutputModel, StrategyOutput

# Bump only on a breaking change to the strategy protocol itself. Business
# logic changes (formulas, universes, gates, parameters) are versioned per
# strategy (strategy_version), not here.
SUPPORTED_STRATEGY_API_VERSIONS: frozenset[str] = frozenset({"strategy_api/1.0"})


class ApiVersionError(ValueError):
    """A strategy declares an api_version core does not support."""


@dataclass(frozen=True)
class StrategyPluginDescriptor:
    """What discovery finds when it scans a direct strategy subpackage.

    `implementation_factory` is a lazy "module:callable" string, not a
    direct import, so importing the descriptor never imports the
    implementation module (and therefore never runs its top-level code).
    """

    strategy_id: str
    strategy_version: str
    api_version: str
    implementation_factory: str  # "pkg.mod:callable_name"
    output_model: OutputModel
    card_resource: tuple[str, str]  # (package, resource filename)
    data_requirements_resource: tuple[str, str]  # (package, resource filename)
    capability_tags: tuple[str, ...] = field(default_factory=tuple)

    @property
    def identity(self) -> tuple[str, str]:
        return (self.strategy_id, self.strategy_version)

    def check_api_version(self) -> None:
        if self.api_version not in SUPPORTED_STRATEGY_API_VERSIONS:
            raise ApiVersionError(
                f"{self.strategy_id}@{self.strategy_version} declares api_version "
                f"{self.api_version!r}, core supports {sorted(SUPPORTED_STRATEGY_API_VERSIONS)}"
            )


@runtime_checkable
class StrategyProtocol(Protocol):
    """What a loaded strategy implementation must provide.

    Strategies receive only in-memory data already sliced/PIT-bounded by the
    framework and explicit frozen parameters; they never read files,
    databases, object storage, or environment variables directly, and never
    import execution, accounting, review, or activation modules.
    """

    def generate(self, data_view: object, params: dict[str, object]) -> StrategyOutput: ...
