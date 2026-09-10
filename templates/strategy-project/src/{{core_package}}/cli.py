"""CLI dispatcher. Exactly five top-level commands (docs §10); this module
does no argument parsing or business logic of its own -- it only routes to
the matching `commands/*.py` module, which is itself a thin argument-parsing
and dependency-assembly layer over `workflows/`.
"""

from __future__ import annotations

import sys

COMMANDS: tuple[str, ...] = ("daily", "admission", "data-refresh", "paper", "review")


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] not in COMMANDS:
        print(f"usage: {{cli_name}} {{{'|'.join(COMMANDS)}}} ...", file=sys.stderr)
        return 2

    command, rest = argv[0], argv[1:]
    if command == "daily":
        from .commands import daily as module
    elif command == "admission":
        from .commands import admission as module
    elif command == "data-refresh":
        from .commands import data_refresh as module
    elif command == "paper":
        from .commands import paper as module
    elif command == "review":
        from .commands import review as module
    else:  # pragma: no cover -- unreachable, guarded above
        return 2
    return module.main(rest)


if __name__ == "__main__":
    raise SystemExit(main())
