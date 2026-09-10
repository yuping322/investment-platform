"""Admission engine: period_spec + RuleSet + judge + freeze + ledger +
lifecycle, wired to the six `admission` CLI verbs.

See docs/architecture/strategy-admission-framework.md. Judgments are
data-only (§5.1: judge/rule_set never read prices, call a provider, or
invoke a strategy function directly -- `evaluate` assembles the metrics
board first, then hands only numbers to `judge`); the project never signs
its own `ADMITTED` decision (§3, §11.2) -- `approve` only verifies and
records an externally-produced signature.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from ..artifacts import canonical_json, installed_distributions, sha256_json
from ..config import AppConfig, config_payload
from ..data import build_bounded_view
from ..data.store import find_release_for
from ..discovery import discover_strategies, load_implementation, read_resource_text, strategy_package_source_hash
from ..lifecycle import ApprovalRecord, apply_transition
from .evidence_package import build_evidence_package, effective_evidence_level, persist_evidence_package
from .freeze import build_freeze, dependency_lock_sha256, persist_freeze
from .judge import judge as run_judge
from .ledger import active_deferred_gates, append_decision, expired_deferrals, list_deferred_thresholds, read_ledger
from .metrics import compute_metrics
from .period_spec import LockboxAlreadyUsedError, load_period_spec, register_lockbox_use
from .rule_set import load_rule_set

CORE = "{{core_package}}"
EXTENSION = "{{extension_package}}"


def _lookup_strategy(strategy_id: str, strategy_version: str):
    return discover_strategies(CORE).get((strategy_id, strategy_version))


def _prepare_evaluation(args: argparse.Namespace, config: AppConfig, project_root: Path):
    """Assemble everything `judge` needs; never called by `judge` itself."""
    info = _lookup_strategy(args.strategy_id, args.strategy_version)
    engineering_status = "PASS"
    implementation = None
    if info is None:
        engineering_status = "FAILED"
    else:
        try:
            implementation = load_implementation(info.descriptor)
        except Exception:  # noqa: BLE001 -- any load failure is an engineering FAIL, not a crash
            engineering_status = "FAILED"

    period_spec = load_period_spec(args.period_spec)
    rule_set = load_rule_set(args.rule_set_id)

    release = None
    data_status = "BLOCK"
    try:
        release = find_release_for(project_root, config.paths.data_root, period_spec.lockbox[1])
        data_status = "PASS"
    except Exception:  # noqa: BLE001 -- any lookup failure is a hard data BLOCK
        pass

    metrics: dict[str, float | None] = {}
    if implementation is not None and release is not None:
        try:
            view = build_bounded_view(release, period_spec.validation[0])
        except Exception:  # noqa: BLE001 -- insufficient warmup/coverage is a data BLOCK, not a crash
            data_status = "BLOCK"
        else:
            try:
                result = implementation.generate(
                    view, params={"window": config.strategy.window, "top_k": config.strategy.top_k}
                )
                weights = getattr(result, "weights", None) or {}
                metrics = compute_metrics(
                    release.content, weights, validation=period_spec.validation, lockbox=period_spec.lockbox,
                )
            except Exception:  # noqa: BLE001 -- a strategy that can't run is an engineering FAIL
                engineering_status = "FAILED"

    card_sha256 = ""
    package_sha256 = ""
    if info is not None:
        card_text = read_resource_text(*info.descriptor.card_resource)
        card_sha256 = sha256_json({"card": card_text})
        package_sha256 = strategy_package_source_hash(info.package_name)

    return {
        "engineering_status": engineering_status, "data_status": data_status,
        "metrics": metrics, "period_spec": period_spec, "rule_set": rule_set,
        "release": release, "card_sha256": card_sha256, "package_sha256": package_sha256,
    }


def _build_freeze_for(args, prepared: dict, config: AppConfig, base_portfolio: str):
    return build_freeze(
        strategy_id=args.strategy_id, strategy_version=args.strategy_version,
        card_sha256=prepared["card_sha256"], profile_sha256=sha256_json(config_payload(config)),
        rule_set_id=prepared["rule_set"].rule_set_id,
        rule_set_sha256=prepared["rule_set"].sha256, metrics_version=prepared["rule_set"].metrics_version,
        period_spec_id=prepared["period_spec"].spec_id, period_spec_sha256=prepared["period_spec"].sha256,
        data_release_sha256=(prepared["release"].content_sha256 if prepared["release"] else ""),
        strategy_package_sha256=prepared["package_sha256"],
        dependency_lock_sha256=dependency_lock_sha256(), base_portfolio=base_portfolio,
    )


def _evaluate(args: argparse.Namespace, config: AppConfig, resolved_config: dict, sources: dict, project_root: Path) -> int:
    admission_root = config.paths.admission_root
    prepared = _prepare_evaluation(args, config, project_root)
    deferrals = active_deferred_gates(project_root, admission_root, args.strategy_id, args.strategy_version)

    judgment = run_judge(
        strategy_id=args.strategy_id, strategy_version=args.strategy_version,
        engineering_status=prepared["engineering_status"], data_status=prepared["data_status"],
        rule_set=prepared["rule_set"], metrics=prepared["metrics"], active_deferrals=deferrals,
    )
    freeze = _build_freeze_for(args, prepared, config, args.base_portfolio)

    if args.plan:
        payload = {
            "command": "admission evaluate", "freeze_id": freeze.freeze_id,
            "admission_decision": judgment.admission_decision,
            "reason_codes": list(judgment.reason_codes), "gate_results": judgment.gate_results,
            "metrics": prepared["metrics"], "would_write": [f"{admission_root}/freeze_id={freeze.freeze_id}/"],
        }
        print(canonical_json(payload))
        return 0

    admission_dir = project_root / admission_root
    distributions = installed_distributions()
    persist_freeze(freeze, admission_dir)
    append_decision(
        project_root=project_root, admission_root=admission_root, trade_date=args.trade_date,
        freeze_id=freeze.freeze_id, judgment=judgment,
    )
    package = build_evidence_package(
        freeze_id=freeze.freeze_id, strategy_id=args.strategy_id, strategy_version=args.strategy_version,
        admission_decision=judgment.admission_decision, reason_codes=judgment.reason_codes,
        period_spec_id=prepared["period_spec"].spec_id, period_spec_sha256=prepared["period_spec"].sha256,
        rule_set_id=prepared["rule_set"].rule_set_id, rule_set_sha256=prepared["rule_set"].sha256,
        run_locator=str(admission_dir / f"freeze_id={freeze.freeze_id}"),
        run_manifest_sha256=sha256_json(freeze.payload()),
        # Real installed versions, never hardcoded: an evidence package that
        # states a version the environment does not have looks auditable
        # while being wrong.
        core_package_version=distributions.get(CORE) or "",
        extension_package_version=distributions.get(EXTENSION) or "",
        quant_core_version=distributions.get("quant-core") or "",
        claimed_evidence_level="E4",
    )
    persist_evidence_package(package, admission_dir)

    print(json.dumps({
        "freeze_id": freeze.freeze_id, "admission_decision": judgment.admission_decision,
        "reason_codes": list(judgment.reason_codes), "engineering_status": prepared["engineering_status"],
        "data_status": prepared["data_status"], "metrics": prepared["metrics"],
        "evidence_level": effective_evidence_level(package),
    }))
    return 0 if judgment.admission_decision != "DataBlocked" else 2


def _freeze(args: argparse.Namespace, config: AppConfig, resolved_config: dict, sources: dict, project_root: Path) -> int:
    prepared = _prepare_evaluation(args, config, project_root)
    freeze = _build_freeze_for(args, prepared, config, "none")
    if args.plan:
        print(canonical_json({"command": "admission freeze", "freeze_id": freeze.freeze_id,
                               "would_write": [f"{config.paths.admission_root}/freeze_id={freeze.freeze_id}/"]}))
        return 0
    path = persist_freeze(freeze, project_root / config.paths.admission_root)
    print(json.dumps({"freeze_id": freeze.freeze_id, "path": str(path)}))
    return 0


def _lockbox(args: argparse.Namespace, config: AppConfig, resolved_config: dict, sources: dict, project_root: Path) -> int:
    period_spec = load_period_spec(args.period_spec)
    if args.plan:
        print(canonical_json({"command": "admission lockbox", "period_spec_id": period_spec.spec_id,
                               "would_write": [f"{config.paths.admission_root}/lockbox_usage/"]}))
        return 0
    try:
        path = register_lockbox_use(
            project_root=project_root, admission_root=config.paths.admission_root,
            strategy_id=args.strategy_id, strategy_version=args.strategy_version,
            spec_id=period_spec.spec_id, reason=args.reason,
            override_evidence_ref=args.override_evidence_ref,
        )
    except LockboxAlreadyUsedError as exc:
        print(json.dumps({"status": "BLOCKED", "reason": str(exc)}))
        return 2
    print(json.dumps({"status": "COMPLETE", "path": str(path)}))
    return 0


def _verify(args: argparse.Namespace, config: AppConfig, resolved_config: dict, sources: dict, project_root: Path) -> int:
    admission_dir = project_root / config.paths.admission_root
    evidence_path = admission_dir / f"freeze_id={args.freeze_id}" / "evidence_package.json"
    if not evidence_path.exists():
        print(json.dumps({"status": "BLOCKED", "reason": f"no evidence package for freeze_id={args.freeze_id}"}))
        return 2
    payload = json.loads(evidence_path.read_text(encoding="utf-8"))
    print(json.dumps({"status": "COMPLETE", "evidence_package": payload}))
    return 0


def _ledger(args: argparse.Namespace, config: AppConfig, resolved_config: dict, sources: dict, project_root: Path) -> int:
    rows = read_ledger(project_root, config.paths.admission_root)
    if args.strategy_id:
        rows = [row for row in rows if row["strategy_id"] == args.strategy_id]
    deferrals = list_deferred_thresholds(project_root, config.paths.admission_root)
    expired = expired_deferrals(project_root, config.paths.admission_root)
    print(json.dumps({
        "decision_ledger": rows,
        "deferred_thresholds": [d.__dict__ for d in deferrals],
        "expired_deferrals": [d.__dict__ for d in expired],
    }))
    return 0


def _approve(args: argparse.Namespace, config: AppConfig, resolved_config: dict, sources: dict, project_root: Path) -> int:
    payload = json.loads(Path(args.approval_file).read_text(encoding="utf-8"))
    approval = ApprovalRecord(**payload)
    if args.plan:
        print(canonical_json({"command": "admission approve", "decision_hash": approval.decision_hash,
                               "would_write": [f"{config.paths.lifecycle_root}/approvals/"]}))
        return 0
    try:
        path = apply_transition(
            project_root=project_root, lifecycle_root=config.paths.lifecycle_root, approval=approval,
        )
    except Exception as exc:  # noqa: BLE001 -- surface any verification/legality failure as BLOCKED
        print(json.dumps({"status": "BLOCKED", "reason": str(exc)}))
        return 2
    print(json.dumps({"status": "COMPLETE", "path": str(path), "to_state": approval.to_state}))
    return 0


_HANDLERS = {
    "evaluate": _evaluate, "freeze": _freeze, "lockbox": _lockbox,
    "verify": _verify, "approve": _approve, "ledger": _ledger,
}


def cli_dispatch(
    *, verb: str, args: argparse.Namespace, config: AppConfig, resolved_config: dict, sources: dict,
    project_root: Path,
) -> int:
    handler = _HANDLERS[verb]
    return handler(args, config, resolved_config, sources, project_root)
