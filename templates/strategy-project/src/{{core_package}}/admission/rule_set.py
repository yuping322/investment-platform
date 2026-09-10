"""Versioned RuleSet, six-value judge, fail-closed aggregation.

docs strategy-admission-framework.md §5, §8: thresholds are paired
(promote/reject) so a middle band always exists; the judge layer is
data-only -- it never reads prices, calls a provider, or invokes a
strategy function, so a decision can be replayed from a stored metrics
board alone.
"""

from __future__ import annotations

import importlib.resources
from dataclasses import dataclass
from typing import Any

import yaml

from ..artifacts import sha256_json

EXTENSION_PACKAGE = "{{extension_package}}"

# Six-value vocabulary. Anything else is a bug, never a valid check result.
JUDGMENT_VALUES: frozenset[str] = frozenset(
    {"PASS", "WATCH", "REJECT", "BLOCKED", "INSUFFICIENT", "NOT_APPLICABLE"}
)


def _deep_merge(base: dict, override: dict) -> dict:
    result = dict(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = _deep_merge(result[key], value)
        else:
            result[key] = value
    return result


@dataclass(frozen=True)
class RuleSet:
    rule_set_id: str
    metrics_version: str
    gates: dict[str, Any]  # metric_name -> {"promote": x, "reject": y, "higher_is_better": bool}
    sha256: str
    raw: dict


DEFAULT_RULES: dict = {
    "rule_set_id": "fixture_rules/1.0",
    "metrics_version": "fixture_metrics/1.0",
    "gates": {
        "validation_net_sharpe": {
            "promote": 0.6, "reject": 0.0, "higher_is_better": True,
            "reject_reason": "return_gate_failed", "defer_reason": "return_gate_deferred",
        },
        "lockbox_net_sharpe": {
            "promote": 0.6, "reject": 0.0, "higher_is_better": True,
            "reject_reason": "return_gate_failed", "defer_reason": "return_gate_deferred",
        },
        "max_drawdown": {
            "promote": -0.20, "reject": -0.40, "higher_is_better": True,
            "reject_reason": "risk_drawdown_exceeded",  # no defer_reason: risk is never deferrable
        },
    },
}


def load_rule_set(rule_set_id: str = "fixture_rules") -> RuleSet:
    """Load a RuleSet by name; the resource file's own `rule_set_id` field
    is the immutable identity that goes into the freeze, not the file name.
    """
    try:
        text = (
            importlib.resources.files(EXTENSION_PACKAGE)
            .joinpath(f"resources/rule_sets/{rule_set_id}.yaml")
            .read_text(encoding="utf-8")
        )
        overlay = yaml.safe_load(text) or {}
    except FileNotFoundError:
        overlay = {}
    payload = _deep_merge(DEFAULT_RULES, overlay)
    digest = sha256_json(payload)
    return RuleSet(
        rule_set_id=str(payload["rule_set_id"]), metrics_version=str(payload["metrics_version"]),
        gates=dict(payload["gates"]), sha256=digest, raw=payload,
    )


def compare(value: float | None, *, promote: float | None, reject: float | None,
            higher_is_better: bool = True) -> str:
    if value is None:
        return "INSUFFICIENT"
    if higher_is_better:
        if promote is not None and value >= promote:
            return "PASS"
        if reject is not None and value < reject:
            return "REJECT"
    else:
        if promote is not None and value <= promote:
            return "PASS"
        if reject is not None and value > reject:
            return "REJECT"
    return "WATCH"


def evaluate_gates(rule_set: RuleSet, metrics: dict[str, float | None]) -> dict[str, str]:
    """Compare every declared gate against the metrics board. A gate whose
    metric is absent from the board is BLOCKED (a hard data problem), not
    silently skipped.
    """
    results: dict[str, str] = {}
    for metric_name, gate in rule_set.gates.items():
        if metric_name not in metrics:
            results[metric_name] = "BLOCKED"
            continue
        results[metric_name] = compare(
            metrics[metric_name], promote=gate.get("promote"), reject=gate.get("reject"),
            higher_is_better=gate.get("higher_is_better", True),
        )
    return results


def aggregate(results: dict[str, str]) -> str:
    """Fail-closed: BLOCKED > REJECT > unknown-value > WATCH/INSUFFICIENT > PASS."""
    values = set(results.values())
    unknown = values - JUDGMENT_VALUES
    if unknown:
        return "DataBlocked"
    if "BLOCKED" in values:
        return "DataBlocked"
    if "REJECT" in values:
        return "Reject"
    if values & {"WATCH", "INSUFFICIENT"}:
        return "Watch"
    return "Promote"
