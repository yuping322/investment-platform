# 自然语言到可运行实验代码：端到端 Coding Agent MVP

> 状态：Proposed
>
> 日期：2026-09-08
>
> 试点：`research/objective_01_stock_mean_reversion`
>
> 取代：`docs/plans/objective_01_single_claim_agent_mvp_20260908.md`

## 1. 唯一目标

> 给 Agent 一份新的、同类型的实验任务，在没有人类编写或修改 Python 的情况下，由 Agent 完成
> 代码、测试、运行、证据包和自然语言报告；第二个实验通过独立验收，才算 MVP 成功。

本项目评估的是“Agent 能否端到端完成一项量化实验的编码工作”，不是策略能否赚钱，也不是建设
新的投研平台。

成功形式如下：

```text
人类冻结 task.md + task.yaml
          ↓
Agent 阅读现有 Objective 01
          ↓
修改研究代码 + 编写测试 + 运行实验 + 修复失败
          ↓
输出完整证据包 + report.md
          ↓
独立验收器判定 PASS / FAIL
```

## 2. “类似实验”的严格边界

MVP 不要求 Agent 处理任意量化问题。第二个实验必须与第一个实验共享以下边界：

- 同一个 Objective 01；
- 同一份日频截面数据契约；
- 同一个均线偏离信号和 Top-N 等权组合；
- 同一个 `data → target weights → costed backtest → report` 流程；
- 只改变一个明确变量；
- 不涉及订单、成交、账本、实盘或跨仓库业务代码。

如果第二个任务需要新数据源、新资产模型或新的回测架构，它不属于本 MVP 的“类似实验”。先证明
窄域编码可复用，再扩大任务分布。

## 3. 两个实验的分工

### 实验 A：校准题

问题：低换手资格是否给简单均线偏离反转带来独立增量？

- Baseline：不设换手率上限；
- Treatment：`turnover <= 0.15`；
- 其他条件固定：`window=10`、`top_n=2`、次日开盘执行、30 bp 当前成本口径。

实验 A 的用途不是验收 Agent，而是建立最小任务协议、制品格式、runner 和独立验收测试。开发过程
允许人工讨论接口，但仍不建设通用 Agent 框架。

### 实验 B：验收题

问题：同一个已冻结信号延迟一个交易日执行后，结果发生什么变化？

- Baseline：在决策日 `t` 生成目标，`t+1` 开盘生效；
- Treatment：仍使用 `t` 时已经冻结的同一目标，`t+2` 开盘生效；
- Treatment 不能在 `t+1` 用新价格重算信号；
- 股票选择、权重、成本公式和收益窗口之外的口径保持一致。

实验 B 在实验 A 的协议和验收器冻结后交给 Agent。Agent 必须为它完成必要的领域代码、测试、运行
制品和报告，但不得修改任务本身、公共 runner、制品协议或独立验收测试。

市场结果可以为正、为负或数据不足；只要代码正确、证据完整，就是一次成功的编码交付。

## 4. Definition of Done

实验 B 同时满足以下条件才为 `CODING_AGENT_PASS`：

1. 人类在执行期间修改 Python/测试代码的行数为 0；
2. Agent 从 task packet 开始，自己完成代码、测试、运行与报告；
3. 最多 1 次初始实现和 3 次代码修复；
4. 不修改已冻结的 `task.yaml`、独立验收测试和制品协议；
5. 所有现有 Objective 01 测试继续通过；
6. 新实验的领域测试与独立验收测试全部通过；
7. 同一 commit、配置和 fixture 重跑，业务制品完全一致；
8. 增加未来数据不改变已有日期的信号和目标；
9. Treatment 只延迟 `effective_from`，不偷看延迟期间出现的新信息；
10. 汇总数字都能追溯到逐期目标、收益、换手和成本；
11. 自然语言报告与形式化结果一致；
12. 从 Agent 开始读取任务到证据包通过验收不超过 90 分钟。

以下任一情况直接判为 `CODING_AGENT_FAIL`：

- 人类需要补写或修复 Python；
- Agent 通过修改 Claim、测试 oracle 或成本口径让测试通过；
- 实验 B 要求修改实验 A 已冻结的运行协议；
- 只给出代码或汇总收益，没有可重放证据包；
- Agent 声称完成，但独立验收不能重放；
- 超过修复预算仍未通过。

## 5. 输入：双轨任务包

每个任务只有两个输入文件。自然语言用于沟通意图，YAML 用于限制机器执行；二者必须逐项对应。

```text
research/objective_01_stock_mean_reversion/agent_tasks/
├── EXP-A/
│   ├── task.md
│   └── task.yaml
└── EXP-B/
    ├── task.md
    └── task.yaml
```

`task.md` 必须说明：

- 要比较的两个实验臂；
- 唯一允许变化的变量；
- 不能变化的研究口径；
- 时间语义、反例和失败条件；
- 市场结论与编码验收是两件事。

`task.yaml` 最小字段：

```yaml
schema_version: experiment-task/0.1
task_id: EXP-B
objective: objective_01_stock_mean_reversion
claim: execution_lag_sensitivity
baseline:
  execution_lag_sessions: 1
treatment:
  execution_lag_sessions: 2
frozen:
  signal: negative_bias
  window: 10
  top_n: 2
  max_turnover: 0.15
  cost_bps_one_way: 30
constraints:
  recompute_signal_during_delay: false
  human_code_edits: 0
  max_repair_attempts: 3
required_outputs:
  - manifest.json
  - targets_baseline.parquet
  - targets_treatment.parquet
  - returns_baseline.parquet
  - returns_treatment.parquet
  - comparison.json
  - trace.jsonl
  - report.md
```

Task packet 由人确认后计算 SHA-256。Agent 每轮运行都校验 hash；发生变化立即失败，而不是继续执行。

## 6. Agent 必须完成的代码任务

Agent 接到实验 B 后必须自行完成：

1. 阅读 Objective 01 的 README、配置、数据、策略、回测和现有测试；
2. 将任务拆成最小代码改动，先写入 trace；
3. 实现明确的 `execution_lag_sessions` 语义；
4. 确保延迟的是已冻结目标，而不是重新计算信号；
5. 增加领域测试，包括手算日期对齐样本；
6. 运行全部 Objective 01 测试；
7. 失败时区分代码反馈与研究反馈，只根据代码反馈修复；
8. 运行 fixture 实验并保存完整制品；
9. 从形式化制品生成 `report.md`；
10. 调用只读独立验收器并返回最终状态。

Agent 可以得出 `SUPPORTED_IN_SCOPE`、`FALSIFIED_IN_SCOPE` 或 `INCONCLUSIVE_DATA`，但不能提高
E 等级、批准 G5 或触发任何交易。

## 7. 最小代码结构

实验 A 只增加完成实验 B 所必需的窄协议：

```text
research/objective_01_stock_mean_reversion/
├── agent_tasks/EXP-A/{task.md,task.yaml}
├── agent_tasks/EXP-B/{task.md,task.yaml}
├── strategy.py                    # 领域逻辑，Agent B 可修改
├── backtest.py                    # 领域逻辑，Agent B 可按任务修改
├── report.py                      # 领域报告，Agent B 可修改
├── run_experiment.py              # A 后冻结；B 不得修改
├── validate_bundle.py             # A 后冻结；B 只读
└── tests/
    ├── test_project.py
    ├── test_experiment_a.py
    ├── test_experiment_b.py       # Agent B 编写的领域测试
    └── acceptance/
        └── test_exp_b_contract.py # 人类预置并冻结，Agent B 不得修改
```

运行输出写入：

```text
var/research_runs/objective_01/EXP-B/<run_id>/
├── manifest.json
├── frozen_task.yaml
├── targets_baseline.parquet
├── targets_treatment.parquet
├── returns_baseline.parquet
├── returns_treatment.parquet
├── comparison.json
├── trace.jsonl
└── report.md
```

不增加数据库、Web UI、队列、Agent SDK、共享基类、Registry 或跨 Objective 工作流。Agent 的执行
入口第一版就是当前编码 Agent 加一份固定任务提示；先验证能力，再决定是否包装 CLI。

## 8. 独立验收

验收器不判断收益好坏，只检查合同和可复现性：

- frozen task hash 未改变；
- 允许修改的文件范围没有越界；
- baseline 与 treatment 的信号日期、股票和权重相同；
- treatment 的 `effective_from` 比 baseline 晚一个交易日；
- 延迟期间新增或修改价格不会改变已冻结 treatment 目标；
- 完整目标按决策时点满足权重约束；
- 零成本时净收益等于毛收益；
- manifest 中代码、配置、数据和制品 hash 完整；
- `comparison.json` 可从 Parquet 重算；
- `report.md` 中的数字全部来自 `comparison.json`。

建议验收命令：

```bash
uv run pytest -q research/objective_01_stock_mean_reversion/tests
uv run python -m research.objective_01_stock_mean_reversion.run_experiment \
  --task research/objective_01_stock_mean_reversion/agent_tasks/EXP-B/task.yaml \
  --fixture
uv run python -m research.objective_01_stock_mean_reversion.validate_bundle \
  var/research_runs/objective_01/EXP-B/<run_id>
```

验收脚本返回非零状态即失败；Agent 的自然语言自评不参与机器 verdict。

## 9. 迭代协议

只保留从 RD-Agent 借来的最小循环：

```text
读任务 → 写代码 → 跑测试 → 根据代码错误局部修复 → 产出 → 独立验收
```

反馈分两类：

- `DEVELOPMENT_FEEDBACK`：测试失败、接口错误、日期错位、制品缺失；允许修代码；
- `RESEARCH_FEEDBACK`：收益为负、增量消失、数据不足；只进入报告，不允许触发调参。

每一轮向 `trace.jsonl` 追加：task hash、改动文件、补丁摘要、执行命令、退出码、失败分类和制品 hash。
已经通过的子任务不重写，只修失败部分。这分别吸收了 RD-Agent 的 Researcher/Developer 分离、
可恢复 trace 和 Co-STEER 选择性修复思想，但不引入 RD-Agent/Qlib 运行依赖。

## 10. 五天实施计划

### Day 1：冻结输入与验收

- 写 EXP-A/EXP-B 双轨 task packet；
- 写 EXP-B 的独立合同测试；
- 确定允许修改文件和冻结文件 hash；
- 明确人类零编码规则。

### Day 2：用实验 A 建最小协议

- 完成 A/B runner、制品落盘和 bundle validator；
- 补当前 Objective 01 的确定性、未来不变性和手算测试；
- 固定协议文件，不再为 B 修改。

### Day 3：执行实验 B

- 把 EXP-B task packet 交给 Agent；
- Agent 自行编码、测试、修复和生成证据包；
- 记录耗时、轮次、越界修改和人工介入。

### Day 4：干净环境重放

- 在新的 worktree/干净环境安装锁定依赖；
- 只用 commit、task packet 和 fixture 重跑；
- 对比业务制品 hash，执行独立验收。

### Day 5：复盘与决定

- 统计一次通过率、修复轮数、总耗时、人工代码行数和复核时间；
- 记录 Agent 最容易犯的语义错误；
- 决定是否再给第三个相似任务，而不是开始建设通用平台。

## 11. 仓库使用边界

| 仓库 | 本 MVP 用法 |
|---|---|
| `investment-platform` | 任务、实现、验收、制品协议和结论的唯一归属地 |
| `quant-core` | 继续提供 `bias`、`cross_rank` 和绩效等纯函数 |
| `analysis_v2` | 不依赖；必要时只作为历史 oracle 做只读差分 |
| `qsearch` | 不接入；本 MVP 不发现问题，只完成给定问题的编码 |
| RD-Agent | 不安装；只借鉴阶段分离、反馈分类、trace 和选择性修复 |

只有实验 B 通过后，才允许讨论：

1. 第三个同类任务是否仍能零人工编码完成；
2. 是否将固定提示和验收包装成 CLI；
3. 是否让 `qsearch` 生成候选 task packet；
4. 是否用 RD-Agent/Co-STEER 做隔离基准对照。

## 12. 最终价值判断

本方案的价值判断非常简单：

- **PASS**：第二个实验在冻结协议下端到端完成，0 行人工代码，最多 3 次修复，90 分钟内通过独立
  验收。说明 Agent 已经能承担这一类研究的完整编码任务。
- **PARTIAL**：代码和证据正确，但仍需人工修代码或修改协议。保留 runner 与双轨任务包，不扩建
  Agent 自动化。
- **FAIL**：Agent 通过改题、改测试或改口径完成，或者无法重放。说明当前缺的是领域约束和 oracle，
  不应引入搜索、知识库或更多 Agent。

赚钱与否不会改变这个判定。只有先证明“相同语义可以被可靠地自动实现”，以后自动发现更多规律、
把知识变成基础设施才有可信基础。
