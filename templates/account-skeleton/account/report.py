"""报告层：产出 AccountReport，交给 investment-platform 做跨账户汇总。

字段对齐 docs/architecture/portfolio-coordination.md 的 AccountReport。
骨架只实现其中的必填子集；真实仓库按该文档补齐 exposures 等字段。

平台只读这份报告，不读账本内部结构——这是账户与平台之间唯一的接口。
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from account.ledger import Ledger


@dataclass(frozen=True)
class AccountReport:
    schema_version: str
    account_id: str
    as_of: datetime
    evidence_level: str  # E0..E6，由 investment-platform 的判据决定
    project_state: str  # RESEARCH / VALIDATED / PAPER / ACTIVE / PAUSED / RETIRED
    nav_cny: Decimal
    cash_cny: Decimal
    gross_exposure_cny: Decimal
    realized_pnl_cny: Decimal
    total_fees_cny: Decimal
    positions_hash: str
    unresolved_reconciliation_count: int

    def to_json(self) -> str:
        payload = {
            k: (str(v) if isinstance(v, (Decimal, datetime)) else v)
            for k, v in self.__dict__.items()
        }
        return json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True)


def positions_hash(ledger: Ledger) -> str:
    """持仓内容哈希，供平台校验报告未被篡改、以及幂等去重。"""
    items = sorted((symbol, ledger.quantity(symbol)) for symbol in ledger.lots)
    blob = json.dumps(items, sort_keys=True).encode("utf-8")
    return hashlib.sha256(blob).hexdigest()[:16]


def build_report(
    ledger: Ledger,
    prices: dict[str, Decimal],
    *,
    account_id: str,
    schema_version: str,
    as_of: datetime,
    evidence_level: str = "E0",
    project_state: str = "RESEARCH",
) -> AccountReport:
    return AccountReport(
        schema_version=schema_version,
        account_id=account_id,
        as_of=as_of,
        evidence_level=evidence_level,
        project_state=project_state,
        nav_cny=ledger.equity(prices),
        cash_cny=ledger.cash,
        gross_exposure_cny=ledger.market_value(prices),
        realized_pnl_cny=ledger.realized_pnl,
        total_fees_cny=ledger.total_fees,
        positions_hash=positions_hash(ledger),
        unresolved_reconciliation_count=0,
    )
