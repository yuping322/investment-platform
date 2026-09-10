"""AdmissionEvidencePackage: the project's one deliverable to the platform.

docs §12: must satisfy `00_common_framework.md`'s `EvidenceRef` required
fields and be replayable from the reference alone. Missing any required
field forces an `O-` (observation) prefix on the evidence level -- it can
never be used to claim a formal E-level on its own.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path


@dataclass(frozen=True)
class AdmissionEvidencePackage:
    freeze_id: str
    strategy_id: str
    strategy_version: str
    admission_decision: str
    reason_codes: tuple[str, ...]
    period_spec_id: str
    period_spec_sha256: str
    rule_set_id: str
    rule_set_sha256: str
    run_locator: str
    run_manifest_sha256: str
    core_package_version: str
    extension_package_version: str
    quant_core_version: str
    claimed_evidence_level: str  # "E4" | "E5" | "E6"

    def payload(self) -> dict:
        return asdict(self)


REQUIRED_NON_EMPTY_FIELDS: tuple[str, ...] = (
    "freeze_id", "strategy_id", "strategy_version", "period_spec_id", "period_spec_sha256",
    "rule_set_id", "rule_set_sha256", "run_locator", "run_manifest_sha256",
    "core_package_version", "extension_package_version", "quant_core_version",
)


def build_evidence_package(**fields) -> AdmissionEvidencePackage:
    return AdmissionEvidencePackage(**fields)


# Only a clean Promote can carry a formal E-level. Watch/Reject/DataBlocked
# describe evidence that did *not* clear the gates, so they may only ever be
# recorded as an `O-` observation, regardless of what was claimed.
FORMAL_LEVEL_DECISIONS: frozenset[str] = frozenset({"Promote"})


def effective_evidence_level(package: AdmissionEvidencePackage) -> str:
    """The level this package may actually claim.

    Downgrades to an `O-` observation level when either
    (a) a required field is missing/empty, or
    (b) the admission decision is not a clean `Promote`.

    A `Reject` package that still advertised "E4" would be exactly the kind
    of overclaim `00_common_framework.md` §4.1 forbids: formal E-levels only
    come from evidence that passed its gates.
    """
    payload = package.payload()
    missing = [field for field in REQUIRED_NON_EMPTY_FIELDS if not payload.get(field)]
    if missing:
        return f"O-{package.claimed_evidence_level}(incomplete: {','.join(missing)})"
    if package.admission_decision not in FORMAL_LEVEL_DECISIONS:
        return f"O-{package.claimed_evidence_level}(decision: {package.admission_decision})"
    return package.claimed_evidence_level


def persist_evidence_package(package: AdmissionEvidencePackage, admission_root: Path) -> Path:
    path = admission_root / f"freeze_id={package.freeze_id}" / "evidence_package.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = package.payload()
    payload["effective_evidence_level"] = effective_evidence_level(package)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")
    return path
