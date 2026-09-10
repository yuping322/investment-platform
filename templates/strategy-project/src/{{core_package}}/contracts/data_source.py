"""What a data source hands back to core.

docs §13: with a single implementation the template wires the provider by
explicit dependency injection (a "module:callable" string in the business
profile, resolved lazily by workflows/data_refresh.py) rather than by
namespace discovery. A descriptor type for providers is deliberately *not*
defined here: it would have no consumer until a second real implementation
exists, and the template does not ship abstractions without one.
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
