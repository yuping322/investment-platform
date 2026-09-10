"""Signed approval records.

The project never signs its own admission decision (docs §11.2, repo-
conventions.md #10: cross-account exchange objects need `signer_id`,
`key_id` and a signature). This module can *build* a record shaped like a
real signed approval and can *verify* one -- it is the verification path
that matters at runtime; building one here is only for the template's own
fixture chain and tests.

**The default signing key is an insecure, clearly-labeled fixture.** A real
project must inject `{PROJECT_ID}_APPROVAL_KEY_<KEY_ID>` from an actual
secret manager before any non-fixture use; the key itself must never enter
a profile or artifact in plaintext.
"""

from __future__ import annotations

import hashlib
import hmac
import os
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone

from ..artifacts import sha256_json
from ..config.schema import PROJECT_ID

_KEY_ENV_PREFIX = f"{PROJECT_ID.upper()}_APPROVAL_KEY_"


@dataclass(frozen=True)
class ApprovalRecord:
    freeze_id: str
    strategy_id: str
    strategy_version: str
    from_state: str
    to_state: str
    decided_at: str
    expires_at: str
    approver_id: str
    signer_id: str
    key_id: str
    reason_codes: tuple[str, ...]
    evidence_ref_ids: tuple[str, ...]
    decision_hash: str
    signature: str

    def payload(self) -> dict:
        return asdict(self)

    def _signable_fields(self) -> dict:
        data = asdict(self)
        data.pop("decision_hash")
        data.pop("signature")
        return data


def _signing_key(key_id: str) -> bytes:
    env_var = f"{_KEY_ENV_PREFIX}{key_id.upper()}"
    raw = os.environ.get(env_var)
    if raw is None:
        # INSECURE fixture fallback -- deterministic, documented, never used
        # for anything but the template's own fixture chain and tests.
        raw = f"INSECURE-FIXTURE-KEY-{key_id}-DO-NOT-USE-IN-PRODUCTION"
    return raw.encode("utf-8")


def _sign(signable: dict, *, key_id: str) -> tuple[str, str]:
    decision_hash = sha256_json(signable)
    signature = hmac.new(_signing_key(key_id), decision_hash.encode("utf-8"), hashlib.sha256).hexdigest()
    return decision_hash, signature


def build_approval(
    *,
    freeze_id: str,
    strategy_id: str,
    strategy_version: str,
    from_state: str,
    to_state: str,
    approver_id: str,
    signer_id: str,
    key_id: str,
    reason_codes: tuple[str, ...] = (),
    evidence_ref_ids: tuple[str, ...] = (),
    valid_days: int = 90,
    decided_at: datetime | None = None,
) -> ApprovalRecord:
    decided = decided_at or datetime.now(timezone.utc)
    expires = decided + timedelta(days=valid_days)
    signable = {
        "freeze_id": freeze_id,
        "strategy_id": strategy_id,
        "strategy_version": strategy_version,
        "from_state": from_state,
        "to_state": to_state,
        "decided_at": decided.isoformat(),
        "expires_at": expires.isoformat(),
        "approver_id": approver_id,
        "signer_id": signer_id,
        "key_id": key_id,
        "reason_codes": tuple(reason_codes),
        "evidence_ref_ids": tuple(evidence_ref_ids),
    }
    decision_hash, signature = _sign(signable, key_id=key_id)
    return ApprovalRecord(**signable, decision_hash=decision_hash, signature=signature)


def verify_approval(record: ApprovalRecord, *, now: datetime | None = None) -> list[str]:
    """Return reason codes for verification failures; empty means valid."""
    reasons: list[str] = []
    signable = record._signable_fields()
    expected_hash, expected_signature = _sign(signable, key_id=record.key_id)
    if expected_hash != record.decision_hash or not hmac.compare_digest(
        expected_signature, record.signature
    ):
        reasons.append("governance_approval_signature_invalid")
    current = now or datetime.now(timezone.utc)
    expires_at = datetime.fromisoformat(record.expires_at)
    if current > expires_at:
        reasons.append("governance_approval_expired")
    return reasons
