# 跨账户资本协调与组合发布

> 状态：Accepted v1.1
>
> 生效日期：2026-09-05
>
> 所有者：`investment-platform` 维护者
>
> 取代：v1.0（2026-09-04）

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
        "instrument", "issuer", "industry", "market", "currency", "strategy_mechanism"
    ]
    key: str
    signed_value_cny: Decimal
    gross_value_cny: Decimal
    nav_weight: float
    valued_at: datetime
    taxonomy_id: str
    taxonomy_version: str


@dataclass(frozen=True)
class FactorExposure:
    factor_id: str
    beta: float
    beta_notional_cny: Decimal
    model_version: str
    valued_at: datetime


@dataclass(frozen=True)
class StressScenarioResult:
    scenario_id: str
    horizon_sessions: int
    loss_cny: Decimal
    methodology_version: str
    valued_at: datetime


@dataclass(frozen=True)
class CapacityEstimate:
    capacity_cny: Decimal
    max_participation_rate: float
    liquidation_sessions: int
    estimated_at: datetime
    methodology_version: str
    confidence: Literal["LOW", "MEDIUM", "HIGH"]


@dataclass(frozen=True)
class AccountReport:
    schema_version: str
    report_id: str
    account_id: str
    strategy_id: str
    strategy_version: str
    as_of: datetime
    created_at: datetime
    expires_at: datetime
    nav_cny: Decimal
    cash_cny: Decimal
    gross_exposure_cny: Decimal
    net_exposure_cny: Decimal
    capacity: CapacityEstimate
    stress_results: tuple[StressScenarioResult, ...]
    unresolved_reconciliation_count: int
    positions_hash: str
    exposures: tuple[ExposureRecord, ...]
    factor_exposures: tuple[FactorExposure, ...]
    source_run_id: str
    signer_id: str
    key_id: str
    report_hash: str
    signature: str
```

`ExposureRecord` 的 `signed_value_cny` 用于净暴露，`gross_value_cny` 必须非负且用于集中度；
两者不能互相替代。

报告金额使用 `Decimal`，第一版统一折算为 CNY；原始币种金额和 FX 时间戳在产生跨币种账户时
作为新 schema 的必填字段加入，不能静默换算。账户只报告自身事实，不得自报项目状态或证据
等级；平台必须从下一节的权威准入决定读取这两个值。

### 2.2 AdmissionDecision

```python
@dataclass(frozen=True)
class AdmissionDecision:
    schema_version: str
    decision_id: str
    account_id: str
    strategy_id: str
    strategy_version: str
    project_state: Literal["VALIDATED", "PAPER", "ACTIVE", "PAUSED", "RETIRED"]
    evidence_level: Literal["E4", "E5", "E6"]
    evidence_ref_ids: tuple[str, ...]
    decided_at: datetime
    expires_at: datetime
    policy_version: str
    reason_codes: tuple[str, ...]
    approver_id: str
    signer_id: str
    key_id: str
    decision_hash: str
    signature: str
```

`AdmissionDecision` 由平台根据不可变证据引用产生。账户不能签发或修改自己的准入决定；证据
过期、策略版本变化或停止条件触发时，平台追加新的决定，历史决定不覆盖。

### 2.3 CapitalPoolSnapshot 与 CapitalAllocation

```python
@dataclass(frozen=True)
class CapitalPoolSnapshot:
    schema_version: str
    pool_id: str
    as_of: datetime
    created_at: datetime
    expires_at: datetime
    total_capital_cny: Decimal
    minimum_reserve_cny: Decimal
    source_fingerprint: str
    snapshot_hash: str
    signer_id: str
    key_id: str
    signature: str


@dataclass(frozen=True)
class CapitalAllocation:
    allocation_id: str
    account_id: str
    allocation_kind: Literal["PAPER_NOTIONAL", "REAL_CAPITAL"]
    approved_capital_cny: Decimal
    max_gross_exposure_cny: Decimal
    max_stress_loss_cny: Decimal
    effective_from: datetime
    effective_to: datetime
    reason_codes: tuple[str, ...]
```

`PAPER_NOTIONAL` 只用于 G5 模拟，不代表可划拨资金；`REAL_CAPITAL` 只可发给达到 E5、获准进入
G6 的 `ACTIVE` 账户。

### 2.4 PortfolioRelease 与阻断决定

```python
@dataclass(frozen=True)
class PortfolioRelease:
    schema_version: str
    release_id: str
    decided_at: datetime
    effective_from: datetime
    expires_at: datetime
    policy_version: str
    capital_pool_id: str
    input_report_ids: tuple[str, ...]
    admission_decision_ids: tuple[str, ...]
    allocations: tuple[CapitalAllocation, ...]
    aggregate_exposures: tuple[ExposureRecord, ...]
    aggregate_factor_exposures: tuple[FactorExposure, ...]
    aggregate_stress_results: tuple[StressScenarioResult, ...]
    supersedes_release_id: str | None
    approver_id: str
    signer_id: str
    key_id: str
    release_hash: str
    signature: str


@dataclass(frozen=True)
class BlockedPortfolioDecision:
    schema_version: str
    decision_id: str
    decided_at: datetime
    policy_version: str
    capital_pool_id: str
    input_report_ids: tuple[str, ...]
    admission_decision_ids: tuple[str, ...]
    reason_codes: tuple[str, ...]
    decision_hash: str
    signer_id: str
    key_id: str
    signature: str
```

`PortfolioRelease` 是资本额度的唯一权威发布物。账户必须验证 schema、hash、有效期、账户 ID
、签名和额度后才能采用；发布物不能包含策略参数，也不能直接变更账户持仓。发布物创建后永不
改变状态：到期由当前时间派生，被替代由更新发布物的 `supersedes_release_id` 派生；失败尝试写成
`BlockedPortfolioDecision`，不能制造一个后来需要变状态的 release。

## 3. 资本分配政策

分配不是按历史 Sharpe 自动排序。每次决策按以下顺序执行：

1. 资格过滤：将账户报告与平台签发且未过期的 `AdmissionDecision` 连接；`PAPER/E4` 只能获模拟名义额度，`ACTIVE/E5+` 才能获真实资本；
2. 操作过滤：存在重大未核对差异、过期报告或停止条件的账户额度不得增加；
3. 容量上限：额度不超过账户已验证容量和流动性压力容量；
4. 风险预算：只聚合同一 `scenario_id`、期限、方法版本和估值时点的压力结果，并应用毛/净敞口和机制集中度上限；
5. 跨账户约束：聚合同标的、发行人、行业、市场、货币和因子暴露；
6. 现金缓冲：以签名的 `CapitalPoolSnapshot` 为资金上限，保留不可被账户重复分配的最低现金；
7. 人工审批：记录输入报告、政策版本、理由码和有效期。

初始政策采用显式上下限和人工权重，不根据近期表现自动增减资。任何优化算法都只能提出候选
分配，不能绕过资格、容量、对账或人工批准。

## 4. 跨账户聚合规则

- 同一 `instrument_id` 的多账户持仓先按带符号市值相加，同时保留 gross 之和；
- 发行人、行业和市场暴露使用当期版本化映射，不用当前分类回填历史；
- long/short 不得只看净额，gross、net 和单边压力同时报告；
- 未知或过期的分类进入 `UNKNOWN`，不得被丢弃；
- 不同估值时间、币种或价格来源不能静默相加；
- 行业、发行人和机制暴露只有 taxonomy ID 与版本一致时才能合并；不一致时先映射并保留映射版本；
- 因子暴露只有 factor ID、模型版本和估值时间一致时才能比较，不与普通 CNY 市值字段混用；
- 压力损失只有情景、期限、方法版本和估值时间一致时才能聚合；不一致则阻断，不取最大值或直接相加；
- 账户 NAV 合计必须与平台接收的报告合计一致，平台不重算账户账本；
- 同一报告或发布 ID 重复到达必须幂等，hash 不同则阻断。

## 5. Fail-closed 条件

出现以下任一情况，不生成 `PortfolioRelease`，而是追加 `BlockedPortfolioDecision`；已有账户只能
按最近仍有效发布降低风险：

- 任一拟增资账户报告缺失、过期或 hash 校验失败；
- 重大 reconciliation 差异未解决；
- 汇总后突破组合级标的、发行人、行业、市场、货币或压力损失上限；
- 额度合计超过可分配资本；
- schema、单位、币种或估值时间不明确；
- 平台准入决定缺失、过期、签名无效，或其证据等级、项目状态不满足政策版本要求；
- 报告、资本池或分类/压力方法的签名、版本和时效不能验证。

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

所有报告、决定和发布只追加不覆盖。更正通过新 ID 与 `supersedes_release_id` 完成；不得修改已被
账户采用的历史发布。第一版至少月度重新发布，重大对账、风险或资本变化时追加阻断决定或替代
发布。hash、规范化和签名遵守[跨仓库共同约定](repo-conventions.md)第 4 节。

## 7. 与 quant-core 的关系

纯风险聚合或优化若属于确定型计算，有独立预期结果和差分测试即可进入 core；若口径由业务语义
决定，则须两个真实消费者一致。`AccountReport`、
`CapitalAllocation`、`PortfolioRelease`、审批、I/O 和生命周期始终属于业务平台。core 不读取、
保存或批准这些对象。
