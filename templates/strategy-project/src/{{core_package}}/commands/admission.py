"""admission: technical admission, version validation, candidate evaluation.

Second-level verbs (docs strategy-project-template-system.md §10.1):

    evaluate  assemble metrics board, compile RuleSet, produce the 3-track
              decision -- writes an immutable run
    freeze    generate/verify an evaluation freeze record -- writes an
              immutable record; existing freeze_id must match byte-for-byte
    lockbox   unblind a lockbox period and register its one-time use --
              writes an immutable record
    verify    verify the evidence package, dependency lock, registry lock,
              signal equivalence and resource hashes -- read-only
    approve   record and verify an external approval, execute a lifecycle
              state transition -- writes an approval record, never signs
              its own decision
    ledger    export the decision ledger and the deferred-threshold list --
              read-only

None of these grant capital or change `project_state`; they only produce or
verify evidence and record externally-signed approvals.
"""

from __future__ import annotations

import argparse

from ._common import add_common_arguments, project_root, resolve_app_config


def _add_evaluate(sub: argparse._SubParsersAction) -> None:
    parser = sub.add_parser("evaluate", help="produce the 3-track admission decision for one strategy")
    parser.add_argument("--strategy-id", required=True)
    parser.add_argument("--strategy-version", required=True)
    parser.add_argument("--trade-date", required=True)
    parser.add_argument("--period-spec", default="fixture_periods")
    parser.add_argument("--rule-set-id", default="fixture_rules")
    parser.add_argument("--base-portfolio", default="none")
    add_common_arguments(parser)


def _add_freeze(sub: argparse._SubParsersAction) -> None:
    parser = sub.add_parser("freeze", help="generate/verify an evaluation freeze record")
    parser.add_argument("--strategy-id", required=True)
    parser.add_argument("--strategy-version", required=True)
    parser.add_argument("--trade-date", required=True)
    parser.add_argument("--period-spec", default="fixture_periods")
    parser.add_argument("--rule-set-id", default="fixture_rules")
    add_common_arguments(parser)


def _add_lockbox(sub: argparse._SubParsersAction) -> None:
    parser = sub.add_parser("lockbox", help="unblind a lockbox period; one-time use is registered")
    parser.add_argument("--strategy-id", required=True)
    parser.add_argument("--strategy-version", required=True)
    parser.add_argument("--period-spec", default="fixture_periods")
    parser.add_argument("--reason", required=True)
    parser.add_argument("--override-evidence-ref", default=None)
    add_common_arguments(parser)


def _add_verify(sub: argparse._SubParsersAction) -> None:
    parser = sub.add_parser("verify", help="read-only: verify the evidence package and locks")
    parser.add_argument("--freeze-id", required=True)
    add_common_arguments(parser)


def _add_approve(sub: argparse._SubParsersAction) -> None:
    parser = sub.add_parser("approve", help="record and verify an external approval; transition state")
    parser.add_argument("--approval-file", required=True, help="path to a signed ApprovalRecord JSON file")
    add_common_arguments(parser)


def _add_ledger(sub: argparse._SubParsersAction) -> None:
    parser = sub.add_parser("ledger", help="read-only: export the decision ledger")
    parser.add_argument("--strategy-id")
    add_common_arguments(parser)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Technical admission, version validation, candidate evaluation"
    )
    sub = parser.add_subparsers(dest="verb", required=True)
    _add_evaluate(sub)
    _add_freeze(sub)
    _add_lockbox(sub)
    _add_verify(sub)
    _add_approve(sub)
    _add_ledger(sub)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    # Import lazily so `--help` never requires the admission engine modules
    # to have been exercised by an unrelated command.
    from ..admission import cli_dispatch

    config, merged, sources = resolve_app_config(args)
    root = project_root()
    return cli_dispatch(
        verb=args.verb, args=args, config=config, resolved_config=merged, sources=sources,
        project_root=root,
    )


if __name__ == "__main__":
    raise SystemExit(main())
