# 决定记录 0001：一个项目允许多个候选策略

> 状态：Accepted v1.0
>
> 生效日期：2026-09-10
>
> 所有者：`investment-platform` 架构维护者
>
> 取代：无（首次就此问题给出权威决定）
>
> 适用范围：`trading-account-framework-design.md`、`strategy-project-template-system.md`、
> `strategy-admission-framework.md` 之间关于"一个项目能有几个生产策略"的表述关系

## 1. 冲突

[生产账户参考设计](trading-account-framework-design.md)（v1.2）写有：

> 一个仓库只有一个生产策略和一个生产配置。研究变体可以存在，但不能被生产入口动态选择。（§3.1）
>
> 每个项目只有一种收益机制和一个生产策略。（§29）

[策略方向项目模板体系设计](strategy-project-template-system.md)第 5 节允许：

> 一个项目可以有多个候选策略和多个策略版本，但最终只有一套统一组合声明、运行链路、账本和
> 损益口径。

`short-alpha-admission` 的现状也早已是后者：一个仓库同时承载十几个 `Watch`/`candidate` 策略，
通过统一组合发布收敛为一套账本。两份文档字面冲突，且现实已经偏离了 v1.2 的字面表述。

## 2. 决定

**"一个项目一个 P&L/账本身份"继续有效，"一个项目一个生产策略"被取代。**

- 一个项目（仓库）必须只有一个统一组合/账本身份，一套执行、成本和 DailyPnL 口径——这一点
  `trading-account-framework-design.md` §3.1 的"一个项目只对应一个 P&L"标题本身仍然成立，不
  改变；
- 一个项目允许同时存在多个策略包，前提是它们共同服务同一策略方向、共用同一个项目级输出契约、
  接受同一个外部组合决策边界——完整条件见
  [策略方向项目模板体系设计](strategy-project-template-system.md)第 5 节；
- 生产入口（`daily`）不得从多个互斥的生产配置里动态选择——"不能被生产入口动态选择"这句约束
  仍然有效，只是选择对象从"哪个策略是生产策略"变成"哪些策略在本次统一组合发布中处于什么
  role"，而角色本身来自外部批准的 `PortfolioRelease`，不是运行时猜测；
- 不同收益机制、不同账户、不同会计口径或不同市场日历，仍然必须拆成两个项目，不得塞进同一个
  统一组合——这是[系统全景](system-landscape.md)第 7 节"账户之间不得合并（一目标一闭环）"
  和[策略方向项目模板体系设计](strategy-project-template-system.md)第 5 节共同划的边界，本决定
  不改变它。

## 3. 后果

- [生产账户参考设计](trading-account-framework-design.md)升级到 v1.3：§3.1 与 §29 的措辞更新为
  引用本决定，不再字面要求"一个生产策略"；
- 新生成的 `strategy-project` 项目默认允许多策略，`account-skeleton` 保留原有单策略历史参考，
  不需要因本决定改动；
- 相似性治理与边际证据是多策略并存的强制配套，不能只接受本决定而不落地
  [策略准入框架（项目侧）](strategy-admission-framework.md)第 10 节；
- 本决定不追溯改变任何已签发的 `AdmissionDecision` 或已发布的 `PortfolioRelease`。
