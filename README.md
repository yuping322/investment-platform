# investment-platform

`investment-platform` 保存投资业务目标、账户边界、研究准入规则和整体架构决策。

它不是策略运行时，也不把不同收益机制重新组合成一个大系统。每个收益机制是一个**端到端的独立业务仓库**——自己取数、出信号、下单、记账、出报告；无业务、无状态的技术机制下沉到 `quant-core`。

## 分层

```text
investment-platform              业务目标、证据等级、账户组合与生命周期
        │
        ├── etf-trend-account    ETF 趋势与现金防守（端到端：数据→信号→成交→账本→报告）
        ├── mean-reversion-*     低换手均值回归（同上，与其他仓库零依赖）
        └── event-alpha-*        单一公开信息事件（同上）
                 │
                 ▼
quant-core                       无策略名、无账户政策、无生产状态的技术机制
```

依赖只能由业务项目指向 `quant-core`。业务仓库之间零依赖，也不 import `investment-platform`——本仓库提供判据和额度，不提供代码。

`quant-core` 是无状态算法零件箱，引用一个函数不带来框架负担。准入分两档：确定型计算（指标、绩效统计、因子评价、截面算子、组合权重）现在即可下沉；语义型计算（账本口径、成交判据、成本口径）等两个业务仓库各自实现后再下沉。见[跨仓库共同约定](docs/architecture/repo-conventions.md)。

## 文档入口

- [可盈利目标目录](docs/profit_objectives/README.md)
- [十二类目标的当前证据复核](docs/assessments/profit-objectives-review.md)
- [三类账户精简框架设计](docs/architecture/trading-account-framework-design.md)
- [quant-core 使用边界、准入与迁移](docs/architecture/quant-core-boundary.md)
- [跨账户资本协调与组合发布](docs/architecture/portfolio-coordination.md)
- [跨仓库共同约定](docs/architecture/repo-conventions.md)
- [账户骨架：端到端可运行样例，供复制](templates/account-skeleton/README.md)
- [系统全景：层次、所有权与资产处置](docs/architecture/system-landscape.md)

## 当前原则

1. 一个收益机制对应一个端到端的独立业务仓库和一份独立账本。
2. 候选目标不是实现承诺；证据不足时只做数据审计或最小证伪。
3. 共享技术能力必须无业务、无状态、确定性、可独立测试。
4. 语义由业务决定的能力，没有第二个真实消费者不抽取；正确性由数学决定的计算不受此限。
5. `investment-platform` 只协调目标和资本，不接管各账户内部信号、订单、成交和账本。
