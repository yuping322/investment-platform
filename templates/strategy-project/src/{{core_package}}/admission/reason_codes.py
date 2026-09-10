"""Stable reason-code vocabulary (docs strategy-admission-framework.md §6).

Codes are `<domain>_<condition>`, lowercase, snake_case, append-only.
A project may extend this set but must register additions here rather than
inventing ad hoc strings inline -- the decision ledger is only comparable
across runs and projects if the vocabulary is stable.
"""

from __future__ import annotations

REASON_CODE_DOMAINS: frozenset[str] = frozenset({
    "data", "pit", "engineering", "equivalence", "period", "return", "risk",
    "cost", "capacity", "overlap", "attribution", "governance",
})

REASON_CODES: frozenset[str] = frozenset({
    "data_gap", "data_stale", "data_calendar_repaired", "data_snapshot_missing",
    "pit_violation", "pit_known_at_missing", "pit_rule_superseded",
    "engineering_import_failed", "engineering_version_mismatch", "engineering_dependency_unlocked",
    "equivalence_pending", "equivalence_rejected",
    "lockbox_missing", "lockbox_reused", "validation_sessions_insufficient",
    "forward_sessions_insufficient",
    "return_gate_failed", "return_gate_deferred",
    "risk_drawdown_exceeded", "risk_exposure_breach", "capital_usage_exceeded",
    "cost_stress_sign_flip", "fill_ratio_below_gate", "drift_above_gate",
    "capacity_insufficient", "participation_exceeded",
    "same_family_overlap_high", "behaviorally_redundant", "combo_marginal_negative",
    "combo_marginal_observation_only",
    "style_attribution_missing", "style_attribution_observation_only",
    "governance_approval_expired", "governance_approval_signature_invalid",
    "governance_ruleset_superseded",
    "minimum_gates_passed",  # the one positive/neutral code, used on a clean Promote
})

# Allowlist, not a blocklist: only these domains may ever be deferred
# (docs §9 rule 2). `data_`/`pit_`/`engineering_`/`equivalence_`/
# `governance_` can never be deferred; everything not explicitly listed
# here (risk_, cost_, capacity_ included) defaults to non-deferrable too --
# a project must not assume a new domain is deferrable just because it
# isn't in some exclusion list.
DEFERRABLE_DOMAINS: frozenset[str] = frozenset({"return", "overlap", "attribution"})


def domain_of(reason_code: str) -> str:
    return reason_code.split("_", 1)[0]


def is_registered(reason_code: str) -> bool:
    return reason_code in REASON_CODES


def is_deferrable(reason_code: str) -> bool:
    return domain_of(reason_code) in DEFERRABLE_DOMAINS
