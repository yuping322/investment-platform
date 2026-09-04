# 跨账户资本协调与组合发布

> 状态：Accepted v1.0
>
> 日期：2026-09-04

## 1. 目的与边界

`investment-platform` 负责决定哪些独立账户可以获得多少资本，并汇总跨账户风险；它不生成
账户内部信号、订单或成交，也不替账户维护账本。

第一版采用人工审批和版本化文件交换，不自动划拨资金。每个账户即使平台不可用，仍可完成
既有资本额度内的日常运行；没有有效发布或发布过期时，不得增加风险敞口。

## 2. 交换对象

### 2.1 AccountReport

每个账户在决策日前提交一个不可变报告：

```python
@dataclass(frozen=True)
class ExposureRecord:
    dimension: Literal[
        "instrument", "issuer", "industry", "market", "currency", "factor", "strategy_mechanism"
    ]
    key: str
    signed_value_cny: Decimal
    gross_value_cny: Decimal
    nav_weight: float
    valued_at: datetime
    source_version: str


@dataclass(frozen=True)
class AccountReport:
    schema_version: str
    report_id: str
    account_id: str
    project_state: Literal["RESEARCH", "VALIDATED", "PAPER", "ACTIVE", "PAUSED", "RETIRED"]
    evidence_level: Literal["E0", "E1", "E2", "E3", "E4", "E5", "E6"]
    as_of: datetime
    nav_cny: Decimal
    cash_cny: Decimal
    gross_exposure_cny: Decimal
    net_exposure_cny: Decimal
    capacity_cny: Decimal
    stress_loss_cny: Decimal
    unresolved_reconciliation_count: int
    positions_hash: str
    exposures: tuple[ExposureRecord, ...]
    source_run_id: str
    report_hash: str
```

`ExposureRecord` 的 `signed_value_cny` 用于净暴露，`gross_value_cny` 必须非负且用于集中度；
两者不能互相替代。

报告金额使用 `Decimal`，第一版统一折算为 CNY；原始币种金额和 FX 时间戳在产生跨币种账户时
作为新 schema 的必填字段加入，不能静默换算。

### 2.2 CapitalAllocation

```python
@dataclass(frozen=True)
class CapitalAllocation:
    account_id: str
    approved_capital_cny: Decimal
    max_gross_exposure_cny: Decimal
    max_stress_loss_cny: Decimal
    effective_from: datetime
    effective_to: datetime
    reason_codes: tuple[str, ...]
```

### 2.3 PortfolioRelease

```python
@dataclass(frozen=True)
class PortfolioRelease:
    schema_version: str
    release_id: str
    decided_at: datetime
    effective_from: datetime
    expires_at: datetime
    policy_version: str
    input_report_ids: tuple[str, ...]
    allocations: tuple[CapitalAllocation, ...]
    aggregate_exposures: tuple[ExposureRecord, ...]
    status: Literal["APPROVED", "BLOCKED", "SUPERSEDED", "EXPIRED"]
    approver: str
    release_hash: str
```

`PortfolioRelease` 是资本额度的唯一权威发布物。账户必须验证 schema、hash、有效期、账户 ID
和额度后才能采用；发布物不能包含策略参数，也不能直接变更账户持仓。

## 3. 资本分配政策

分配不是按历史 Sharpe 自动排序。每次决策按以下顺序执行：

1. 资格过滤：只有 `PAPER` 或 `ACTIVE` 且达到相应证据门槛的账户可获新增资本；
2. 操作过滤：存在重大未核对差异、过期报告或停止条件的账户额度不得增加；
3. 容量上限：额度不超过账户已验证容量和流动性压力容量；
4. 风险预算：应用账户最大回撤、压力损失、毛/净敞口和机制集中度上限；
5. 跨账户约束：聚合同标的、发行人、行业、市场、货币和因子暴露；
6. 现金缓冲：组合层保留明确、不可被账户重复分配的现金；
7. 人工审批：记录输入报告、政策版本、理由码和有效期。

初始政策采用显式上下限和人工权重，不根据近期表现自动增减资。任何优化算法都只能提出候选
分配，不能绕过资格、容量、对账或人工批准。

## 4. 跨账户聚合规则

- 同一 `instrument_id` 的多账户持仓先按带符号市值相加，同时保留 gross 之和；
- 发行人、行业和市场暴露使用当期版本化映射，不用当前分类回填历史；
- long/short 不得只看净额，gross、net 和单边压力同时报告；
- 未知或过期的分类进入 `UNKNOWN`，不得被丢弃；
- 不同估值时间、币种或价格来源不能静默相加；
- 账户 NAV 合计必须与平台接收的报告合计一致，平台不重算账户账本；
- 同一报告或发布 ID 重复到达必须幂等，hash 不同则阻断。

## 5. Fail-closed 条件

出现以下任一情况，发布状态为 `BLOCKED`，已有账户只能按最近仍有效发布降低风险：

- 任一拟增资账户报告缺失、过期或 hash 校验失败；
- 重大 reconciliation 差异未解决；
- 汇总后突破组合级标的、发行人、行业、市场、货币或压力损失上限；
- 额度合计超过可分配资本；
- schema、单位、币种或估值时间不明确；
- 证据等级、项目状态或容量不满足政策版本要求。

## 6. 发布和审计流程

```text
账户生成 AccountReport
        ↓ schema/hash/时效检查
平台聚合暴露并生成候选分配
        ↓ 资格/容量/风险/fail-closed
人工批准 PortfolioRelease
        ↓
账户校验并在 effective_from 后采用额度
        ↓
下一周期用新 AccountReport 复核
```

所有报告和发布只追加不覆盖。更正通过新 ID 和 `SUPERSEDED` 关系完成；不得修改已被账户采用
的历史发布。第一版至少月度重新发布，重大对账、风险或资本变化时立即失效并重新审批。

## 7. 与 quant-core 的关系

平台可以在满足两个真实消费者规则后复用纯风险聚合或优化函数，但 `AccountReport`、
`CapitalAllocation`、`PortfolioRelease`、审批、I/O 和生命周期始终属于业务平台。core 不读取、
保存或批准这些对象。
