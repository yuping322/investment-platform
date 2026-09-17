# investment-platform

> 状态：Accepted v1.2
>
> 生效日期：2026-09-10
>
> 所有者：`investment-platform` 维护者
>
> 取代：v1.1（2026-09-05）；本次只新增文档入口并修正一处失效链接，不改变任何规则

`investment-platform` 是投资研究工作区：保存候选收益目标、研究项目、证据评估、账户边界和
组合决策。日常工作的默认单位不是“平台功能”，而是一个小型、可证伪的策略研究项目。

## 默认工作方式

```text
一个收益假设
    -> research/<objective>/
    -> 可用数据 -> 目标权重 -> 成本后回测 -> 研究结论
    -> 证据足够后，才进入 paper/live 账户化
```

研究项目共享接口语义和模块依赖，但不依赖公共业务框架。`quant-core` 提供无 I/O、无策略身份的
计算函数；本仓库负责数据可用性、策略假设、执行假设和证据结论。

## 研究项目

新的股票策略默认放在 `research/<objective>/`。一个目录只验证一种收益机制，推荐从以下最小
形态开始：

```text
research/<objective>/
├── README.md       目标、假设、数据和停止条件
├── config.yaml     本轮冻结参数与成本假设
├── data.py         读取、规范化和 PIT
├── strategy.py     可用数据到目标权重
├── backtest.py     执行、成本、收益和净值
├── run.py          直线组合
└── tests/          PIT、时点和关键计算
```

这是职责参考，不是目录配额。逻辑足够小时可以合并文件；不得为完整感补建空层、公共基类、
注册表或工作流。

完整约定见[小型策略研究项目规范](docs/architecture/strategy-project-conventions.md)。

## 与 quant-core 的关系

```text
investment-platform/research     数据语义、策略目标、成本假设、证据
              |
              v
quant-core                       无状态、可独立测试的计算零件
```

研究代码直接调用所需的 core 函数，不增加本地 Service 或 Adapter 包装。业务含义不清楚、只有
当前策略使用的计算先留在研究目录；真正稳定的公共计算再按
[quant-core 边界](docs/architecture/quant-core-boundary.md)处理。

## 文档入口

- [小型策略研究项目规范](docs/architecture/strategy-project-conventions.md)
- [共同研究、准入与生产框架](docs/profit_objectives/00_common_framework.md)
- [可盈利目标目录](docs/profit_objectives/README.md)
- [十二类目标的当前证据复核](docs/assessments/profit-objectives-review.md)
- [十二类真实数据重构与运行审计（2026-09-09）](docs/assessments/real-data-run-20260909.md)
- [quant-core 使用边界](docs/architecture/quant-core-boundary.md)
- [跨仓库共同约定](docs/architecture/repo-conventions.md)
- [生产账户参考设计](docs/architecture/trading-account-framework-design.md)
- [跨账户资本协调与组合发布](docs/architecture/portfolio-coordination.md)
- [系统全景](docs/architecture/system-landscape.md)
- [十二类研究实现验证计划](docs/architecture/research-framework-validation.md)
- [模板目录与选择表](templates/README.md)
- [策略准入框架（项目侧）](docs/architecture/strategy-admission-framework.md)
- [Review 板契约：跨项目统一口径](docs/architecture/review-board-contract.md)
- [策略方向项目模板体系设计](docs/architecture/strategy-project-template-system.md)
- [决定记录 0001：一个项目允许多个候选策略](docs/architecture/decision-0001-multi-strategy-per-project.md)

## 当前实现

十二个 `research/objective_*` 入口默认并强制校验真实数据血缘，最小策略和成本后回测直接消费真实
市场观察。确定性夹具只保存在 `research/testing/`，用于单元测试和显式 smoke run，不再混在正式
`data.py` 或 `project.py` 中。这些项目用于验证研究框架和 `quant-core` 边界，不代表已经获得生产准入。

使用 Python 3.11+ 安装固定版本依赖后，可以运行：

```bash
python scripts/check_research_projects.py
pytest -q research
python scripts/run_research_smoke.py
```

每个项目的默认 `STOP` 或 `CONTINUE` 来自真实数据；样本外、容量和前向证据仍需按各项目的
`decision.md` 逐项补齐。`scripts/run_research_smoke.py` 的结果只验证代码不变量，不作为收益证据。

### 真实数据运行

真实数据入口是 [`scripts/run_research_real.py`](scripts/run_research_real.py)，
默认使用 AKShare，并将原始结果缓存到 `data/real_cache/`（该目录不入库）：

```bash
uv pip install -e ".[real-data]"
set -a; source /path/to/analysis_v2/.env; set +a
python scripts/run_research_real.py --all
# 生产准入审计：任何项目缺少生产级证据时 fail-closed
python scripts/run_research_real.py --all --strict-production
```

每个项目自己的 `run.py` 也默认使用真实数据；确定性数据只能显式指定：

```bash
python -m research.objective_01_stock_mean_reversion.run
python -m research.objective_01_stock_mean_reversion.run --fixture
```

Token 只从环境变量读取；当前 Tushare Token 若不可用会明确报错，真实运行默认不依赖它。各项目的
真实数据窗口、观察字段、派生字段、可用时点规则和数据集名称均随运行结果输出。08 使用动态选出的
ETF 与历史单位 NAV；11 接入真实公司行为、双市场日历和换汇价差；12 使用完整官方结算链与中债
国债曲线，但没有历史可执行 bid/ask 时会阻断 P&L；09 只使用供应商当前可提供的分钟窗口。这些结果
不能直接视为生产级交易证据。

## 原则

1. 一个研究项目只回答一个收益机制。
2. PIT、执行时点、成本和样本外证据从第一版就显式存在。
3. 同一业务判断只写一次；内部数据流保持线性。
4. 研究阶段只产出目标权重和成本后结果，不提前实现生产账户设施。
5. 候选目标不是生产承诺；通过 G4、获准进入 G5 后才建立订单、成交、账本与每日运行。
6. 规范通过项目文档和 `AGENTS.md` 影响开发，不作为运行时依赖进入策略代码。

## 文档权威顺序

同一问题出现不同表述时，按以下顺序解释；低位文档不得静默覆盖高位文档：

1. [共同研究、准入与生产框架](docs/profit_objectives/00_common_framework.md)定义 G0–G7、E0–E6 和业务准入门槛；
2. [quant-core 使用边界](docs/architecture/quant-core-boundary.md)定义 core 的能力准入；
3. [跨仓库共同约定](docs/architecture/repo-conventions.md)定义跨仓库契约；
4. [小型策略研究项目规范](docs/architecture/strategy-project-conventions.md)约束 G0–G4 研究代码；
5. [生产账户参考设计](docs/architecture/trading-account-framework-design.md)约束获准进入 G5 的 CNY 现金股票/ETF 账户；
6. [跨账户资本协调与组合发布](docs/architecture/portfolio-coordination.md)定义平台侧准入决定与资本发布；
7. [系统全景](docs/architecture/system-landscape.md)定义现有资产的层次、所有权和处置决定；
8. 目标文档定义候选机制，不保存可变化的当前证据等级；[证据复核](docs/assessments/profit-objectives-review.md)是带来源的证据快照。

[策略准入框架（项目侧）](docs/architecture/strategy-admission-framework.md)、
[策略方向项目模板体系设计](docs/architecture/strategy-project-template-system.md)和
[决定记录 0001](docs/architecture/decision-0001-multi-strategy-per-project.md)已于 Batch 0 通过，
补充到权威顺序第 5 位之后：它们约束获准进入 G5 之后、由模板生成的策略项目，不改变第 1–4 位
文档对 G0–G4 研究项目和 `quant-core` 边界的约束。

`Accepted` 文档是当前规范，`Draft` 只提供建议，不产生约束。Accepted 文档发生语义变化时必须
提升文档版本、记录日期并同步所有低位引用；被替代的规则要明确写出 supersedes 关系，不能只在
另一份文档中留下不同说法。
