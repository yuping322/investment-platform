# `investment-platform` 与 `quant-core` 联合设计复核

> 日期：2026-09-04
>
> 范围：`investment-platform`（3,366 行文档）与 `quant-core`（2,856 行文档）当前全部设计文档。
>
> 结论：方向判断（mechanism/policy 分离、一目标一账户、成交是账本唯一写入源）是对的，问题不在方向，在于**两个仓库各自成立、合起来不成立**。两边宣称"事实语义兼容"，但同一批事实用了三套字段名、两套类型系统和四套生命周期词汇；两边的建设顺序互相排斥且互不引用。

## 1. 问题总览

| # | 问题 | 严重度 | 主要位置 |
|---|---|---|---|
| 1 | 时间语义三套词汇，互不映射 | 阻断 | 双方 |
| 2 | 标识与金额类型系统冲突（`security_code:str`/`float` vs `InstrumentId`/`Money`） | 阻断 | 双方 |
| 3 | 建设顺序互相矛盾，且无任何一方记录接受对方决策 | 阻断 | 双方 |
| 4 | 职责重叠但无迁移协议 | 高 | 双方 |
| 5 | `quant-core` 两大支柱之一（双路径）对唯一消费者零需求；平台真正需要的三模式等价核心没有 | 高 | quant-core |
| 6 | 核对（reconciliation）——最高风险日常操作——在核心中仅 1 行 | 高 | quant-core |
| 7 | 12 类目标中 5 类需要保证金/做空/换月/多腿/FX，两侧均无账户模型 | 高 | 双方 |
| 8 | 平台自称职责"协调目标和资本"，零设计 | 高 | investment-platform |
| 9 | 账户框架契约内部自相矛盾（`side:short` vs `weight>=0`） | 中 | investment-platform |
| 10 | 依赖图不可机检且与领域文档声明不符 | 中 | quant-core |
| 11 | `quant-evaluation` 接缝未定义，必然重复实现 | 中 | quant-core |
| 12 | 生命周期/状态词汇四套；准入门槛两张权威表 | 中 | 双方 |
| 13 | 11 包独立 semver 无兼容矩阵政策 | 中 | quant-core |
| 14 | 代码规模估算不自洽 | 低 | investment-platform |
| 15 | 工程骨架缺失、外部引用不可解析 | 低 | 双方 |

---

## 2. 阻断级问题

### 2.1 时间语义存在三套词汇

三份文档为同一批事实定义了三套字段名，没有任何一处给出映射表：

| 概念 | `quant-core` contracts.md / ADR-0003 | `trading-account-framework-design.md` §3.4 | `00_common_framework.md` §5.1 |
|---|---|---|---|
| 事件发生 | `event_time` | `event_at` | `event_time` |
| 最早可知 | `known_at` | `known_at` | `publish_time` |
| 本系统可用 | `received_at` | `ingested_at` | `available_time` / `ingested_at` |
| 决策 | `decision_at` | `decision_at` | `decision_time` |
| 生效 | `effective_at` | `effective_from` | — |
| 提交 | `submitted_at` | — | — |
| 决策截止 | — | `known_cutoff` | — |

实测用词频次（`grep` 全库）：`event_at` core=0/platform=2；`received_at` core=3/platform=0；`ingested_at` core=0/platform=2；`effective_at` core=2/platform=0；`effective_from` core=0/platform=5；`submitted_at` core=4/platform=0；`known_cutoff` core=0/platform=3。

更严重的是**硬不变量本身不同**：

```text
quant-core：    known_at <= decision_at <= submitted_at
账户框架：      known_cutoff <= decision_at < effective_from
共同框架：      available_time <= decision_time
```

三条约束跨越三组不相交的字段。`known_at` 与 `known_cutoff` 的关系（前者是记录属性、后者是运行参数）从未写明，而这正是 PIT 正确性的核心。时间语义是双方都列为"最危险错误"的领域，却是分歧最大的地方。

**建议**：以 `quant-core/docs/contracts.md` §3 的七字段为唯一权威，其余两份文档改为引用而非重新定义；`known_cutoff` 明确定义为 `RunContext` 参数并写出与 `known_at` 的判定关系。这件事必须在任一行代码之前完成。

### 2.2 标识与金额的类型系统互斥

`quant-core` 的立场（`01-foundation-types.md` §2.1、§2.2，`02-temporal-data.md` §6、§7）：

- `InstrumentId` 结构化（`instrument_type + venue + local_symbol`），且"展示代码、数据商代码和券商代码由 adapter 映射，**不能替代核心标识**"；
- "字符串股票代码**必须**在边界处解析为 `InstrumentId`"；
- `Money = amount + currency`；"现金与费用使用 Decimal/定点语义"；"值对象必须拒绝 NaN"；"进入订单、成交和账本边界前必须转换为受约束类型"。

账户框架的全部契约（§7.3–§7.7）：

```python
security_code: str          # 9 处，无 venue、无 instrument_type
cash_cny: float             # 币种编进字段名
fill_price_cny: float
commission_cny: float
nav_cny: float              # 且要求账本误差 <= 0.01 元
```

这不是风格差异：用 `float` 累加成交额、佣金、税费再要求勾稽到 0.01 元，正是 `quant-core` 明确禁止的做法；把币种编进字段名则使多币种账户（目标 11 A/H 需要 HKD 与换汇）无法在不改 schema 的情况下存在。

**后果**：账户框架的"先本地实现、稳定后抽入 `quant-core`"路径（`quant-core-boundary.md` §7）在字段名、类型和不变量三层全不同的前提下，等价于承诺一次完整重写，而不是抽取。

**建议**：现在就把 `security_code` 改为 `instrument_id`（即使第一版内部仍是字符串，也用 `XSHE:000001:EQUITY` 形式），把 `*_cny: float` 改为 `Money`/`Decimal` 语义。这是当前成本最低、后期收益最大的两处改动。

### 2.3 两个仓库的建设顺序互相排斥，且互不引用

- `quant-core-boundary.md` §4 判定：11 个包同时实现会"重新形成一个横向大平台"，第一阶段应缩减为 5 个包，并把 `quant-data` 改名 `quant-temporal`；§7 规定"进入 `quant-core` 必须已有**两个真实业务消费者**"。
- `quant-core/docs/roadmap.md` Phase 1–5 在任何消费者出现之前，自底向上建设 types/data/artifacts/testkit/features/evaluation/portfolio/execution/accounting/runtime/simulation，Phase 6 才谈迁移；"明确延期"清单第一条就是"`investment-platform` 领域设计"。

两份路线图不可同时成立。检索结果：`quant-core` 全库只有 1 处提到 `investment-platform`（就是那条"延期"），从未提到 `quant-temporal`，也从未回应"两个消费者"准入规则或 5 包缩减建议。反向也一样——平台没有记录 `quant-core` 是否接受了它的建议。

同时，`quant-core` 全部文档状态为 `Draft`、三份 ADR 状态为 `Proposed`，而 roadmap Phase 0 的退出条件恰恰是"接受 ADR"。谁有权接受、以什么形式接受、接受后 `Draft → Accepted` 由谁改，两个仓库都没有写。

**建议**：在 `quant-core` 增加 ADR-0004，明确记录（a）第一阶段包范围，（b）是否采纳"两个真实消费者"准入规则，（c）与 `investment-platform` 的关系；由平台侧文档反向引用该 ADR。在此之前不应开始任何包的实现。

---

## 3. 高严重度问题

### 3.1 职责重叠但无迁移协议

账户框架 §5.2/§6 要求**每个业务项目**本地实现 `contracts/`、`data/`、`execution/`、`ledger/`、`artifacts/`——与 `quant-core` 声称拥有的能力集完全重合。`quant-core-boundary.md` §2.2 给出"未实现的契约由业务项目本地实现，稳定后抽入"的路径，但缺少全部关键细节：

- 本地契约被 `quant-core` 替换时，`schema_version` 如何演进？已发布产物如何继续可读？
- 是否允许适配层？允许多久？（§7 第 8 条说"不为兼容所有历史版本引入大型适配层"，但没说允许什么）
- 抽取后业务项目的重复实现如何删除、由谁验证已删除？（§7 第 7 条要求删除，无验证机制）
- 三个项目对同一能力有分歧时，谁裁决？

`quant-core/docs/contracts.md` §8 只规定了核心内部的版本兼容规则，未覆盖"业务本地契约 → 核心契约"这一实际迁移方向。

### 3.2 `quant-core` 的能力重心与真实需求错位

**双路径（向量化 vs 事件驱动）是 `quant-core` 架构的两大支柱之一**（`architecture.md` §2.2，`09-simulation.md` §3、§7 定义了完整的差异归类码，Phase 5 整期投入）。检索结果：`investment-platform` 全库**从未出现"向量化"或 "vectorized"**。平台真正要求的等价性是另一条轴：

```text
quant-core 的等价轴：  向量化路径  ⟷  事件驱动路径
平台的等价轴：        backtest ⟷ paper ⟷ daily（账户框架 §22.5，三者信号/目标/订单/成交/NAV 必须一致）
```

`quant-core` 没有任何文档定义 backtest/paper/daily 三模式等价的契约或测试套件；`quant-runtime` §5 的环境表只有 Backtest/Sandbox-Paper/Live 三行，**没有"每日批处理 + 人工执行"这一行**——而这恰恰是平台第一阶段唯一会真正投产的模式（账户框架 §25："第一阶段只输出订单文件，不自动连接券商"）。

相关缺口：

- `quant-execution` 只有 `ExecutionClient.submit()` 这一 port，没有"订单文件导出 → 人工执行 → 成交文件导入"的 port；
- `quant-runtime` 的确定性模型说"live 非确定性通过 event journal 重放"，但没有覆盖账户框架 §25 明确允许的"人工修改数量后按真实数量入账"；
- `quant-simulation` §7 的差异归类码（`EXPECTED_ROUNDING` 等）是为双路径设计的，无法直接用于三模式差异。

**建议**：`quant-core` 应把双路径一致性（Phase 5）降级，优先补齐 backtest/paper/daily 等价契约与人工执行 port；或者明确承认双路径服务于未来其他消费者，并从第一阶段范围中移出。

### 3.3 核对（reconciliation）在核心中几乎未设计

账户框架把核对当作一等公民：§16.1 定义 9 种核对状态（`MATCHED`/`PARTIAL_FILL`/`MISSING_FILL`/`UNEXPECTED_FILL`/`PRICE_DEVIATION`/`QUANTITY_DEVIATION`/`DUPLICATE_FILL`/`BROKER_POSITION_MISMATCH`/`CASH_MISMATCH`），§16.2 定义 7 条匹配规则与三方对平，§3.5 把"前一日实际成交尚未核对"列为 fail-closed 条件。

`quant-core/docs/domains/07-accounting.md` 对此的全部内容是：对象清单里一个 `ReconciliationReport`、API 草案里一行 `reconcile(snapshot, external_statement)`、测试策略里一句"与券商对账单 fixture 的 reconciliation 测试"。没有状态分类、没有匹配规则、没有幂等语义、没有"未解决差异阻断下一批订单"的机制表达。

这是每天都要跑、错了直接导致真实资金账实不符的环节，也是三个账户完全相同的机制——按 `quant-core` 自己的准入标准，它比 `quant-features`、`quant-evaluation` 更有资格进入第一阶段。

### 3.4 资产覆盖断层：保证金、做空、换月、多腿、FX

12 类目标中有 5 类（02 股指期货、05 CTA、08 基金折溢价、11 A/H、12 期权）需要保证金、杠杆、做空、合约换月、多腿或跨币种。检索结果：

- `quant-core` 全部 2,856 行文档中，"保证金/margin/杠杆/换月/期货/期权/乘数"出现 **0 次**（唯一命中是 `marginal contribution` 和 `optional import`）；`quant-accounting` 的 MVP 是"单币种现金股票账户"；
- `trading-account-framework-design.md` 全部 1,500 行中相关词命中 **1 行**；其契约层是 `shares: int` + 长仓 + `sum(weight)+cash==1` + `*_cny`，无 `multiplier`、无保证金、无维持担保比例、无强平。

`quant-core` ADR-0001 说"资产差异通过 instrument types、market rules 和外部业务插件表达"——这对 tick size、涨跌停成立，但**保证金会计不是 policy，是 ledger 机制**：初始/维持保证金、每日无负债结算、盯市盈亏、强平触发都是确定性计算，正属于 `quant-accounting` 的职责。把它推给业务项目，意味着期货/期权账户必须自建账本，而账本恰恰是 `quant-core-boundary.md` §5 列为共享收益最高的一项（"账本、时间和重放只需要做对一次"）。

**建议**：要么在 `quant-accounting` 的领域文档中显式增加保证金/衍生品账户模型（即使 MVP 不实现，也要留出对象位置），要么在两个仓库中明确写下"第一阶段账户模型仅支持现金股票账户，目标 02/05/11/12 在该模型扩展前不得启动"，并把这条写进 `profit-objectives-review.md` 的启动前提。目前是既没设计、也没写限制。

### 3.5 平台的核心职责"协调目标和资本"零设计

`investment-platform/README.md` 说它"只协调目标和资本"，`AGENTS.md` 说它拥有 "portfolio-level coordination documents"，`quant-core-boundary.md` §6 把"需要跨账户资本分配和统一对账"列为采用核心的最强理由。

但全库检索"资本分配/资金分配/跨账户"只有 4 处零散提及，**没有任何设计**：

- 没有资本分配对象或算法（各账户按什么分配资金？依据证据等级？风险预算？容量？）
- 没有跨账户风险汇总模型（三个账户同时持有同一只股票怎么办？账户框架 §10.1 只做单账户内的跨批次合并）
- 没有账户 → 平台的上报契约（平台需要哪些字段才能协调？NAV？暴露？证据等级？谁定义 schema？）
- `quant-core` 术语表里的 `PortfolioRelease`（"经业务审批的权威账户/策略组合发布"）被标记为"外部业务平台"职责，而平台侧从未定义这个对象。

结果是：平台唯一不与账户项目重叠的职责，恰恰是唯一没有设计的部分。账户框架 §2.2 说"跨项目只交换带版本号的 Parquet/JSON 产物"，但那个产物的 schema 不存在。

---

## 4. 中等严重度问题

### 4.1 账户框架契约内部自相矛盾

`SignalRecord.side: Literal["long", "short"]`（§7.3，L338）与 `TargetSnapshot` 不变量"所有 `target_weight >= 0`"、"`sum(target_weight) + cash_target_weight == 1`"（§7.4，L395-396）不能同时成立。要么删掉 `short`，要么把目标快照改成支持净暴露/毛暴露的形式。当前写法会让实现者在第一次做空需求出现时被迫破坏不变量。

### 4.2 `quant-core` 依赖图不可机检且与领域文档不符

`architecture.md` §3 的 ASCII 依赖图与 `09-simulation.md` 声明的依赖（types/data/portfolio/execution/accounting/runtime/artifacts）不一致；图中 `quant-artifacts` 没有任何下游边，`quant-evaluation` 与 artifacts 的关系未画。而 ADR-0002 要求"通过静态 dependency test 强制执行"——不存在可被测试读取的机器可读依赖清单。

**建议**：把依赖关系写成 `docs/dependencies.toml`（或 pyproject 中的显式声明），ASCII 图从它生成，静态测试读它。

### 4.3 `quant-evaluation` 的接缝未定义

`04-evaluation.md` §5.2 要求 evaluation 计算组合与交易结果指标：收益、波动、Sharpe、回撤、超额、换手、暴露、因子/行业归因、按标的贡献、尾部风险。但依赖方向规定 evaluation 只依赖 types/data/features，**不依赖 accounting、execution、simulation**。

那么 `SimulationResult` 或 `AccountSnapshot` 序列如何进入 evaluation？两种可能都有问题：

- 走 types 层的中立结构 → `quant-types` 需要承载净值/持仓时间序列对象，与"不断堆入有行为的高级服务"的禁令边界模糊；
- 各自实现 → `quant-simulation` 会重复实现一套 PnL 分析，正是双方都想避免的"多个版本的同一能力"。

这个接缝必须在 Phase 2 之前定义清楚。

### 4.4 生命周期与准入门槛存在四套词汇、两张权威表

| 词汇表 | 位置 | 取值 |
|---|---|---|
| 研究阶段 | `00_common_framework.md` §3 | G0–G7 |
| 证据等级 | `00_common_framework.md` §4 | E0–E6 |
| 项目生命周期 | 账户框架 §17.2 | RESEARCH→VALIDATED→PAPER→ACTIVE→PAUSED→RETIRED |
| 能力发布等级 | `quant-core/docs/quality.md` §1 | Experimental/Candidate/Stable/Deprecated/Removed |

前三套描述同一条推进路径却没有映射（`VALIDATED` 等于 G3 还是 G4？`ACTIVE` 等于 G6 还是 G7？），第四套与前三套的独立性也没写明（`quality.md` 说"核心不使用 Production 描述算法能力"，但没说核心能力等级与账户 G 阶段是否有依赖关系——例如账户进入 G6 是否要求所依赖的核心包达到 Stable）。

同时存在两张准入门槛表：`00_common_framework.md` §9（G4/G5/G6 三列）与账户框架 §27（工程验收/策略验收/停止条件）。两者部分重复、部分只在一处出现（如"至少 60 个交易日前向模拟"两处都有，"30 bps 成本后正收益"只在 §27），没有声明哪一张是权威。

### 4.5 11 包独立 semver 无兼容矩阵政策

`architecture.md` §7 规定每包独立 semver、"workspace 版本不等于所有包必须同步升级"。但没有任何文档回答：`quant-accounting 2.0` 能否配 `quant-types 1.x`？跨包版本约束如何声明与测试？弃用窗口多长？11 个包两两兼容是组合爆炸问题，`contracts.md` §8 的 reader/writer 规则只覆盖数据契约，不覆盖 API 契约。

**建议**：补 ADR"跨包版本与弃用政策"，并在 CI 中建立版本兼容矩阵测试。

---

## 5. 低严重度但应修正

### 5.1 代码规模估算不自洽

`quant-core-boundary.md` §5 的"相对原生产代码"列无法从 `trading-account-framework-design.md` §20 的自有估算复现：

| 项目 | boundary §5 声称减少 | boundary §5 声称占比 | framework §20 生产代码 | 按生产代码实算 | 按生产+测试实算 |
|---|---:|---:|---:|---:|---:|
| ETF | 1,200–1,800 | 25%–40% | 3,800 | 32%–47% | 18%–27% |
| 均值回归 | 1,500–2,300 | 20%–30% | 5,700 | 26%–40% | 15%–23% |
| 信息扩散 | 1,500–2,500 | 15%–30% | 6,600 | 23%–38% | 13%–21% |

三行在两种分母下都对不上。另外，账户框架 §28 的代码护栏只有一套数字，没有区分"使用 `quant-core`"与"不使用"两种情形——因此这条护栏无法用于验收"该项目是否正确复用了核心"。

### 5.2 工程骨架与外部引用

- 两个仓库均**无 CI 配置**（无 `.github/`）；`quant-core` 有 `pyproject.toml` 但 `packages/` 为空；`investment-platform` 连 `pyproject.toml` 都没有。而 roadmap Phase 0 的交付物包含"建立 workspace、CI、文档和包发布骨架"。文档中大量"必须通过 XX 测试"的约束目前没有任何执行载体。
- `quant-core-boundary.md` §1 写入了本地绝对路径 `/Users/yuping/Downloads/git/quant-core`。
- `profit_objectives/README.md` §6 的三条链接指向 `../../../jk2bt-main/...`，在本仓库中不可解析。
- 账户框架 §21.2 的"移植来源"表（10 行）全部指向 `etf-strategy-admission`、`short-alpha-admission`、`strategy_v9_ensemble` 等不在本仓库、当前会话也无法访问的项目。这张表是阶段 1/2 的主要工作依据，但对任何新加入者不可验证。
- "FPE" 在 `quant-core` 出现 3 次（`05-portfolio-risk.md` §13、`10-artifacts.md` §11、`roadmap.md` Phase 6），从未展开定义，`glossary.md` 中也没有。
- `quant-core-boundary.md` §3 的 mermaid 图中 `Core -.禁止反向依赖.-> Platform` 实际会渲染出一条从 Core 指向 Platform 的箭头——图上画的正是被禁止的那条边。建议改用 note 或反向标注。

---

## 6. 建议的处置顺序

在写任何实现代码之前完成 1–3：

1. **统一事实词汇表**（对应 §2.1、§2.2、§4.4）
   建立一份跨仓库共享的 `contracts/` 权威定义：七个时间字段、`InstrumentId`、`Money`/`Decimal`、数据状态 `PASS/WARN/BLOCKED`、reason_code 命名空间、生命周期映射表（G 阶段 ⟷ 项目状态 ⟷ 核心能力等级）。放在 `quant-core` 并由平台引用，或放在平台并由核心引用——但只能有一处。同时把账户框架的 `security_code`/`*_cny: float` 就地改掉。

2. **写一份联合 ADR 冻结建设顺序**（对应 §2.3）
   明确第一阶段包范围、是否采纳"两个真实消费者"规则、`quant-data` 是否改名、双路径是否延期。双方文档互相引用该 ADR，并把相关文档从 `Draft`/`Proposed` 推进到 `Accepted`。

3. **补齐第一阶段真正需要的核心能力**（对应 §3.2、§3.3）
   把 backtest/paper/daily 三模式等价契约、人工执行（订单文件导出/成交文件导入）port、reconciliation 状态机与匹配规则补进 `quant-core` 的领域设计；相应地把双路径一致性移出第一阶段。

4. **就资产覆盖做出明确取舍**（对应 §3.4）
   要么给 `quant-accounting` 增加保证金/衍生品账户模型的对象位置，要么在两侧写明"第一阶段仅支持现金股票账户"，并把目标 02/05/11/12 的启动前提更新到 `profit-objectives-review.md`。

5. **设计平台自己的那一层**（对应 §3.5）
   资本分配对象、跨账户暴露汇总、账户→平台上报 schema、`PortfolioRelease` 定义。这是平台唯一不可被账户项目替代的职责。

6. **建立执行载体**（对应 §4.2、§4.5、§5.2）
   机器可读依赖清单 + 静态依赖测试、跨包版本兼容矩阵、两个仓库的最小 CI（至少 lint + 文档链接检查）。修掉绝对路径、跨仓库链接和未定义术语。

## 7. 最后一句

两份设计单独看都相当克制、相当有纪律——`quant-core` 对 mechanism/policy 的切分和 `investment-platform` 对"目标而非功能"的组织方式都是对的。风险不在任何一份文档内部，而在两份之间那条从未被写下来的接缝：**双方都把"事实语义兼容"当作已经达成的前提，但没有任何一处定义过那批事实**。在补上这条接缝之前，先建哪个包、写多少行代码都是次要问题。
