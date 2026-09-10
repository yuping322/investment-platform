"""Three-track admission judgment: engineering / data / economic.

docs §3, §5, §9. Hard errors (engineering FAILED, data BLOCK) short-circuit
straight to DataBlocked and are never reachable by an economic deferral.
Only a gate whose RuleSet entry names a `defer_reason` in an allowlisted
domain (return_/overlap_/attribution_) can be downgraded from REJECT to
WATCH by an active deferral; every other REJECT stays a hard Reject.
"""

from __future__ import annotations

from dataclasses import dataclass

from .reason_codes import is_deferrable
from .rule_set import RuleSet, aggregate, evaluate_gates


@dataclass(frozen=True)
class AdmissionJudgment:
    strategy_id: str
    strategy_version: str
    engineering_status: str  # PASS | WARN | FAILED | DATA_BLOCKED
    data_status: str  # PASS | WARN | BLOCK
    admission_decision: str  # Promote | Watch | Reject | DataBlocked
    reason_codes: tuple[str, ...]
    gate_results: dict[str, str]


class NonDeferrableGateError(ValueError):
    pass


def judge(
    *, strategy_id: str, strategy_version: str, engineering_status: str, data_status: str,
    rule_set: RuleSet, metrics: dict[str, float | None], active_deferrals: frozenset[str] = frozenset(),
) -> AdmissionJudgment:
    if engineering_status in {"FAILED", "DATA_BLOCKED"}:
        return AdmissionJudgment(
            strategy_id, strategy_version, engineering_status, data_status, "DataBlocked",
            ("engineering_import_failed",), {},
        )
    if data_status == "BLOCK":
        return AdmissionJudgment(
            strategy_id, strategy_version, engineering_status, data_status, "DataBlocked",
            ("data_gap",), {},
        )

    gate_results = evaluate_gates(rule_set, metrics)
    effective_results: dict[str, str] = {}
    reasons: list[str] = []

    for gate_name, value in gate_results.items():
        gate_def = rule_set.gates[gate_name]
        if value in ("PASS", "NOT_APPLICABLE"):
            effective_results[gate_name] = value
            continue
        if value == "BLOCKED":
            effective_results[gate_name] = value
            reasons.append("data_snapshot_missing")
            continue
        if value == "REJECT" and gate_name in active_deferrals:
            defer_reason = gate_def.get("defer_reason")
            if defer_reason is None or not is_deferrable(defer_reason):
                raise NonDeferrableGateError(
                    f"gate {gate_name!r} has no deferrable reason code; it cannot be deferred"
                )
            effective_results[gate_name] = "WATCH"
            reasons.append(defer_reason)
            continue
        effective_results[gate_name] = value
        reject_reason = gate_def.get("reject_reason")
        if reject_reason:
            reasons.append(reject_reason)

    decision = aggregate(effective_results)
    if decision == "Promote" and not reasons:
        reasons.append("minimum_gates_passed")

    # stable order, no duplicates
    ordered_reasons = tuple(dict.fromkeys(reasons))
    return AdmissionJudgment(
        strategy_id=strategy_id, strategy_version=strategy_version,
        engineering_status=engineering_status, data_status=data_status,
        admission_decision=decision, reason_codes=ordered_reasons, gate_results=effective_results,
    )
