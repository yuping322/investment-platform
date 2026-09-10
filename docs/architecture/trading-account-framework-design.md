# CNY 现金股票与 ETF 生产账户参考设计

> 状态：Accepted v1.3
>
> 生效日期：2026-09-10
>
> 所有者：`investment-platform` 账户架构维护者
>
> 取代：v1.2（2026-09-05）；本次只更新 §3.1 与 §29 与
> [决定记录 0001](decision-0001-multi-strategy-per-project.md)一致，不改变其余账户能力约束
>
> 适用阶段：完成 G4、获平台批准进入 G5 前向模拟的账户
>
> 本文不适用于普通策略研究。`research/<objective>/` 默认遵循
> [小型策略研究项目规范](strategy-project-conventions.md)，只实现可用数据、目标权重、成本后
> 回测和研究结论。不得因为本文列出某个模块或领域对象，就在研究阶段提前创建它。

## 1. 文档目的

本文定义策略通过封存验证、准备进入前向模拟后所需的最小账户能力。目标不是建设一个支持任意
资产、任意频率、任意策略的通用量化平台，而是让每个获准账户围绕一种收益机制形成可验证、
可运行、可审计的端到端闭环：

```text
原始数据 → 可交易数据 → 信号 → 目标持仓
         → 订单规划 → 模拟或实际成交 → 账户账本
         → 收益归因 → 每日订单 → 次日成交核对
```

下列三个示例项目在代码层保持独立，在以下事实语义上保持兼容：

- 时间：什么时候产生、什么时候可知、什么时候决策、什么时候生效；
- 标识：运行、快照、信号、目标、订单和成交的稳定 ID；
- 单位：价格、金额、股数、百分比和基点；
- 账本：成交、现金变动和公司行动是改变现金或持仓的权威账户事件；
- 产物：每一步的输入、输出、配置和哈希都能够重放；
- 失败：数据或状态不确定时停止，不猜测、不补默认值。

本文既是架构说明，也是后续建仓库、拆任务、代码审查和验收的依据。

## 2. 决策摘要

### 2.1 三个示例项目

| 项目 | 收益机制 | 交易频率 | 持仓模型 | 当前定位 |
|---|---|---|---|---|
| ETF 趋势与防守 | 跨资产趋势延续与现金防守 | 周频为主 | 目标权重快照 | 首个工程参考候选；当前证据不足以表示已准入 |
| 低换手均值回归 | 低换手环境中的短期超跌修复 | 日频 | 多批次、固定期限持仓 | 主 Alpha 研究与生产候选 |
| 盈利公告信息扩散 | 盈利信息被市场缓慢吸收 | 事件驱动/日频 | 事件批次、到期退出 | 先验证，后生产化 |

### 2.2 不建立共享业务运行时

第一阶段不建立策略插件系统、服务总线、中心化业务编排或统一万能回测引擎。各项目保持独立的
收益机制和业务闭环；确定型计算有独立正确性证据即可选择性依赖 `quant-core`，语义型计算须由
两个真实业务消费者证明一致后才能下沉。

推荐的兼容方式是：

1. 在本文中冻结公共语义；
2. 业务契约始终由业务项目拥有；`quant-core` 尚未实现的公共计算也先在业务项目本地实现；
3. 跨项目只交换带版本号的 Parquet/JSON 产物；
4. 确定型计算按独立预期结果和差分测试下沉；语义型计算等两个项目稳定使用同一种语义后再下沉；
5. 不抽取策略、数据商适配器、资产特有执行政策或业务风险规则；
6. 共享核心不可读取账户状态、生产配置或具体策略身份。

迁移细则以 [quant-core 使用边界、准入与迁移](quant-core-boundary.md) 为准。

### 2.3 完整不等于复杂

不能省略的部分：

- PIT/时间点真实性；
- 数据契约和质量检查；
- 真实交易日；
- T+1、停牌、涨跌停和部分成交；
- 成本、滑点、冲击和容量；
- 现金、持仓、NAV 账本；
- 回测与每日运行使用同一信号和目标代码；
- 实际成交核对；
- 运行产物与配置哈希。

可以暂不实现的部分：

- Web UI；
- 数据库服务；
- 消息队列；
- 策略插件发现；
- 多用户权限；
- 自动券商下单；
- 通用因子注册中心；
- 机器学习训练平台；
- 通用表达式 DSL；
- 分布式计算；
- 通用风险模型；
- 复杂图表和报告服务。

### 2.4 第一版资产范围

本框架 v1.1 只覆盖 CNY 现金股票与 ETF 账户，不声称支持期货、期权、融资融券、跨币种或
多腿交易。目标 02、05、11、12 以及使用期货载体的目标 09，必须先完成独立的合约乘数、
保证金、逐日盯市、做空/借券、换月、多腿、FX 现金和对账模型，再申请扩展框架主版本。

上述模型完成前，这些目标最多停留在数据可行性或最小证伪阶段，不得进入 paper/daily。

## 3. 设计原则

### 3.1 一个项目只对应一个 P&L

一个仓库只有一个统一组合/账本身份、一套执行、成本和 DailyPnL 口径；生产入口不得在多个互斥的
生产配置之间动态选择。这不再要求"只有一个生产策略"：一个项目可以同时承载多个受准入约束的
候选策略，只要它们共用同一个统一组合发布——完整条件见
[决定记录 0001](decision-0001-multi-strategy-per-project.md)与
[策略方向项目模板体系设计](strategy-project-template-system.md)第 5 节。研究变体可以存在，
但不能被生产入口动态选择；哪些策略在本次运行中生效，只能来自外部批准的组合发布，不是运行时
猜测。

### 3.2 事实优先于对象抽象

接口围绕以下事实建立：

- 某份数据在某一时刻是否已知；
- 某个信号为何产生；
- 某个目标持仓为何存在；
- 某笔订单是否成交；
- 成交如何改变现金与持仓；
- 实际收益为什么偏离模型收益。

不围绕“以后可能有几十种实现”设计继承树。

### 3.3 权威账户事件是账本唯一写入来源

信号、目标持仓和订单都只是意图。交易引起的变化只能来自 `Fill`；非交易变化只能来自经过验证、
可重放的 `CashMovement` 或 `CorporateActionEvent`。三者统称权威账户事件，除此之外任何模块不得
直接改写现金和持仓。

禁止：

- 生成订单后直接把目标权重写成当前持仓；
- 因缺少成交回报而假设全部成交；
- 在实际模式中用模型成交替换实际成交；
- 修改历史成交来修复当前账本。

### 3.4 时间必须显式

每条关键记录至少区分：

- `event_at`：市场或业务事件发生时间；
- `published_at`：外部来源首次公开该版本的时间；
- `known_at`：该版本最早可被策略合法使用的时间；
- `decision_at`：策略正式决策时间；
- `effective_from`：目标或订单最早可以生效的时间；
- `ingested_at`：数据进入本地系统的时间。

`trade_date` 不能替代上述时间戳。

字段含义以 [共同研究框架 §5.1](../profit_objectives/00_common_framework.md#51-点时可得性) 为权威。
`known_cutoff` 是一次运行的参数而不是记录属性；可见记录必须满足
`known_at <= known_cutoff <= decision_at < effective_from`。

### 3.5 Fail closed

出现以下情况时终止当日运行：

- 主键重复；
- 数据缺列或单位不明；
- 数据截止时间超过决策时间；
- 前一日实际成交尚未核对；
- 当前持仓、现金或 NAV 无法对平；
- 生产配置或策略版本发生未授权变化；
- 订单重复；
- 数据快照不能生成稳定哈希。

不允许以空值、零值、虚拟流动性或静态行业作为生产默认值继续运行。

## 4. 系统上下文

```mermaid
flowchart LR
    Vendor[外部数据源] --> Refresh[独立数据刷新]
    Refresh --> Bundle[不可变数据包]
    Bundle --> Account[交易账户项目]

    Account --> Research[历史回测/验证]
    Account --> Paper[前向模拟]
    Account --> Daily[每日订单生成]

    Daily --> File[订单文件]
    File --> Human[人工执行或券商]
    Human --> Statement[成交/持仓/资金回报]
    Statement --> Daily

    Account --> Artifacts[运行产物与账本]
```

生产账户项目读取已经落地并冻结的数据包。联网采集与交易逻辑解耦，避免回测结果随着外部 API 返回变化。

## 5. 模块分层

### 5.1 推荐依赖方向

```mermaid
flowchart TD
    Runner[runner / CLI] --> Data[data]
    Runner --> Strategy[strategy]
    Runner --> Portfolio[portfolio]
    Runner --> Execution[execution]
    Runner --> Ledger[ledger]
    Runner --> Attribution[attribution]
    Runner --> Storage[artifacts]

    Data --> Contracts[contracts]
    Strategy --> Contracts
    Portfolio --> Contracts
    Execution --> Contracts
    Ledger --> Contracts
    Attribution --> Contracts
    Storage --> Contracts

    Strategy -.不得依赖.-> Execution
    Strategy -.不得依赖.-> Ledger
    Portfolio -.不得修改.-> Ledger
    Data -.不得调用.-> Strategy
```

### 5.2 框架层职责

| 模块 | 职责 | 不负责 |
|---|---|---|
| `contracts` | 数据结构、枚举、字段验证、版本 | 业务计算 |
| `data` | 读取、规范化、PIT 边界、数据快照 | 选股和调仓 |
| `strategy` | 特征、资格条件、评分、信号 | 账户现金和成交 |
| `portfolio` | 信号到完整目标持仓、组合约束 | 假设订单成交 |
| `execution` | 目标差额、订单、模拟成交和成本 | 决定买什么 |
| `ledger` | 应用成交、现金变动和公司行动，维护现金、持仓和 NAV | 生成信号 |
| `attribution` | 模型与实际收益差异拆分 | 修改历史账本 |
| `daily` | 每日编排、订单导出、成交导入和核对 | 保存隐藏状态 |
| `artifacts` | 原子写入、哈希、清单、运行目录 | 业务决策 |

## 6. 推荐目录

```text
<repository>/
├── README.md
├── pyproject.toml
├── uv.lock
├── configs/
│   ├── production.yaml
│   ├── execution.yaml
│   └── data.yaml
├── src/<package>/
│   ├── contracts/
│   │   ├── context.py
│   │   ├── data.py
│   │   ├── signal.py
│   │   ├── portfolio.py
│   │   ├── execution.py
│   │   ├── ledger.py
│   │   └── validation.py
│   ├── data/
│   │   ├── provider.py
│   │   ├── normalize.py
│   │   ├── validate.py
│   │   ├── pit.py
│   │   ├── calendar.py
│   │   └── snapshot.py
│   ├── strategy/
│   │   ├── features.py
│   │   ├── eligibility.py
│   │   └── signal.py
│   ├── portfolio/
│   │   ├── target.py
│   │   ├── constraints.py
│   │   └── order_planner.py
│   ├── execution/
│   │   ├── simulator.py
│   │   ├── tradability.py
│   │   └── costs.py
│   ├── ledger/
│   │   ├── apply_events.py
│   │   ├── valuation.py
│   │   └── repository.py
│   ├── attribution/
│   │   ├── pnl.py
│   │   └── execution_gap.py
│   ├── daily/
│   │   ├── generate_orders.py
│   │   ├── import_fills.py
│   │   └── reconcile.py
│   ├── artifacts/
│   │   ├── hashing.py
│   │   ├── manifest.py
│   │   └── atomic_write.py
│   ├── runner.py
│   └── cli.py
├── tests/
│   ├── unit/
│   ├── integration/
│   ├── invariants/
│   └── fixtures/
└── var/
    ├── data/
    ├── runs/
    ├── paper/
    ├── ledger/
    └── reconciliation/
```

`var/` 是运行状态与产物，不进入 Python 包。策略代码不得读取历史回测结果、报告或其他研究产物来决定当天信号。

## 7. 公共领域模型

以下接口表达公共语义。每个项目可以删去不用的字段，但不得改变保留字段的含义。

本版契约只覆盖 CNY 现金股票与 ETF 账户。证券标识使用
`VENUE:LOCAL_SYMBOL:INSTRUMENT_TYPE` 形式的稳定 `instrument_id`；供应商代码只在 adapter 中
出现。权威金额使用 `Decimal` 并按人民币分量化，权重、分数和统计量可以使用 `float`。

```python
from decimal import Decimal
```

### 7.1 RunContext

```python
@dataclass(frozen=True)
class RunContext:
    run_id: str
    mode: Literal["backtest", "paper", "daily"]
    as_of_date: date
    known_cutoff: datetime
    decision_at: datetime
    effective_from: datetime
    data_snapshot_id: str
    strategy_id: str
    strategy_version: str
    code_commit: str
    config_hash: str
    dependency_lock_hash: str
    python_version: str
    quant_core_version: str | None
```

不变量：

```text
known_cutoff <= decision_at < effective_from
每条被读取的记录满足 known_at <= known_cutoff
```

### 7.2 DatasetRef 与 DataSnapshot

```python
@dataclass(frozen=True)
class DatasetRef:
    dataset_id: str
    schema_version: str
    path: Path
    row_count: int
    primary_key: tuple[str, ...]
    min_event_at: datetime | None
    max_event_at: datetime | None
    max_known_at: datetime | None
    unit_contract: str
    sha256: str


@dataclass(frozen=True)
class DataSnapshot:
    snapshot_id: str
    created_at: datetime
    datasets: Mapping[str, DatasetRef]
    fingerprint: str
    status: Literal["PASS", "WARN", "BLOCKED"]
    issues: tuple[str, ...] = ()
```

### 7.3 SignalRecord 与 SignalBatch

```python
@dataclass(frozen=True)
class SignalRecord:
    signal_id: str
    signal_date: date
    instrument_id: str
    score_raw: float
    score: float
    rank_pct: float
    desired_position: Literal["long", "flat"]
    recommended_holding_days: int
    known_at: datetime
    decision_at: datetime
    reason_code: str
    source_snapshot_id: str


@dataclass(frozen=True)
class SignalBatch:
    run_id: str
    strategy_id: str
    strategy_version: str
    status: Literal["READY", "NO_SIGNAL", "DATA_BLOCKED"]
    records: tuple[SignalRecord, ...]
    batch_hash: str
    reason_codes: tuple[str, ...] = ()
```

信号数据禁止出现：

```text
fwd_ret
future_return
actual_fill_price
realized_pnl
next_open
next_vwap
```

### 7.4 TargetSnapshot

```python
@dataclass(frozen=True)
class TargetPosition:
    target_position_id: str
    instrument_id: str
    target_weight: float
    source_signal_ids: tuple[str, ...]
    cohort_id: str | None
    planned_exit_date: date | None
    reason_code: str


@dataclass(frozen=True)
class TargetSnapshot:
    target_id: str
    as_of_date: date
    effective_from: datetime
    positions: tuple[TargetPosition, ...]
    cash_target_weight: float
    is_full_snapshot: bool
    target_hash: str
```

不变量：

```text
所有 target_weight >= 0
sum(target_weight) + cash_target_weight == 1
ETF 等无批次账户中同一 instrument_id 不重复
批次账户中 (instrument_id, cohort_id) 不重复，允许同一 instrument_id 属于多个 cohort
每个 target_position_id 稳定且唯一
相同输入产生相同 target_hash
```

### 7.5 OrderBatch

```python
@dataclass(frozen=True)
class OrderIntent:
    order_id: str
    client_order_id: str
    target_id: str
    planned_trade_date: date
    instrument_id: str
    side: Literal["buy", "sell"]
    order_type: Literal["market", "limit", "vwap", "manual"]
    limit_price_cny: Decimal | None
    time_in_force: Literal["DAY", "IOC", "FOK"]
    not_before: datetime
    expires_at: datetime
    max_price_deviation_bps: float
    requested_shares: int
    requested_notional_cny: Decimal
    reference_price_cny: Decimal
    previous_weight: float
    target_weight: float
    source_target_position_ids: tuple[str, ...]
    reason_code: str


@dataclass(frozen=True)
class OrderBatch:
    order_batch_id: str
    target_id: str
    planned_trade_date: date
    orders: tuple[OrderIntent, ...]
    batch_hash: str
```

订单规划器先按 `instrument_id` 聚合多个 cohort 的目标权重，再产生一个可执行净订单，并在
`source_target_position_ids` 中保留全部批次来源。它只能读取已经确认的账户快照，不能更新账户
状态。

### 7.6 FillBatch

```python
@dataclass(frozen=True)
class Fill:
    fill_id: str
    client_order_id: str
    instrument_id: str
    side: Literal["buy", "sell"]
    trade_at: datetime
    filled_shares: int
    fill_price_cny: Decimal
    commission_cny: Decimal
    tax_cny: Decimal
    exchange_fee_cny: Decimal
    source: Literal["simulator", "broker", "manual"]


@dataclass(frozen=True)
class OrderOutcome:
    client_order_id: str
    status: Literal["FILLED", "PARTIAL", "REJECTED", "CANCELLED", "EXPIRED"]
    requested_shares: int
    filled_shares: int
    reason_code: str | None


@dataclass(frozen=True)
class FillBatch:
    fill_batch_id: str
    order_batch_id: str
    fills: tuple[Fill, ...]
    outcomes: tuple[OrderOutcome, ...]
    source_fingerprint: str
    batch_hash: str
```

`Fill` 只保存真实或模拟的成交事实，`filled_shares` 必须大于零；拒绝、撤单和过期只出现在
`OrderOutcome`，不得制造零数量“成交”。券商不会提供的滑点与冲击不是 Fill 字段，而是在成交后
按冻结基准计算：

```python
@dataclass(frozen=True)
class ExecutionAttribution:
    fill_id: str
    reference_price_cny: Decimal
    slippage_cny: Decimal
    impact_model_cny: Decimal
    methodology_version: str
```

`slippage_cny` 用于解释目标组合与实际成交的差异，不作为额外现金费用再次从账本扣除；显式佣金、
税费和交易所费用才进入现金恒等式。

### 7.7 PortfolioSnapshot

```python
@dataclass(frozen=True)
class PositionLot:
    lot_id: str
    instrument_id: str
    opened_at: datetime
    shares: int
    cost_price_cny: Decimal
    cohort_id: str | None
    planned_exit_date: date | None


@dataclass(frozen=True)
class PortfolioSnapshot:
    account_id: str
    as_of: datetime
    cash_cny: Decimal
    lots: tuple[PositionLot, ...]
    market_value_cny: Decimal
    nav_cny: Decimal
    snapshot_hash: str
```

ETF 项目可以把同一标的的 lot 聚合显示，但账本底层仍保留逐笔成交事实。股票短周期和事件策略必须保留 `cohort_id`。

## 8. 数据流水线

### 8.1 原始数据

原始层保留供应商字段和原始文件，不进行策略过滤。

```text
var/data/raw/<dataset_id>/as_of=<timestamp>/part-*.parquet
var/data/snapshots/<snapshot_id>/manifest.json
```

原始层要求：

- 文件一旦进入已使用快照，不原地覆盖；
- 修订数据形成新快照；
- 保存源 URL/API、参数、响应时间、源文件哈希；
- 原始数值不静默改单位；
- 股票代码规范化发生在 normalized 层；
- 网络失败不会退回旧数据继续生产运行，除非配置明确允许且报告数据年龄。

### 8.2 规范化数据

规范化层统一：

- `instrument_id`；
- `trade_date`；
- 上海时区时间戳；
- 价格为 CNY/份或 CNY/股；
- `volume_shares` 为股或份；
- `amount_cny` 为元；
- 比例字段明确使用 decimal、percentage points 或 bps；
- 主键与重复记录处理规则。

每次单位转换必须在 manifest 中记录，例如：

```json
{
  "field": "net_mf_amount_cny",
  "source_field": "net_mf_amount",
  "source_unit": "10k_cny",
  "multiplier": 10000,
  "target_unit": "cny"
}
```

### 8.3 PIT 视图

```python
class TradableDataView(Protocol):
    @property
    def as_of(self) -> datetime: ...

    def dataset(
        self,
        dataset_id: str,
        *,
        columns: tuple[str, ...],
        lookback_sessions: int | None = None,
    ) -> pd.DataFrame: ...
```

实现必须在数据离开 `data` 模块前完成：

```text
event_at <= as_of
published_at <= known_at <= known_cutoff <= decision_at
effective_from <= as_of < effective_to（如果存在）
```

策略拿不到未声明字段，也拿不到决策时间之后的数据。

### 8.4 可交易性的两个阶段

必须区分：

1. **决策时可知的资格**：上市、退市、历史 ST、股票池成员、历史流动性、当日停牌；
2. **执行时才知道的成交条件**：次日停牌、次日涨跌停锁死、次日开盘跳空、实际成交量。

禁止在历史信号生成阶段使用次日成交条件过滤候选，否则产生前瞻偏差。

## 9. 信号层

### 9.1 输入与输出

```python
def generate_signals(
    view: TradableDataView,
    context: RunContext,
    config: StrategyConfig,
) -> SignalBatch:
    ...
```

信号函数应是确定性的纯计算：

- 不读取账户状态；
- 不写文件；
- 不调用网络；
- 不读取回测报告；
- 不根据未来区间调参；
- 不捕获异常后返回空信号；
- 相同输入产生相同结果和哈希。

### 9.2 `NO_SIGNAL` 与 `DATA_BLOCKED`

- `NO_SIGNAL`：数据完整，但策略条件未触发；
- `DATA_BLOCKED`：无法可靠计算，例如缺少数据、时间戳或字段；
- 二者不能混淆。

`NO_SIGNAL` 可以正常产生现金目标；`DATA_BLOCKED` 必须停止订单生成。

## 10. 目标持仓与组合层

### 10.1 完整目标快照

目标持仓必须描述整个账户，而不是只描述新买入的标的。

```python
def build_target(
    signals: SignalBatch,
    current: PortfolioSnapshot,
    context: RunContext,
    config: PortfolioConfig,
) -> TargetSnapshot:
    ...
```

组合层负责：

- 选择数量；
- 权重分配；
- 单标的上限；
- 总风险资产上限；
- 行业或资产类别上限；
- 现金权重；
- 持仓批次合并；
- 到期批次退出。

组合层不负责：

- 判断次日是否成交；
- 修改当前持仓；
- 计算成交价；
- 使用未来流动性。

### 10.2 短周期批次模型

若每天产生信号且计划持有 5 个交易日，每个批次最多使用策略资金的约 `1/5`：

```text
T 日总目标
= T 日新批次
+ T-1 批次剩余持仓
+ T-2 批次剩余持仓
+ T-3 批次剩余持仓
+ T-4 批次剩余持仓
- 到期或风险退出批次
```

每个批次拥有独立 `cohort_id` 和 `planned_exit_date`。停牌或跌停导致的延迟退出不允许被新的目标快照静默删除。

## 11. 订单规划

```python
def plan_orders(
    target: TargetSnapshot,
    current: PortfolioSnapshot,
    reference_prices: PriceSnapshot,
    config: ExecutionConfig,
) -> OrderBatch:
    ...
```

步骤：

1. 计算目标市值；
2. 计算当前市值；
3. 得到买卖差额；
4. 应用最小调仓阈值；
5. 按最小交易单位取整；
6. 先规划卖出，再规划买入；
7. 对现金进行保守预算；
8. 生成稳定 `client_order_id`；
9. 再次验证目标与订单关系；
10. 写入不可变订单批次。

`client_order_id` 推荐由以下字段生成哈希：

```text
account_id | strategy_id | planned_trade_date | target_id | instrument_id | side
```

重复运行时必须得到同一 ID，防止重复下单。

## 12. 成交模拟

### 12.1 不强行统一模拟器和券商接口

历史模拟：

```python
def simulate_orders(
    orders: OrderBatch,
    execution_bars: ExecutionBars,
    config: ExecutionConfig,
) -> FillBatch:
    ...
```

每日实际执行：

```python
def export_orders(orders: OrderBatch, destination: Path) -> ExportReceipt:
    ...

def import_broker_fills(source: Path) -> FillBatch:
    ...
```

模拟器和券商文件适配器共享 `OrderBatch/FillBatch` 语义即可，不需要共同父类。

### 12.2 成交规则

成交模拟按以下顺序执行：

1. 将计划交易日映射到真实交易日；
2. 查找执行时点价格；
3. 检查缺失行情和停牌；
4. 检查涨跌停锁死；
5. 检查开盘跳空限制；
6. 计算 ADV 与参与率容量；
7. 按交易单位取整；
8. 按现金限制成交；
9. 计算成交价、滑点和冲击；
10. 计算佣金、税费和其他费用；
11. 输出成交、部分成交或拒绝；
12. 保留所有拒绝原因。

卖出成交产生的现金可以供后续买入使用。被拒绝的买入不得自动把资金重新分配给其他标的，除非生产配置明确声明且回测和每日模式都使用相同规则。

### 12.3 成本参数

```python
@dataclass(frozen=True)
class ExecutionConfig:
    price_model: Literal["next_open", "next_vwap", "next_close"]
    commission_rate: float
    tax_rate: float
    fixed_slippage_bps: float
    participation_rate: float
    min_trade_notional_cny: Decimal
    lot_size: int
    max_open_gap: float | None
    cash_buffer: float
```

研究报告至少输出 15、30、50 bps 的成本敏感性。生产只能有一个主成交配置，其他为压力测试。

## 13. 账本

### 13.1 事实表

推荐保存：

```text
var/ledger/orders.parquet
var/ledger/fills.parquet
var/ledger/cash_movements.parquet
var/ledger/corporate_actions.parquet
var/ledger/position_lots.parquet
var/ledger/daily_nav.parquet
var/ledger/snapshots/<date>.json
```

历史记录只追加，不更新。修复通过冲正记录完成。

### 13.2 应用账户事件

```python
@dataclass(frozen=True)
class CashMovement:
    movement_id: str
    event_at: datetime
    kind: Literal["DEPOSIT", "WITHDRAWAL", "DIVIDEND", "INTEREST", "TAX", "FEE", "REVERSAL"]
    amount_cny: Decimal
    source_fingerprint: str


@dataclass(frozen=True)
class CorporateActionEvent:
    action_id: str
    instrument_id: str
    event_at: datetime
    known_at: datetime
    effective_from: datetime
    action_type: Literal["CASH_DIVIDEND", "SPLIT", "MERGER", "RIGHTS", "SYMBOL_CHANGE", "DELISTING"]
    terms_version: str
    source_fingerprint: str
```

公司行动的具体条款按版本化 payload 保存；应用器必须有逐类型守恒测试。外部注资、提款、分红、
利息、税费和冲正进入 `CashMovement`，不得伪造为成交。

```python
def apply_events(
    previous: PortfolioSnapshot,
    fills: FillBatch,
    cash_movements: tuple[CashMovement, ...],
    corporate_actions: tuple[CorporateActionEvent, ...],
    close_prices: PriceSnapshot,
) -> PortfolioSnapshot:
    ...
```

现金恒等式：

```text
期末现金
= 期初现金
+ 净 CashMovement
- 买入成交额
+ 卖出成交额
- 佣金
- 税费
- 其他费用
```

净值恒等式：

```text
期末净值 = 期末现金 + Σ(持仓股数 × 估值价格)
```

误差容忍不应超过人民币 0.01 元；超出则运行失败。

### 13.3 缺失估值

持仓当日停牌时，允许使用最近有效收盘价估值，但必须：

- 标记 `valuation_status=STALE`；
- 记录最近价格日期；
- 不把估值可用等同于可交易；
- 不允许无价格持仓被估值为零。

## 14. 收益归因

### 14.1 基础归因

```text
毛持仓收益
- 佣金
- 税费
- 滑点
- 冲击成本
= 净账户收益
```

### 14.2 模型与实际偏差

```text
目标组合模型收益
- 未成交影响
- 部分成交影响
- 成交价格偏差
- 延迟进入影响
- 延迟退出影响
- 现金拖累
= 模拟或实际收益
```

归因结果必须能追溯到 `signal_id → target_id → order_id → fill_id → lot_id`。

### 14.3 项目特有归因

- ETF：资产选择、权重配置、现金防守、调仓成本；
- 均值回归：信号批次、持有日、换手环境、退出延迟；
- 信息扩散：公告批次、公告季度、信息年龄、持有期衰减。

第一版不建设通用风格风险模型。

## 15. 回测、前向模拟和每日模式

### 15.1 共用部分

三种模式必须共用：

- 数据契约；
- PIT 视图；
- 信号生成；
- 目标持仓；
- 订单规划；
- 账本；
- 收益归因。

### 15.2 唯一允许不同的边界

| 模式 | 数据时钟 | Fill 来源 |
|---|---|---|
| backtest | 历史逐日时钟 | 成交模拟器 |
| paper | 当前真实时钟 | 成交模拟器或人工模拟回报 |
| daily | 当前真实时钟 | 实际成交文件/券商回报 |

禁止维护独立的“回测策略”和“实盘策略”代码。

### 15.3 历史逐日运行

```python
for trade_date in calendar.sessions(start, end):
    reconcile_or_apply_previous_fills(trade_date)
    context = clock.context_at_close(trade_date)
    view = data.view(context)
    signals = generate_signals(view, context, strategy_config)
    target = build_target(signals, ledger.current(), context, portfolio_config)
    orders = plan_orders(target, ledger.current(), prices, execution_config)
    fills = simulate_on_next_session(orders)
    ledger.apply(fills)
```

实现可以优化性能，但优化前后必须与逐日参考实现等价。

## 16. 每日运行与次日核对

```mermaid
sequenceDiagram
    participant Data as 数据快照
    participant Account as 账户项目
    participant Executor as 人工/券商
    participant Ledger as 账本

    Note over Data,Ledger: T-1 收盘后
    Data->>Account: 截止 T-1 已知的数据
    Account->>Executor: T 日订单文件

    Note over Data,Ledger: T 日执行时点
    Executor-->>Account: 实际成交/拒绝/部分成交

    Note over Data,Ledger: T 日收盘后
    Account->>Account: 按 client_order_id 核对
    Account->>Ledger: 仅应用已确认成交
    Ledger-->>Account: 已确认账户快照
    Data->>Account: 截止 T 已知的数据
    Account->>Executor: T+1 日订单文件
```

### 16.1 核对状态

```text
MATCHED
PARTIAL_FILL
MISSING_FILL
UNEXPECTED_FILL
PRICE_DEVIATION
QUANTITY_DEVIATION
DUPLICATE_FILL
BROKER_POSITION_MISMATCH
CASH_MISMATCH
```

### 16.2 核对规则

1. 先按 `client_order_id` 匹配；
2. 缺失 ID 时才允许按日期、证券、方向和数量辅助匹配；
3. 多笔成交可聚合到一个订单，但保留原始明细；
4. 未预期成交不能静默加入账本；
5. 券商持仓、内部持仓和现金必须三方对平；
6. 未解决的重大差异阻止下一批订单生成；
7. 人工修复必须形成带原因和操作者的调整记录。

## 17. 状态机

### 17.1 运行状态

```mermaid
stateDiagram-v2
    [*] --> CREATED
    CREATED --> DATA_READY
    CREATED --> BLOCKED
    DATA_READY --> SIGNAL_READY
    DATA_READY --> NO_SIGNAL
    DATA_READY --> BLOCKED
    SIGNAL_READY --> TARGET_READY
    TARGET_READY --> ORDERS_READY
    ORDERS_READY --> AWAITING_FILLS
    AWAITING_FILLS --> RECONCILED
    AWAITING_FILLS --> BROKEN
    RECONCILED --> LEDGER_POSTED
    LEDGER_POSTED --> COMPLETE
    NO_SIGNAL --> COMPLETE
    BLOCKED --> [*]
    BROKEN --> [*]
    COMPLETE --> [*]
```

### 17.2 项目生命周期

```text
RESEARCH → VALIDATED → PAPER → ACTIVE → PAUSED → RETIRED
```

状态转换使用平台基于冻结证据签发的 `AdmissionDecision`，不由策略或账户自己批准。账户可以
缓存当前决定用于显示和 fail-closed 校验，但缓存不是权威来源；决定的签名、有效期或策略版本
不匹配时，账户不得增加风险。对象契约见[跨账户资本协调与组合发布](portfolio-coordination.md)。

研究阶段、证据等级和项目状态是三条相关但不互相替代的轴。状态转换采用以下最低要求：

| 项目状态 | 对应研究阶段 | 最低证据要求 |
|---|---|---|
| `RESEARCH` | G0–G3 | E0–E3，按实际证据显示 |
| `VALIDATED` | 已完成 G4 | E4 |
| `PAPER` | G5 | E4；达到前向时长后可升 E5 |
| `ACTIVE` | G6–G7 | 进入时至少 E5；真实小额证据通过后为 E6 |
| `PAUSED` | 任意阶段人工暂停 | 保留暂停前等级并记录原因 |
| `RETIRED` | 永久停止 | 保留最终等级和停止证据 |

表中等级是平台决定的最低要求，不授权账户自行把观察结果写成正式 E 等级。`PAPER` 只接受模拟
名义额度；`ACTIVE` 才可能接受真实资本额度。

`quant-core` 不拥有业务生命周期或能力发布等级；账户状态不依赖 core 的版本标签。

## 18. 产物与运行目录

```text
var/runs/run_id=<run_id>/
├── context.json
├── config_snapshot.yaml
├── data_manifest.json
├── data_quality.json
├── signals.parquet
├── signal_summary.json
├── target_positions.parquet
├── target_snapshot.json
├── orders.parquet
├── order_batch.json
├── fills.parquet
├── reconciliation.parquet
├── portfolio_snapshot.json
├── daily_nav.parquet
├── attribution.parquet
├── metrics.json
├── period_board.csv
├── cost_board.csv
├── decision.md
└── run_manifest.json
```

`run_manifest.json` 必须记录运行 ID、代码 commit、配置 hash、数据快照 ID 与版本、Python 版本、
依赖锁文件 hash、`quant-core` 版本（未使用时为 `null`），以及所有产物的路径、schema 版本、
行数和 SHA-256。它与 `context.json` 的重复字段必须完全一致；任一环境字段缺失时，该运行不能
登记为正式证据。写入采用：

1. 临时文件；
2. flush/fsync；
3. 原子 rename；
4. 重新读取并校验哈希。

## 19. 配置管理

生产配置只有一份：

```yaml
schema_version: production_config/1.0
account_id: mean_reversion_main
strategy:
  strategy_id: low_turnover_mean_reversion
  version: v1
  parameters:
    deviation_window: 20
    holding_days: 5
    top_n: 20
portfolio:
  gross_exposure: 0.80
  max_single_name_weight: 0.02
execution:
  price_model: next_vwap
  participation_rate: 0.02
  fixed_slippage_bps: 15
  lot_size: 100
```

要求：

- 启动时生成配置哈希；
- 运行产物保存完整配置副本；
- 未知配置项直接报错；
- 参数没有隐式默认值，除非默认值属于契约；
- 研究配置不能被生产入口加载；
- 生产策略版本变化必须产生新版本号。

## 20. 三个项目的具体实现

### 20.1 ETF 趋势与防守

#### 数据

必需：

- ETF 日行情：`open/high/low/close/volume_shares/amount_cny`；
- ETF 主数据：上市、退市、资产类别、跟踪指数、同质组；
- 交易日历；
- 现金替代资产。

可选：

- NAV/IOPV；
- 跨境底层市场日历；
- 跟踪指数收益。

#### 信号

```text
20 日或冻结窗口收益
+ 低波动排名
+ 绝对趋势过滤
→ 同质 ETF 去重
→ Top K
```

第一版只允许一个冻结公式，不建设特征注册表。

#### 目标持仓

- Top K 风险资产；
- 逆波动或等权；
- 单 ETF 上限；
- 未通过绝对趋势的资金进入现金；
- 周频再平衡；
- 完整目标快照。

#### 执行与归因

- 目标权重差额交易；
- 先卖后买；
- 100 份取整；
- 最小调仓金额；
- ADV 参与率；
- 可选溢价限制；
- 归因到资产选择、权重、现金和成本。

#### 预计规模

| 部分 | 生产代码 | 测试 |
|---|---:|---:|
| contracts/data | 900 | 600 |
| strategy/portfolio | 800 | 600 |
| execution/ledger | 1,200 | 900 |
| daily/attribution/artifacts | 900 | 700 |
| 合计 | 3,800 | 2,800 |

### 20.2 低换手均值回归

#### 数据

必需：

- 股票日行情；
- 成交额与成交量；
- 自由流通换手率；
- 涨跌停价格；
- PIT ST 状态；
- PIT 股票池；
- 交易日历。

可选：

- PIT 行业；
- 流通市值；
- 指数基准。

#### 信号

第一版只验证：

```text
均线偏离
× 低换手环境资格
× 正常波动资格
× 基本可交易资格
```

不加入盈利质量、资金流、机器学习或策略集成。

#### 目标持仓

- 日频生成批次；
- 每日批次使用 `总风险预算 / 持有天数`；
- 批次独立到期；
- 单标的跨批次敞口合并检查；
- 延迟退出批次继续占用风险预算；
- 无有效信号时不强行满仓。

#### 执行与归因

- T+1 开盘或 VWAP；
- 涨跌停、停牌、跳空和容量；
- 最大退出延迟；
- 按信号批次、持有日、换手环境和成本归因。

#### 预计规模

| 部分 | 生产代码 | 测试 |
|---|---:|---:|
| contracts/data | 1,500 | 1,100 |
| strategy/portfolio | 1,300 | 1,000 |
| execution/ledger | 1,700 | 1,300 |
| daily/attribution/artifacts | 1,200 | 900 |
| 合计 | 5,700 | 4,300 |

### 20.3 盈利公告信息扩散

#### 数据

必需：

- 财务指标原始披露记录；
- 公告日期和尽可能精确的时间；
- 报告期；
- 修订版本；
- 股票行情；
- PIT 股票池和行业；
- 涨跌停、ST 与交易日历。

第一阶段如果不能证明财务值在信号时间已经公开，则整个候选事件 `DATA_BLOCKED`。

#### 事件规范化

```text
instrument_id
announcement_id
stat_date
published_at
known_at
revision_no
metric_name
metric_value
source_fingerprint
```

#### 信号

- 只使用已公布的最新版本；
- 不用报告期替代公告日；
- 同日盘后公告最早在下一交易日生效；
- 计算当日横截面排名时只使用当时已知数据；
- 去极值阈值只由当日横截面或过去窗口产生；
- 不使用全历史分位数处理历史数据。

#### 目标、执行和归因

- 每个公告形成事件 `cohort_id`；
- 允许多个日期事件批次重叠；
- 控制单股票和单行业事件拥挤；
- T+1 成交；
- 按事件年龄和持有天数归因收益衰减。

#### 预计规模

| 部分 | 生产代码 | 测试 |
|---|---:|---:|
| contracts/data/PIT | 2,200 | 1,700 |
| strategy/portfolio | 1,400 | 1,100 |
| execution/ledger | 1,700 | 1,300 |
| daily/attribution/artifacts | 1,300 | 1,000 |
| 合计 | 6,600 | 5,100 |

在 PIT 时间戳未验证前，本项目只实现到验证包，不实现每日订单和实际成交适配。

## 21. 外部依赖策略

### 21.1 第三方 Python 包

生产最小依赖建议：

```toml
dependencies = [
  "numpy>=1.24",
  "pandas>=2.0",
  "pyarrow>=14",
  "pyyaml>=6",
  "exchange-calendars>=4.5,<5",
]
```

上述范围只表达可接受的依赖约束，不是可重放环境。每个生产账户必须提交 `uv.lock`（或等价的
逐平台精确锁文件），并把锁文件 hash、Python 版本和解析平台写入运行清单；CI 与生产只能从该
锁文件安装。

均值回归和信息扩散的研究环境可以增加：

```toml
[project.optional-dependencies]
research = ["scipy>=1.10", "statsmodels>=0.14"]
data = ["tushare>=1.4", "akshare>=1.18"]
dev = ["pytest>=8", "ruff>=0.6", "pyright>=1.1"]
```

生产运行时不安装 `scikit-learn`、LightGBM、Qlib、FastAPI、SQLAlchemy、Celery、Plotly 或大模型 SDK。

### 21.2 本地项目依赖

生产运行时不得直接依赖旧的综合研究和准入项目：

- `analysis_v2`；
- `qsearch`；
- `short-alpha-admission`；
- `etf-strategy-admission`；
- `strategy_v9_ensemble`。

只有满足分档准入规则后，才可以选择性依赖 `quant-core` 的纯时间序列、风险、组合、执行或会计
计算：确定型计算需要独立正确性证据，语义型计算需要两个真实消费者。业务标识、金额 schema、
artifact、hash、replay、账本持久化、对账和三模式编排仍由业务项目拥有。使用边界见
[quant-core 使用边界、准入与迁移](quant-core-boundary.md)。

现有代码作为审查和移植来源：

| 能力 | 参考文件 | 处理方式 |
|---|---|---|
| ETF 数据契约 | `etf-strategy-admission/src/etf_strategy_admission/data/contracts.py` | 精简移植 |
| 防未来数据视图 | `etf-strategy-admission/src/etf_strategy_admission/data/views.py` | 精简移植 |
| ETF 目标快照 | `etf-strategy-admission/src/etf_strategy_admission/intent/models.py` | 精简移植 |
| ETF 成交模拟 | `etf-strategy-admission/src/etf_strategy_admission/execution/simulator.py` | 审查后移植 |
| ETF 动量策略 | `etf-strategy-admission/strategies/etf_momentum_return/etf_momentum_return.py` | 冻结公式移植 |
| 股票数据契约 | `short-alpha-admission/src/short_alpha_admission/market_data/contracts.py` | 精简移植 |
| T+1/ADV 执行 | `short-alpha-admission/src/short_alpha_admission/execution/simulator.py` | 审查后移植 |
| 分批持仓账本 | `short-alpha-admission/src/short_alpha_admission/execution/accounting.py` | 重构移植 |
| 成交核对 | `short-alpha-admission/src/short_alpha_admission/paper/reconcile.py` | 扩充后移植 |
| 本地 Tushare 读取 | `short-alpha-admission/extensions/src/short_alpha_admission_extensions/data_sources/local_tushare.py` | 只移植所需数据集 |
| 财务 as-of 思路 | `strategy_v9_ensemble/code/run_daily.py` | 重新实现，不直接复用 |

避免从旧项目复制：

- 插件发现；
- 策略注册中心；
- 通用报告服务；
- 自动治理；
- Web/API；
- 数据库模型；
- 多策略组合；
- 自动因子搜索；
- 兼容历史版本的大量桥接代码。

## 22. 测试与正确性门槛

### 22.1 契约测试

- 主键唯一；
- 必需字段非空；
- 时间顺序正确；
- 单位合理；
- 权重和为 1；
- 内容哈希稳定；
- 禁止未来字段进入信号。

### 22.2 PIT 测试

- 在数据尾部增加未来行，历史信号不得变化；
- 将公告时间推迟一天，信号最早生效日同步推迟；
- 历史股票池变更不能被当前成分替代；
- 同日盘后数据不能参与当日收盘前决策。

### 22.3 执行测试

- 次日停牌不成交；
- 买入涨停锁死不成交；
- 卖出跌停锁死延迟；
- 部分成交正确；
- 参与率上限正确；
- 100 股取整正确；
- 卖出资金可供后续买入；
- 不因拒绝订单静默归一化目标；
- 重复订单 ID 不重复成交。

### 22.4 账本测试

- 现金恒等式每日成立；
- NAV 恒等式每日成立；
- 买卖费用方向正确；
- 部分卖出保留正确 lot；
- 延迟退出不消失；
- 停牌估值不归零；
- 从 genesis 重放全部 Fill 可恢复完全一致状态；
- 实际成交和模拟成交不会混入同一本账。

### 22.5 模式等价测试

对同一段 fixture 数据：

1. 批量历史运行；
2. 逐日 paper 运行；
3. 将模拟成交作为 broker 文件逐日导入；

三者的信号、目标、订单、成交和最终 NAV 必须一致。

### 22.6 回归 fixture

至少冻结以下小型场景：

- 正常完整成交；
- 停牌；
- 涨停无法买入；
- 跌停无法卖出；
- 部分成交；
- 财务公告盘前与盘后；
- 股票池加入和移除；
- ETF 上市不足窗口；
- 数据缺失和重复；
- 前一日成交未核对。

## 23. CLI 设计

每个项目只需要少量命令：

```text
account data-check --as-of YYYY-MM-DD
account backtest --start YYYY-MM-DD --end YYYY-MM-DD
account validate --run-id <id>
account daily plan --as-of YYYY-MM-DD
account daily import-fills <file>
account daily reconcile --trade-date YYYY-MM-DD
account ledger verify --as-of YYYY-MM-DD
account replay --from-genesis
```

CLI 只负责解析参数、调用 runner 和呈现结果，不包含业务计算。

## 24. 可观测性

第一版只使用结构化日志和文件产物，不建设监控平台。

每次运行记录：

```text
run_id
stage
started_at
finished_at
status
input_hash
output_hash
row_count
warning_codes
error_code
```

每日摘要至少包括：

- 数据截止时间和年龄；
- 信号数量；
- 风险资产目标权重；
- 订单数量和金额；
- 成交率；
- 核对差异；
- 现金、持仓市值和 NAV；
- 当日毛收益、成本和净收益。

## 25. 安全与人工控制

第一阶段只输出订单文件，不自动连接券商。

订单文件必须包含：

- 账户；
- 计划交易日；
- `client_order_id`；
- 稳定 `instrument_id`；
- 买卖方向；
- 数量；
- 参考价格；
- 最大允许偏差；
- 策略版本；
- 目标持仓哈希；
- 生成时间。

人工可以拒绝订单，但必须记录拒绝原因。人工修改数量后，实际成交按真实数量进入账本，差异进入归因。

## 26. 开发顺序

### 阶段 1：ETF 账户作为参考实现

1. 冻结数据 schema；
2. 实现快照和 PIT 视图；
3. 移植单一动量策略；
4. 实现目标权重与订单差额；
5. 实现模拟成交；
6. 实现账本重放；
7. 实现每日订单和成交核对；
8. 建立模式等价测试。

ETF 项目通过完整验收后，使用其语义而不是直接依赖其代码来实现股票项目。

### 阶段 2：均值回归账户

1. 移植所需股票数据契约；
2. 实现 PIT 股票池、ST 和涨跌停；
3. 实现冻结的均值回归信号；
4. 实现多批次目标与退出；
5. 复用思想并重构股票执行和账本；
6. 做 15/30/50 bps 成本验证；
7. 通过后进入 paper。

### 阶段 3：信息扩散验证包

1. 审计公告时间和修订数据；
2. 构造事件 PIT fixture；
3. 实现单一盈利变化信号；
4. 验证跨年份和成本后表现；
5. 只有验证通过才补齐每日运行、实际成交和完整账本适配。

## 27. 验收标准

[共同研究框架 §9](../profit_objectives/00_common_framework.md#9-默认准入门槛) 是业务准入的
唯一权威门槛。以下工程验收是附加条件，策略验收是对默认门槛的具体化；只能预先收紧，不能
在看到结果后放宽。若表述冲突，以共同研究框架为准并提交文档修订。

### 27.1 工程验收

- 新环境可从锁定依赖安装；
- 所有产物 schema 有版本；
- 回测可从数据快照完整重放；
- 同输入产生同输出和哈希；
- 每日运行不会联网读取不稳定数据；
- 账本可从全部权威账户事件（Fill、CashMovement、CorporateActionEvent）重建；
- 三种模式等价测试通过；
- 数据或核对失败时不会生成订单。

### 27.2 策略验收

- 独立验证期成本后收益为正；
- 30 bps 成本后仍具有正收益；
- 收益不集中在单一年份；
- 最大回撤符合账户预算；
- 容量压力测试通过；
- 参数邻域不过度敏感；
- 至少 60 个交易日前向模拟；
- 模型与 paper 偏差可解释。

### 27.3 停止条件

出现以下任一情况，不通过增加功能挽救：

- 验证期成本后收益为负；
- 参数轻微变化即失效；
- 收益仅由一个年份或少数交易贡献；
- PIT 数据无法证明；
- 真实容量下收益消失；
- 前向表现显著偏离回测且无法解释。

## 28. 代码规模护栏

以下数字是业务仓库的总规模警戒线，不是采用 `quant-core` 后的节省承诺。共享收益只按迁移后
实际删除的重复权威代码和共同通过的契约测试统计。

| 项目 | 生产代码目标 | 测试目标 | 总量警戒线 |
|---|---:|---:|---:|
| ETF 趋势与防守 | 3,500–4,500 | 2,000–3,000 | 8,000 |
| 低换手均值回归 | 5,500–7,000 | 3,500–4,500 | 13,000 |
| 盈利公告信息扩散 | 6,500–8,500 | 4,000–5,500 | 16,000 |

超过警戒线时必须解释新增代码直接解决了哪一个正确性或赚钱闭环问题。以下理由不能作为扩张依据：

- “以后可能用到”；
- “方便接入更多策略”；
- “统一比较优雅”；
- “形成完整平台”；
- “便于插件化”；
- “为机器学习预留”。

## 29. 最终架构判断

三个项目可以保持小而精，前提是遵守以下边界：

1. 每个项目只服务一种收益方向和一套统一组合/账本身份；同一方向下允许多个受准入约束的候选
   策略共存（见[决定记录 0001](decision-0001-multi-strategy-per-project.md)），不允许把不同
   收益机制或不同账户边界塞进同一个项目；
2. 公共的是事实语义，不是共享运行时；
3. 信号、目标、订单、成交和账本严格分离；
4. 只有可重放的 Fill、CashMovement 和 CorporateActionEvent 能改变账户；
5. PIT、T+1、容量、成本和核对属于最小实现，不属于高级功能；
6. ETF 先形成参考闭环，股票项目复制语义但独立实现；
7. 信息扩散先验证数据和收益，未通过前不生产化；
8. 策略失败时停止，不通过增加框架和因子掩盖失败。

在这一架构下，“小”来自目标收敛和功能克制，“完整”来自数据、执行、账本和审计闭环。两者不冲突。
