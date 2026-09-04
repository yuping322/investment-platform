# investment-platform

`investment-platform` 保存投资业务目标、账户边界、研究准入规则和整体架构决策。

它不把不同收益机制重新组合成一个大系统。每个策略是本仓库内一个独立、简单、可单独删除的小项目，彼此不互相 import；策略之间允许复制粘贴，不预先抽取公共层。

## 布局

```text
investment-platform
├── docs/                业务目标、证据等级、生命周期、资本协调
└── strategies/
    ├── etf_trend/       ETF 趋势与现金防守（自带数据、信号、成交、账本）
    ├── mean_reversion/  低换手均值回归（同上，与上者不共用代码）
    └── <下一个>/
```

策略目录之间零依赖。共用的只有 [`docs/`](docs/) 里的目标、证据判据和六条显式约定，见[仓库约定](docs/architecture/repo-conventions.md)。

`quant-core` 当前暂缓建设：在两个真实在跑的策略各自实现了同一段计算之前，不抽取共享机制。

## 文档入口

- [可盈利目标目录](docs/profit_objectives/README.md)
- [十二类目标的当前证据复核](docs/assessments/profit-objectives-review.md)
- [三类账户精简框架设计](docs/architecture/trading-account-framework-design.md)
- [quant-core 使用边界、准入与迁移](docs/architecture/quant-core-boundary.md)
- [跨账户资本协调与组合发布](docs/architecture/portfolio-coordination.md)
- [仓库约定：单仓库、多策略、允许复制](docs/architecture/repo-conventions.md)
- [系统全景：层次、所有权与资产处置](docs/architecture/system-landscape.md)

## 当前原则

1. 一个收益机制对应一个策略目录和一份独立账本；代码可以复制，账本绝不合并。
2. 候选目标不是实现承诺；证据不足时只做数据审计或最小证伪。
3. 简单优先：不建通用基类、插件系统或统一配置框架；重复优于过早抽象。
4. 没有两个真实在跑的策略各自实现同一段计算，不抽取共享机制。
5. 显式规范只保留"不写下来就会静默出错"的六条，其余由写代码时判断。
