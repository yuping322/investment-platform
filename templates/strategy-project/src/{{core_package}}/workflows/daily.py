"""The fixed stage sequence: preflight -> signals -> execution -> accounting.

This is the one place stage order is decided (docs §9.1 "workflow 的固定阶段
顺序"). `daily` and `paper` commands both call `run()` here: the template
does not fork "scheduler" and "explicit rerun" into two code paths, only
into two CLI entry points with different operational intent (`daily` is the
only one a production scheduler may call).

Known fixture limitation: execution/accounting only produce non-trivial
output when the project's output model is `target_portfolio`. A
`signal_batch` project's fixture run completes with zero fills -- turning
raw signals into executable targets is project-specific business logic this
template does not invent. See docs/operations/CURRENT_STATE.md.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path

from ..accounting import compute_daily_pnl, load_prior_position
from ..artifacts import (
    RunStatus,
    StrategyLocalStatus,
    canonical_json,
    installed_distributions,
    sha256_json,
)
from ..artifacts.run_store import publish
from ..config import AppConfig, config_payload
from ..data import build_bounded_view, is_non_trading_day, pit_check
from ..data.store import AmbiguousReleaseError, NoMatchingReleaseError, find_release_for
from ..discovery import (
    discover_strategies,
    load_implementation,
    read_resource_text,
    strategy_package_source_hash,
)
from ..execution import simulate_paper_fills
from ..strategy_api import validate_project_output

CORE = "{{core_package}}"

SINGLE_SYMBOL_MAX_WEIGHT = 0.6  # fixture risk cap; a real project reads this from the card


@dataclass(frozen=True)
class RunResult:
    run_id: str
    status: RunStatus
    trade_date: str
    manifest_path: str | None
    reason: str | None = None
    idempotent_hit: bool = False


def build_plan(*, config: AppConfig, trade_date: str) -> dict:
    return {
        "trade_date": trade_date,
        "stages": ["preflight", "signals", "execution_simulation", "accounting"],
        "config_sha256": sha256_json(config_payload(config)),
    }


def run(*, project_root: Path, config: AppConfig, trade_date: str, run_id: str) -> RunResult:
    stages: list[str] = []

    try:
        # require_session=False so a weekend still resolves to its release
        # and can be reported as SKIPPED rather than as "no release found".
        release = find_release_for(
            project_root, config.paths.data_root, trade_date, require_session=False
        )
    except (NoMatchingReleaseError, AmbiguousReleaseError) as exc:
        return RunResult(run_id, RunStatus.BLOCKED, trade_date, None, reason=str(exc))

    # A weekend/holiday is not a failure: the scheduler calls `daily` every
    # calendar day, so a non-session date is SKIPPED (exit 0), never BLOCKED
    # (exit 2). A date outside the release's covered span stays a hard block.
    if is_non_trading_day(release, trade_date):
        return RunResult(run_id, RunStatus.SKIPPED, trade_date, None, reason="non_trading_day")

    reasons = pit_check(release, trade_date)
    if reasons:
        return RunResult(run_id, RunStatus.BLOCKED, trade_date, None, reason=";".join(reasons))
    view = build_bounded_view(release, trade_date)
    stages.append("preflight")

    discovered = discover_strategies(CORE)
    if not discovered:
        return RunResult(run_id, RunStatus.BLOCKED, trade_date, None, reason="no_strategy_registered")

    strategy_local_status: dict[str, str] = {}
    strategy_reasons: dict[str, str] = {}
    strategy_outputs: dict[str, object] = {}
    strategy_package_hashes: dict[str, str] = {}
    strategy_identities: dict[str, dict] = {}
    for (strategy_id, strategy_version), info in discovered.items():
        key = f"{strategy_id}@{strategy_version}"
        strategy_package_hashes[key] = strategy_package_source_hash(info.package_name)
        strategy_identities[key] = {
            "strategy_id": strategy_id,
            "strategy_version": strategy_version,
            "api_version": info.descriptor.api_version,
            "output_model": info.descriptor.output_model,
            "distribution": info.distribution_name,
            "card_sha256": sha256_json(
                {"card": read_resource_text(*info.descriptor.card_resource)}
            ),
            "data_requirements_sha256": sha256_json(
                {"data_requirements": read_resource_text(
                    *info.descriptor.data_requirements_resource
                )}
            ),
        }
        try:
            implementation = load_implementation(info.descriptor)
            params = {"window": config.strategy.window, "top_k": config.strategy.top_k}
            result = implementation.generate(view, params)
            validate_project_output(result)
        except Exception as exc:  # noqa: BLE001 -- one strategy's failure must not crash the run
            strategy_local_status[key] = StrategyLocalStatus.FAILED.value
            strategy_reasons[key] = str(exc)
            continue
        strategy_outputs[key] = result
        strategy_local_status[key] = StrategyLocalStatus.READY.value
    stages.append("signals")

    if not strategy_outputs:
        return RunResult(
            run_id, RunStatus.BLOCKED, trade_date, None,
            reason=f"all strategies failed: {strategy_local_status}",
        )

    for key, result in strategy_outputs.items():
        weights = getattr(result, "weights", None)
        if weights and max(weights.values(), default=0.0) > SINGLE_SYMBOL_MAX_WEIGHT:
            return RunResult(
                run_id, RunStatus.BLOCKED, trade_date, None,
                reason=f"{key} breaches single_symbol_max_weight",
            )

    prices_as_of = view.closes.loc[trade_date]
    # The immediately preceding session's closes, for marking a carried
    # position to market. `view.closes` is the PIT-bounded slice up to and
    # including `trade_date` (ascending), so the second-to-last row is the
    # prior session; a window with only one row (this strategy's very
    # first observable day) has no prior session to compare against.
    prior_prices = view.closes.iloc[-2] if len(view.closes) >= 2 else None

    fills_by_strategy: dict[str, list] = {}
    daily_pnl_by_strategy: dict[str, dict] = {}
    target_weights_by_strategy: dict[str, dict] = {}
    for key, result in strategy_outputs.items():
        strategy_id, _, strategy_version = key.partition("@")
        weights = getattr(result, "weights", None) or {}
        prior_weights = load_prior_position(
            project_root, config.paths.runs_root, strategy_id=strategy_id,
            strategy_version=strategy_version, before_trade_date=trade_date,
        )
        fills = simulate_paper_fills(
            target_weights=weights, prior_weights=prior_weights, prices_as_of=prices_as_of,
            trade_date=trade_date,
        )
        pnl = compute_daily_pnl(
            trade_date=trade_date, fills=fills, prior_weights=prior_weights,
            prices_as_of=prices_as_of, prior_prices=prior_prices,
        )
        fills_by_strategy[key] = [asdict(fill) for fill in fills]
        daily_pnl_by_strategy[key] = asdict(pnl)
        # Recorded independently of `fills` (which only carries *changed*
        # symbols): a position held unchanged across days must still be
        # readable as "what this strategy was holding" by the next run's
        # `load_prior_position`, not silently dropped because nothing
        # traded.
        target_weights_by_strategy[key] = dict(weights)
    stages.append("execution_simulation")
    stages.append("accounting")

    manifest = {
        "run_id": run_id,
        "command": "daily",
        "trade_date": trade_date,
        "stages": stages,
        "config_sha256": sha256_json(config_payload(config)),
        "resolved_config": config_payload(config),
        "data_release_id": release.release_id,
        "data_release_sha256": release.content_sha256,
        "strategy_local_status": strategy_local_status,
        "strategy_failure_reasons": strategy_reasons,
        "strategy_package_hashes": strategy_package_hashes,
        "strategy_identities": strategy_identities,
        "distributions": installed_distributions(),
        "fills": fills_by_strategy,
        "daily_pnl": daily_pnl_by_strategy,
        "target_weights": target_weights_by_strategy,
        "status": RunStatus.COMPLETE.value,
    }
    idempotency_payload = {
        "trade_date": trade_date,
        "resolved_config_hash": sha256_json(config_payload(config)),
        "data_release_identity": release.release_id,
        "selected_strategy_package_hashes": strategy_package_hashes,
    }
    published_dir, hit = publish(
        project_root=project_root, runs_root=config.paths.runs_root, run_id=run_id,
        files={"manifest.json": canonical_json(manifest)},
        idempotency_payload=idempotency_payload,
    )
    published_manifest = (published_dir / "manifest.json").read_text(encoding="utf-8")
    actual_run_id = json.loads(published_manifest)["run_id"]
    # An idempotency hit means this exact work is already published: the run
    # is SKIPPED (docs §10: "非交易日或幂等命中，无需重复执行"), not COMPLETE.
    return RunResult(
        run_id=actual_run_id,
        status=RunStatus.SKIPPED if hit else RunStatus.COMPLETE,
        trade_date=trade_date,
        manifest_path=str(published_dir / "manifest.json"),
        reason="idempotency_hit" if hit else None,
        idempotent_hit=hit,
    )
