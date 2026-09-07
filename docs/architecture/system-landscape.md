# 系统全景：层次、所有权与资产处置

> 状态：Accepted v1.0
>
> 生效日期：2026-09-05
>
> 所有者：`investment-platform` 架构维护者
>
> 取代：Draft v1.1（2026-09-05）
>
> 目的：回答"除了 core、规范和业务，还有哪些"。本文只描述职责归属与现有资产的处置方向，
> 不描述单个研究项目应照搬的代码分层。`research/<objective>/` 的代码边界只看
> [小型策略研究项目规范](strategy-project-conventions.md)。

## 1. 结论

整体职责可以用 **六层 + 三条横切** 描述，但这些层是所有权地图，不是要求每个小策略创建六层
代码。`investment-platform` 同时承载轻量研究（L2）与治理/方法文档（L4/L5）；只有通过 G4、
获平台批准进入 G5 的研究才升级为独立业务账户（L3）。

| 需要持续明确的职责 | 现状 | 后果 |
|---|---|---|
| **研究与证伪层** | 新研究归入 `investment-platform/research/<objective>/`；`analysis_v2` 是历史研究资产 | 新项目有统一入口；历史资产仍需逐步收口 |
| **外部接入层** | 已决：研究项目/生产账户各自拥有接入；历史实现仍散落四处 | 需要用共同字段语义和快照 manifest 防止 PIT 分叉 |
| **运行时与调度** | 已决：各生产账户自带；目前只有 `short-alpha-admission/ops` 有实现 | 新账户需要在进入 G5 时补齐，而不是建设共享调度器 |

六层与三条横切的设计所有权已确定；尚未完成的仓库冻结、目录迁移和清理属于实施队列，不再
改变职责边界。

## 2. 全景

```mermaid
flowchart TB
    K[L5 知识与方法论<br/>收益机制目录 · 证据等级 · 研究纪律 · 分析技能]
    G[L4 平台治理<br/>investment-platform/docs<br/>目标漏斗 · 准入 · 生命周期 · 资本分配]
    A[L3 业务账户<br/>一目标一闭环<br/>资格→信号→目标→订单→成交→账本→归因]
    R[L2 研究与证伪<br/>investment-platform/research<br/>小型研究代码 · 评价 · 闸门 · 锁箱]
    C[L1 计算机制<br/>quant-core<br/>无 I/O 无业务的确定性计算]
    D[L0 外部接入<br/>数据源适配 · PIT 快照 · 券商通道]

    K -.方法与判据.-> G
    K -.方法与判据.-> R
    G -- 资本额度/准入决定 --> A
    A -- AccountReport --> G
    R -- 证据包 --> G
    R -. 冻结后成为新账户 .-> A
    A --> C
    R --> C
    A --> D
    R --> D

    X1[X1 契约与术语]
    X2[X2 证据与制品]
    X3[X3 运行时与调度]
```

依赖方向仍然唯一：上层依赖下层，`quant-core` 不依赖任何其它层。研究项目可以运行回测，
但不进入生产账户的日常运行路径，也不因此拥有订单、账本或调度。

## 3. 逐层职责

### L0 外部接入 — 各研究项目/生产账户

取数、字段映射、PIT 快照落盘、数据质量检查、券商通道。

现有实现散落在四处：`analysis_v2/data_download`、`short-alpha-admission/{data,refresh}`、
`lixinger-openapi`、`stock-website-crawler`。券商通道尚不存在，全部成交为模拟。

生产账户拥有自己的数据与券商 adapter；平台只定义交换语义，不提供共享运行时。见已决 D3、
D4；券商接入时点见 D10。

### L1 计算机制 — `quant-core`

无 I/O、无业务、确定性计算，形态是算法零件箱而非框架。边界与分档见
[quant-core 使用边界、准入与迁移](quant-core-boundary.md)。

确定型计算可立即建设，语义型计算等第二个业务仓库。

### L2 研究与证伪 — `investment-platform/research`

回答"这个机制是否存在、成本后是否还在"。每个目标是一段可独立运行、可理解的小型研究代码，
并产出数据版本、参数空间、实验次数、样本外与锁箱结果、结论与停止判据。它不是生产账户代码。

这一层与账户层的区别是：**它不持仓、不下单、不记账，也不需要每日按时产出**。它可以失败、
可以推翻自己、可以留下死胡同。账户层不行。

研究代码遵守一条线性主路径和少量数据协议，不为未来生产需求预建框架；具体规则见
[小型策略研究项目规范](strategy-project-conventions.md)。证据纪律由 G0–G7 与 E0–E6 约束，
见[共同研究、准入与生产框架](../profit_objectives/00_common_framework.md)。历史资产处置见 D1、D5。

### L3 业务账户

研究达到 G4 且获平台决定进入 G5 时，才建立一个收益目标一个账户仓库。账户**端到端**：取数与 PIT 存储 → 数据资格 → 信号 → 目标仓位 → 订单 →
成交 → 账本 → 归因 → `AccountReport` → 每日调度。账户之间零依赖、不共享运行时，平台不可用
时仍能在既有额度内运行。

因此 L0 取数与 X3 调度落在每个业务仓库内部，会重复实现——这是端到端独立的代价（见决策
D3、D6）。

当前唯一真实存在的是 `short-alpha-admission`。它按 L3 账户处理；仓库内已有的准入判断只作为
迁移输入，最终权威决定由平台签发。ETF 账户与均值回归账户尚未建立。

### L4 平台治理 — `investment-platform/docs`

目标漏斗、证据等级、账户生命周期、资本分配与组合发布。见
[跨账户资本协调与组合发布](portfolio-coordination.md)与
[CNY 现金股票与 ETF 生产账户参考设计](trading-account-framework-design.md)。职责已明确。

### L5 知识与方法论

收益机制目录（十二类）、研究纪律、准入判据、分析方法论、agent 工作手册。

部分已在本仓库（[可盈利目标目录](../profit_objectives/README.md)、
[证据复核](../assessments/profit-objectives-review.md)）。另有 119 个市场分析技能文档寄存在
`lixinger-openapi/skills`。它们在设计上属于 L5；完成许可核验前只登记来源，不复制内容，也不
成为 `lixinger-openapi` 或账户的运行时依赖。

## 4. 三条横切

### X1 契约与术语

跨层共用的名字与单位：五类市场事实时间戳、`instrument_id`、`schema_version`、币种与
`Decimal` 精度、目录与文件命名。

已完成：时间戳命名已统一（`event_at` / `published_at` / `known_at` / `ingested_at` /
`decision_at`），金额边界已规定使用 `Decimal`。

已完成：`instrument_id` 构成、schema 主/次版本升级、规范 hash 与签名要求集中定义在
[跨仓库共同约定](repo-conventions.md)第 4 节。具体账户可以增加字段，但不得改变共同字段语义。

**归属：investment-platform 定义，各层遵守。`quant-core` 不参与**——core 把标识视为不透明
label，把金额精度视为调用方声明的约束。

### X2 证据与制品

内容哈希、manifest、run 目录布局、replay receipt、留存期限。

`quant-core` 已明确排除（ADR-0003）。但 `short-alpha-admission/artifacts`、
`timesfm-stable-v1/artifacts/frozen` 各有一套，`PortfolioRelease` 也自带 `release_hash`。

**已决：格式与完整性规范由 investment-platform 定义，实现由各账户自己写。** 共同要求见
[跨仓库共同约定](repo-conventions.md)第 4 节；这样既不破坏 core 的无 I/O 约束，又保证跨账户
证据可比。

### X3 运行时与调度 — 各生产账户

每日流水线、cron、fail-closed、告警、值班与重跑。

现状只有 `short-alpha-admission/ops/bin/daily_paper_pipeline.sh` 与 `tools/run_*_cron.sh`。

**已决：每个账户自带调度，不建共享调度器。** 理由是账户独立性优先于运维便利——共享
调度器会成为单点，与"平台不可用时账户仍能运行"的约束直接冲突。平台只消费账户产出的
`AccountReport`，不感知账户如何被触发。见决策 D6。

## 5. 现有仓库处置

| 仓库 | 规模 | 归属层 | 处置方向 |
|---|---|---|---|
| `quant-core` | 候选计算组件 | L1 | 按 ADR-0004/0006 逐项验证和发布 |
| `investment-platform` | 投研工作区 | L2 + L4 + L5 + X1 | 新研究放 `research/<objective>/`；治理与方法保留在 `docs/` |
| `analysis_v2` | ~35 万行 | **历史 L2** | 冻结为只读研究沙盒与 oracle 来源；不再接收新目标或进入生产路径 |
| `short-alpha-admission` | ~13k 行 | **L3** | 保留账户闭环；准入判据和决定权归 L4，账户只消费签名决定 |
| `timesfm-stable-v1` | 预测服务 | **L2** | 只作研究信号源；若未来独立分配资本，必须作为新目标重新通过 G0–G5 |
| `lixinger-openapi` | 数据 + 119 技能 | **L0；暂存 L5 来源** | 数据查询留在 L0；技能只登记，许可核验后迁入 L5，不形成运行时依赖 |
| `stock-website-crawler` | 383MB 混合 | **L0 + 历史线索** | 爬虫归 L0；内含 `jk2bt` 只读、只作 E0；散落回测脚本冻结归档 |

`jk2bt` 内的社区策略与 `QuantsPlaybook` 是第三方版权材料，只作 E0 线索，**不得进入
`quant-core` 或任何可能对外共享的仓库**。

## 6. 已决设计清单

| 编号 | 决定 | 实施边界 |
|---|---|---|
| D1 | `analysis_v2` 冻结为历史 L2 研究沙盒；新目标只进 `investment-platform/research/` | 可作为带 commit 的 oracle 来源，不进入生产依赖 |
| D2 | `short-alpha-admission` 是 L3 账户；准入政策与签发权归平台 L4 | 账户只消费 `AdmissionDecision`，旧准入代码逐步退役 |
| D3 | 数据 adapter 由各研究项目/账户自有 | 可共享版本化不可变快照，不共享业务 reader 和 PIT 判断 |
| D4 | 研究项目/账户保存 PIT 快照，平台保存 manifest/hash | 留存期至少覆盖证据有效期及资本退出后的复核期 |
| D5 | `timesfm-stable-v1` 默认是 L2 信号源 | 独立获资前必须作为新目标重新准入，不能借用旧服务身份 |
| D6 | 调度由每个账户自带 | 平台不可用时，账户仍可在既有有效额度内运行 |
| D7 | 平台定义 artifact 完整性语义，账户各自实现 | manifest、hash、签名和 schema 规则见共同约定 |
| D8 | 标的 ID 与 schema 版本规则归平台共同契约 | 见跨仓库共同约定第 4 节 |
| D9 | 119 个分析技能的设计归属为 L5 | 当前只登记来源；许可核验后再迁移，禁止建立运行时依赖 |
| D10 | 券商 adapter 在账户达到 E5、申请进入 G6 时由该账户实现 | 没有真实成交不能获得 E6 |
| D11 | `stock-website-crawler` 按 L0 爬虫、只读 E0 线索和冻结脚本三类管理 | 物理拆分是清理任务，不得把混合仓库整体作为依赖 |
| D12 | 第三方材料与自有代码隔离 | 只保存来源、commit、许可和摘要；许可不明时禁止复制或对外共享 |

## 7. 规模约束

当前由单人配合 agent 维护。上表若全部拆分，仓库数量将达到十个以上。**层次划分表达的是职责
边界，不要求每层一个仓库。** 在账户数量少于三个之前，允许：

- L0 数据与 L2 研究暂时同仓；
- L5 知识暂存于 `investment-platform/docs`；
- X2 制品 spec 作为平台文档的一节，不单独立项。

真正不可合并的是三条：**账户之间不得合并**（一目标一闭环）、**core 不得与任何业务层合并**
（无 I/O 无业务）、**证据不得与代码合并**（证据包独立于产生它的版本留存）。
