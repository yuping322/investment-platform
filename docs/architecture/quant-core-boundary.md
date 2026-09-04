# quant-core 使用边界、准入与迁移

> 日期：2026-09-04
>
> 状态：Accepted
>
> 状态更新（2026-09-04）：**quant-core 暂缓建设。** 策略实现改为集中在
> `investment-platform/strategies/` 下的独立小项目，允许复制粘贴，不预先抽取共享层，
> 见[仓库约定](repo-conventions.md)。本文件描述的准入规则、所有权矩阵和迁移协议在
> quant-core 重启时仍然适用，因此保留。
>
> 重启条件：有两个真实在跑的策略各自独立实现了同一段计算，且两边对输入、输出、时间、
> 单位、缺失值和精度的要求确实一致。第 4.1 节的"回溯路径"随之作废——`analysis_v2` 与
> `short-alpha-admission` 是历史实现，不是在跑的策略。
>
> 原结论：业务账户先形成真实闭环；只有两个真实消费者证明语义一致的无状态计算，才下沉到单一 `quant-core` wheel。

## 1. 当前事实

`quant-core` 当前是单一 Python 包中的无状态量化计算组件库，不是旧设计中的十一包 workspace。
其已接受的决策为：

- ADR-0001：采用无状态函数核心；
- ADR-0002：采用单一 Python 包；
- ADR-0003：I/O、运行时和业务逻辑外置；
- ADR-0004：消费者驱动的能力准入。

当前仅有包骨架和设计文档，尚没有可供业务账户依赖的稳定实现。平台不得把候选 API 当成
已经交付的能力。

## 2. 唯一允许的依赖方向

```mermaid
flowchart TD
    Platform[investment-platform<br/>目标、证据、生命周期、资本协调]
    ETF[ETF 独立业务项目]
    MR[均值回归独立业务项目]
    Event[公开信息扩散独立业务项目]
    Core[quant-core<br/>单 wheel、无 I/O、无业务状态]
    Vendor[数据与券商适配器]

    Platform -.业务政策.-> ETF
    Platform -.业务政策.-> MR
    Platform -.业务政策.-> Event
    ETF --> Core
    MR --> Core
    Event --> Core
    ETF --> Vendor
    MR --> Vendor
    Event --> Vendor
```

不存在 `quant-core → investment-platform` 的代码依赖。平台不可用时，每个业务账户仍必须能
独立产生目标和订单、导入成交并维护自己的权威账本。

## 3. 所有权矩阵

| 能力 | 权威所有者 | quant-core 可以提供什么 |
|---|---|---|
| 数据下载、快照、schema 和供应商映射 | 业务账户/adapter | 已加载数据上的时间序列变换 |
| PIT 选择 | 业务账户定义字段语义 | `asof_join`、`pit_select` 等纯函数 |
| Signal/Target/Order/Fill 业务契约 | 业务账户 | 普通数组、映射或轻量结果上的计算 |
| 策略信号与目标构建政策 | 业务账户 | 经两个消费者验证的无业务计算原语 |
| 涨跌停/停牌/T+N 的规则取值与历史版本表 | 业务账户 | 不提供 |
| 可成交性判定算法 | quant-core（ADR-0005） | `market_rules` 纯判定函数 |
| 订单文件、券商连接和人工操作 | 业务账户/runtime | 成本、滑点和参考成交纯函数 |
| 账本 journal、持久化和对账 | 业务账户 | 显式旧状态到新状态的会计公式 |
| Artifact、manifest、hash 和 replay receipt | 业务账户/外部工具 | 不提供文件或 artifact 管理 |
| backtest/paper/daily 编排与等价测试 | 业务账户 | 参考回测和事件 fold 纯函数 |
| 生命周期、准入、资金分配与组合发布 | investment-platform | 不提供 |

`quant-core` 不拥有平台的 `InstrumentId`、`Money`、运行状态或 artifact schema。业务契约可以
使用 core 的纯计算，但不能把 core 的内部 dataclass 当成跨仓库持久化格式。

## 4. 当前模块与采用顺序

当前候选模块是：

```text
timeseries
indicators
factors
signals
evaluation
risk
portfolio
execution
accounting
backtest
market_rules
```

模块清单只是分类，不是一次性实施承诺。`market_rules` 依据 quant-core ADR-0005 承接涨跌停、
停牌、T+N 与手数的**判定算法**；规则**取值**（涨跌幅比例、结算周期、手数、交易时段）及其
历史版本表仍属业务账户，见第 3 节所有权矩阵。

### 4.1 两条采用路径

ADR-0004 把"真实消费者"定义为**已经存在的业务代码、测试样例或可运行的等价实现**。据此，
下沉不必一律等待新账户建成，存在两条并行路径：

**回溯路径**——消费者已经存在，现在即可评估：

| 候选能力 | 已有的独立实现 |
|---|---|
| 交易成本与滑点 | `analysis_v2/backtesting/cost_model.py`（其注释记录了移植来源）、`short-alpha-admission/execution/simulator.py` |
| 可成交性判定 | `analysis_v2/indicators/price_limit.py`、`short-alpha-admission/execution/accounting.py`、`jk2bt/api/limit_api.py` |
| 交易日历与 session 位移 | 上述三个仓库各有实现 |
| IC 与绩效指标 | `analysis_v2` 内部多处近似实现 |

回溯路径的消费者是研究平台和 paper 账户，它们证明的是**算法可复用**，不证明业务闭环成立。
因此下沉产物只允许是纯计算函数，其调用方式仍须经前瞻路径的账户验证。

**前瞻路径**——消费者尚未建成，须按顺序等待：

1. ETF 账户先在业务仓库实现完整闭环；
2. 均值回归账户成为第二个消费者；
3. 比较两个账户的真实实现和契约测试；
4. 只把确实相同的 PIT、目标构建、账本或对账计算下沉；
5. `backtest` 双路径工具只有在两个调用方都需要时才建设。

两条路径的准入规则（第 5 节）和迁移协议（第 6 节）完全相同，区别只在消费者证据的来源。
任一路径都不得因为某模块排在 quant-core 路线图 Phase 1 就提前预建公共 API。

### 4.2 版本约束

账户依赖 core 时锁定主版本上界。core 的数值语义变更一律升主版本并声明受影响的历史结论，
规则见 quant-core 的《版本与数值语义》。账户的证据包必须记录当时使用的 core 版本；跨账户
比较不同 core 主版本产生的绩效数字，须显式标注。

## 5. 能力准入规则

一段代码进入 `quant-core` 必须同时满足：

1. 已有两个独立真实业务消费者；
2. 两个消费者的输入、输出、时间、单位、缺失值和精度要求一致；
3. 不包含策略名、账户名、数据商、路径、I/O 或 production 配置；
4. 相同输入得到相同输出，无隐藏时钟、缓存或可变全局状态；
5. 有小型手算、性质或差分测试；
6. 迁入后删除业务项目里的重复权威算法；
7. 不为了历史兼容把业务 schema、reader 或大型适配层放入 core。

示例 notebook、路线图条目和尚未建立的未来账户不算真实消费者。

## 6. 本地契约到核心函数的迁移协议

1. 业务仓库先冻结本地 `schema_version` 和行为测试；
2. 第二个消费者出现后，逐字段比较语义，只选最小公共计算；
3. core 发布候选函数，两个业务仓库各自用窄适配层调用；
4. 适配层同时运行原实现与 core 实现的差分测试；
5. 两边通过后删除重复算法，但保留各自 schema 的 reader/writer；
6. 旧 artifact 继续由原业务仓库读取，不要求 core 理解；
7. 若语义分歧，能力留在业务仓库，由平台记录分歧，不强行统一。

兼容期最多跨一个业务 schema 主版本。延长期必须有明确所有者、删除日期和仍在读取的 artifact
清单。

## 7. 三模式、人工执行与对账边界

backtest、paper、daily 的业务等价性由账户仓库负责。`quant-core` 不提供 Runtime、Clock、
订单文件或 Broker port，也不执行券商对账。

账户项目可以复用 core 的事件 fold、费用和会计公式，但以下内容必须保留在业务层：

- 订单文件导出、人工拒绝和数量修改；
- 成交文件导入和原始回报留存；
- reconciliation 状态、匹配规则和下一批订单的 fail-closed；
- 三种模式的端到端契约测试。

## 8. 金额和标识边界

平台业务契约使用带市场的稳定 `instrument_id`，并在 normalized 层从供应商代码映射。core 把
标识视为不透明 label，不负责映射。

研究向量可以使用浮点数；进入订单、成交和权威账本的现金、费用、成交额及已实现损益使用
`Decimal`，并按显式币种精度量化。core 的会计函数只有满足这一边界才能被账户采用。

## 9. 范围与投入判断

当前只建设 ETF 与股票现金账户。期货、期权、跨币种、保证金和多腿账户在独立账户模型、数据、
权限与对账设计完成前不得启动。

不再用尚未实现的 core 估算生产代码节省比例。第二个消费者完成后，使用实际删除的重复代码、
共享缺陷修复数和差分测试覆盖率评估收益。

## 10. 最终判断

`quant-core` 的价值是让已经被不同业务做对的纯计算只维护一次，而不是预先统一全部事实对象或
运行流程。平台负责记录准入证据和跨账户政策；账户负责业务契约、I/O、账本与日常运营；core
只负责经消费者证明可复用的确定性计算。
