"""A non-strategy sibling package under the strategy namespace.

It deliberately has no `plugin.py`, so discovery's direct-subpackage scan
skips it -- this is the fixture proof that a shared helper package living
next to strategy packages is never mistaken for one (docs §8.2).
"""


def normalize_symbol(symbol: str) -> str:
    return symbol.strip().upper()
