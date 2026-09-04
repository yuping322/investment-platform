# investment-platform

`investment-platform` 保存投资业务目标、账户边界、研究准入规则和整体架构决策。

它不是策略运行时，也不把不同收益机制重新组合成一个大系统。具体策略分别存在于独立业务仓库中；无业务、无状态、经过两个以上真实消费者验证的技术机制，可以下沉到 `quant-core`。

## 分层

```text
investment-platform              业务目标、证据等级、账户组合与生命周期
        │
        ├── etf-trend-account    ETF 趋势与现金防守业务
        ├── mean-reversion-*     低换手均值回归业务
        └── event-alpha-*        单一公开信息事件业务
                 │
                 ▼
quant-core                       无策略名、无账户政策、无生产状态的技术机制
```

依赖只能由业务项目指向 `quant-core`。`quant-core` 不得依赖 `investment-platform` 或任何具体策略项目。

## 文档入口

- [可盈利目标目录](docs/profit_objectives/README.md)
- [十二类目标的当前证据复核](docs/assessments/profit-objectives-review.md)
- [三类账户精简框架设计](docs/architecture/trading-account-framework-design.md)
- [quant-core 使用边界、准入与迁移](docs/architecture/quant-core-boundary.md)
- [跨账户资本协调与组合发布](docs/architecture/portfolio-coordination.md)
- [系统全景：层次、所有权与资产处置](docs/architecture/system-landscape.md)

## 当前原则

1. 一个收益机制对应一个独立账户和业务仓库。
2. 候选目标不是实现承诺；证据不足时只做数据审计或最小证伪。
3. 共享技术能力必须无业务、无状态、确定性、可独立测试。
4. 没有第二个真实消费者，不为“未来复用”抽取核心能力。
5. `investment-platform` 只协调目标和资本，不接管各账户内部信号、订单、成交和账本。
