# 系统全景：层次、所有权与资产处置

> 状态：Draft
>
> 日期：2026-09-04
>
> 目的：回答"除了 core、规范和业务，还有哪些"。本文只描述职责归属与现有资产的处置方向，
> 不描述任何账户的策略内容。

## 1. 结论

> 修订（2026-09-04）：已采纳单仓库形态——策略作为独立小项目集中在
> `investment-platform/strategies/`，允许复制，`quant-core` 暂缓，见[仓库约定](repo-conventions.md)。
> 下面的层次划分**描述职责，不再描述仓库边界**：第 3 节的 L1/L2/L3 目前全部落在同一个仓库内。
> 第 5 节的资产处置和第 6 节的未决决策不受影响。

现有架构文档描述了三个角色：`quant-core`（机制）、`investment-platform`（治理）、业务账户
（闭环）。实际运转需要 **六层 + 三条横切**。缺失的三层是：

| 缺口 | 现状 | 后果 |
|---|---|---|
| **研究与证伪层** | 未被任何架构文档承认，但 `analysis_v2` 约 35 万行代码住在这里 | 最大的资产没有归属，也没有退出条件 |
| **外部接入层** | 数据获取在四个仓库各实现一遍，无归属决策 | 三个账户将来各接一遍数据源，PIT 语义会分叉 |
| **运行时与调度** | 只存在于 `short-alpha-admission/ops` 的脚本里 | 第二个账户上线时才会发现无处安放 |

其余三层与三条横切多数已有文档，但所有权未全部落实。

## 2. 全景

```mermaid
flowchart TB
    K[L5 知识与方法论<br/>收益机制目录 · 证据等级 · 研究纪律 · 分析技能]
    G[L4 平台治理<br/>investment-platform<br/>目标漏斗 · 准入 · 生命周期 · 资本分配]
    A[L3 业务账户<br/>一目标一闭环<br/>资格→信号→目标→订单→成交→账本→归因]
    R[L2 研究与证伪<br/>线索 · 评价 · 闸门 · 锁箱<br/>产物是证据包，不是运行代码]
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

依赖方向仍然唯一：上层依赖下层，`quant-core` 不依赖任何其它层。研究层是旁挂，不在账户的
日常运行路径上。

## 3. 逐层职责

### L0 外部接入（缺归属）

取数、字段映射、PIT 快照落盘、数据质量检查、券商通道。

现有实现散落在四处：`analysis_v2/data_download`、`short-alpha-admission/{data,refresh}`、
`lixinger-openapi`、`stock-website-crawler`。券商通道尚不存在，全部成交为模拟。

未决：见决策 D3、D4、D10。

### L1 计算机制 — `quant-core`（暂缓）

无 I/O、无业务、确定性计算。边界与重启条件见
[quant-core 使用边界、准入与迁移](quant-core-boundary.md)。

当前不建设：这一层的计算写在各策略目录里，允许重复。

### L2 研究与证伪（缺归属）

回答"这个机制是否存在、成本后是否还在"。产物是**证据包**——数据版本、参数空间、实验次数、
样本外与锁箱结果、结论与停止判据——而不是可运行的生产代码。

这一层与账户层的区别是：**它不持仓、不下单、不记账，也不需要每日按时产出**。它可以失败、
可以推翻自己、可以留下死胡同。账户层不行。

研究层的代码质量要求低于账户层，但**证据纪律要求高于账户层**：G0–G7 与 E0–E6 主要约束的
是这一层，见[共同研究、准入与生产框架](../profit_objectives/00_common_framework.md)。

未决：见决策 D1、D5。

### L3 业务账户

一个收益目标一个策略目录一份账本，闭环覆盖：数据资格 → 信号 → 目标仓位 → 订单 → 成交 →
账本 → 归因 → `AccountReport`。策略目录之间零依赖，代码允许复制，**账本绝不合并**。

当前唯一真实存在的是 `short-alpha-admission`（外部仓库，见决策 D2）。
`strategies/etf_trend/` 与 `strategies/mean_reversion/` 尚未建立。

未决：见决策 D2。

### L4 平台治理 — `investment-platform`

目标漏斗、证据等级、账户生命周期、资本分配与组合发布。见
[跨账户资本协调与组合发布](portfolio-coordination.md)与
[三类账户精简框架设计](trading-account-framework-design.md)。职责已明确。

### L5 知识与方法论

收益机制目录（十二类）、研究纪律、准入判据、分析方法论、agent 工作手册。

部分已在本仓库（[可盈利目标目录](../profit_objectives/README.md)、
[证据复核](../assessments/profit-objectives-review.md)）。另有 119 个市场分析技能文档寄存在
`lixinger-openapi/skills`——它们是方法论资产，却住在一个数据适配仓库里。

未决：见决策 D9。

## 4. 三条横切

### X1 契约与术语

跨层共用的名字与单位：`known_at` 四时间戳、`instrument_id`、`schema_version`、币种与
`Decimal` 精度、目录与文件命名。

已完成：时间戳命名已统一（`event_at` / `published_at` / `known_at` / `ingested_at` /
`decision_at`），金额边界已规定使用 `Decimal`。

未完成：`instrument_id` 的构成规则、`schema_version` 的升级规则、跨仓库文件命名。这些应在本
仓库集中为一份契约规格，而不是每个账户各写一遍。见决策 D8。

**归属：investment-platform 定义，各层遵守。`quant-core` 不参与**——core 把标识视为不透明
label，把金额精度视为调用方声明的约束。

### X2 证据与制品

内容哈希、manifest、run 目录布局、replay receipt、留存期限。

`quant-core` 已明确排除（ADR-0003）。但 `short-alpha-admission/artifacts`、
`timesfm-stable-v1/artifacts/frozen` 各有一套，`PortfolioRelease` 也自带 `release_hash`。

**建议归属：格式规范由 investment-platform 定一份 spec，实现由各账户自己写。** 这样既不破坏
core 的无 I/O 约束，又保证跨账户的证据可比。见决策 D7。

### X3 运行时与调度（缺归属）

每日流水线、cron、fail-closed、告警、值班与重跑。

现状只有 `short-alpha-admission/ops/bin/daily_paper_pipeline.sh` 与 `tools/run_*_cron.sh`。

**建议归属：每个账户自带调度，不建共享调度器。** 理由是账户独立性优先于运维便利——共享
调度器会成为单点，与"平台不可用时账户仍能运行"的约束直接冲突。平台只消费账户产出的
`AccountReport`，不感知账户如何被触发。见决策 D6。

## 5. 现有仓库处置

| 仓库 | 规模 | 归属层 | 处置方向 |
|---|---|---|---|
| `quant-core` | 骨架 | L1 | **暂缓**（ADR-0006）。保留设计文档，等两个在跑的策略出现同一段计算再重启 |
| `investment-platform` | 文档 | L4 + X1 | 继续；补 X1 契约规格与 X2 制品 spec |
| `analysis_v2` | ~35 万行 | **L2** | 定位待决（D1）。建议：冻结为研究沙盒与算法来源，不再作为生产路径演进 |
| `short-alpha-admission` | ~13k 行 | **L3** | 定位待决（D2）。其"准入"职责与平台重叠，需要划清 |
| `timesfm-stable-v1` | 预测服务 | L2 或 L3 | 定位待决（D5）。其 frozen manifest 模式可作为 X2 spec 的参考实现 |
| `lixinger-openapi` | 数据 + 119 技能 | **L0 + L5** | 建议拆分：数据查询归 L0，技能文档归 L5（D9） |
| `stock-website-crawler` | 383MB 混合 | **L0 + L2 + 杂物** | 建议拆分：爬虫归 L0；`jk2bt` 独立为只读线索源；散落的回测脚本归档 |

`jk2bt` 内的社区策略与 `QuantsPlaybook` 是第三方版权材料，只作 E0 线索，**不得进入
`quant-core` 或任何可能对外共享的仓库**。

## 6. 未决决策清单

| 编号 | 决策 | 阻塞什么 | 建议 |
|---|---|---|---|
| D1 | `analysis_v2` 的定位与退出条件 | 最大资产无归属；core 迁移的 oracle 来源不稳定 | 冻结为研究沙盒；明确"不再新增生产职责" |
| D2 | `short-alpha-admission` 是账户还是准入系统 | 与平台治理职责重叠 | 拆：账户闭环留下，准入判据上移到平台 |
| D3 | 数据层是共享仓库还是各账户自接 | 三个账户的 PIT 语义会分叉 | 共享 L0 仓库产出快照，账户只读消费 |
| D4 | PIT 快照的物理存储归属与留存期 | 证据可复现性 | 与 D3 一并决定 |
| D5 | `timesfm-stable-v1` 是 alpha 源还是独立账户 | 影响它是否需要账本与 `AccountReport` | 先按 L2 处理，除非它要独立分配资本 |
| D6 | 调度归属 | 第二个账户上线时爆发 | 账户自带，不建共享调度器 |
| D7 | artifact 格式规范归属 | 跨账户证据不可比 | 平台定 spec，账户各自实现 |
| D8 | `instrument_id` 与 `schema_version` 规则 | 跨账户暴露聚合会静默出错 | 平台补一份契约规格 |
| D9 | 119 个分析技能的归属 | 方法论资产寄存在数据仓库 | 迁入平台 L5 或独立知识仓库 |
| D10 | 券商接入的时点与归属 | 目前全模拟，E6 之前不阻塞 | 推迟到首个账户达到 E5 |
| D11 | `stock-website-crawler` 的拆分 | 383MB 混合仓库难以审计 | 按 L0 / 线索源 / 归档三分 |
| D12 | 第三方代码的隔离与标注 | 合规风险 | 在 L5 记录来源与许可，禁止跨仓库复制 |

## 7. 规模约束

当前由单人配合 agent 维护。上表若全部拆分，仓库数量将达到十个以上。**层次划分表达的是职责
边界，不要求每层一个仓库。** 在账户数量少于三个之前，允许：

- L0 数据与 L2 研究暂时同仓；
- L5 知识暂存于 `investment-platform/docs`；
- X2 制品 spec 作为平台文档的一节，不单独立项。

在单仓库形态下，真正不可合并的收敛为两条：**账本之间不得合并**（一目标一份账，否则算不出
是谁在赚钱）、**证据不得与代码合并**（证据包独立于产生它的版本留存）。

代码层面的隔离不再由仓库边界保证，改由一条约定保证：策略目录之间不互相 import。
