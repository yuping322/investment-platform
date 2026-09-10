"""Lightweight data source descriptor.

docs §13: providers may use the same lightweight-descriptor pattern as
strategies, but a project should not build a full plugin system for every
directory on day one -- only enable auto-discovery once a second real
implementation exists. This descriptor exists so the fixture data source has
a stable shape; the template still wires it by explicit dependency
injection (see workflows/data_refresh.py), not namespace discovery.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import pandas as pd

# `from __future__ import annotations` makes annotations lazy strings, so
# these dataclasses (lightweight descriptors, docs §8) do not force a
# runtime pandas import just to be defined or discovered -- only code that
# actually touches `.content` needs pandas installed.


@dataclass(frozen=True)
class ProviderResult:
    """What a data source factory returns when core calls it.

    core loads the factory lazily via a "module:callable" string that comes
    from the resolved business profile (extensions/resources/profiles/), not
    from a hardcoded import -- this is the "显式依赖注入" for the
    single-implementation case (docs §13).
    """

    source_id: str
    source_version: str
    content: pd.DataFrame


@dataclass(frozen=True)
class DataSourceDescriptor:
    source_id: str
    source_version: str
    provides: tuple[str, ...]  # symbols/fields this source can produce
    implementation_factory: str  # "pkg.mod:callable_name", lazy like strategies
