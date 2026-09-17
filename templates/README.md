# 模板目录

这里的每个模板都是**复制起点**，不是可 import 的运行时框架。复制之后，生成的项目拥有自己的
代码、配置、发布节奏和历史兼容策略；模板后续升级不会自动改变已经复制出去的项目。

唯一允许的平级代码依赖是固定版本、可安装、可校验的 [`quant-core`](https://github.com/yuping322/quant-core)。
生成项目之间、生成项目与 `investment-platform` 之间都不得互相 import。

## 选择哪一个

| 模板 | 适用阶段 | 典型形态 | 不要用它做什么 |
|---|---|---|---|
| [`research-objective/`](research-objective/README.md) | G0–G4 | 一个目录回答一个收益机制：数据 → 目标权重 → 成本后回测 → 结论 | 不要加 Engine、Manager、Registry、Workflow 或插件层 |
| [`strategy-project/`](strategy-project/TEMPLATE.md) | 通过 G4、获平台批准进入 G5 之后 | 多候选策略、统一 CLI、paper、准入、复评、不可变产物 | 不要把无关策略方向塞进同一个项目 |
| [`account-skeleton/`](account-skeleton/README.md) | `historical-reference` | 早期 G5 账户形状的阅读材料 | 不是当前生产契约，不要作为新项目起点，不要 import |

判断规则：

1. 还在证伪一个收益机制 → `research-objective/`；
2. 机制已经通过 G4、拿到平台批准进入 G5，并且需要长期 `daily`、paper、准入和复评 → `strategy-project/`；
3. 只是想看看早期账户长什么样 → `account-skeleton/`，只读。

同一方向下有多个候选策略或多个并行版本，仍然只生成**一个**项目。需要不同账户、不同会计口径、
不同市场日历或独立资本授权时，才生成第二个项目。

## 当前状态

- `research-objective/`：只有 README 形式的约定，复制时按 README 建立文件；
- `account-skeleton/`：可运行的历史样例；
- `strategy-project/`：**Batch 0–6 已完成**，可用于生成新项目。设计见
  [策略方向项目模板体系设计](../docs/architecture/strategy-project-template-system.md)与
  [策略准入框架（项目侧）](../docs/architecture/strategy-admission-framework.md)；当前真实完成度见
  [`strategy-project/docs/operations/CURRENT_STATE.md`](strategy-project/docs/operations/CURRENT_STATE.md)。

生成一个新项目：

```bash
python scripts/scaffold_strategy_project.py \
  --project-id new_direction --core-package new_direction_core \
  --extension-package new_direction_extensions --cli-name new-direction \
  --strategy-output-model target_portfolio --asset-domain equity \
  --output ../new-direction
```

验证模板自身（生成两个不同命名/输出模型的临时项目，跑通构建、安装、测试和 CLI 全链路）：

```bash
python scripts/check_template_generation.py
```

## 相关规范

- [小型策略研究项目规范](../docs/architecture/strategy-project-conventions.md)：G0–G4 研究代码边界；
- [共同研究、准入与生产框架](../docs/profit_objectives/00_common_framework.md)：G0–G7、E0–E6 与默认准入门槛；
- [策略准入框架（项目侧）](../docs/architecture/strategy-admission-framework.md)：项目侧准入证据、冻结、生命周期；
- [Review 板契约：跨项目统一口径](../docs/architecture/review-board-contract.md)：`evidence_status`、绩效口径、period 边界、仓位结转在模板里的具体实现；
- [跨账户资本协调与组合发布](../docs/architecture/portfolio-coordination.md)：平台侧准入决定与资本发布；
- [生产账户参考设计](../docs/architecture/trading-account-framework-design.md)：G5 之后的账户能力参考。
