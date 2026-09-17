# Review 板契约：跨项目统一口径

> 状态：Accepted v1.0
>
> 生效日期：2026-09-17
>
> 所有者：`investment-platform` 架构维护者
>
> 取代：无（首版）
>
> 适用范围：`templates/strategy-project/` 生成的项目的 `review`/`admission` 层；
  记录的是**模板已经实现**的口径，不是尚未落地的目标
>
> 非适用范围：`short-alpha-admission`、`etf-strategy-admission` 两个既有项目——它们各自的
  review 口径见自己仓库的文档，本文不追溯要求它们改动（见
  [策略准入框架（项目侧）](strategy-admission-framework.md)第 17 节的差距对照）

相关既有设计：

- [策略准入框架（项目侧）](strategy-admission-framework.md) — 本文补的是它第 5、7、10.2 节
  在**代码层面**如何落地，不重新定义门槛
- [`quant-core` 使用边界](quant-core-boundary.md) — 本文用到的全部计算都是它第一档已有 API，
  没有引入新的 core 能力请求
- [`quant-core` 能力准入矩阵](core-admission-matrix.md) — 未变动：`cumulative_nav`/Sharpe/最大
  回撤已经是十二个研究项目的现有消费者，本文没有新增能力

## 1. 背景

`short-alpha-admission` 与 `etf-strategy-admission` 各自独立发展出了一套 review board，字段名、
`evidence_status` 取值、年化口径、同亏日定义都不完全一致（详见两者各自仓库的 review 代码）。
两者都不是这次改动的对象——它们的证据链已经在跑，追溯统一没有必要也有风险。

真正值得统一的是**下一个从 `templates/strategy-project/` 生成的项目**：它还没有产生任何证据，
统一口径的成本几乎为零。本文记录模板现在实际实现的口径，新项目不需要重新发明。

## 2. `evidence_status`：六值，不是布尔

```text
ok                  证据完整，指标是真实计算结果
not_applicable      该检查对当前产品/策略不适用（须在配置里显式声明，不能由数据缺失推断）
data_missing        没有任何观测
insufficient_sample 有观测，但低于该板声明的最小样本量
blocked             上游数据/PIT/工程错误，这项检查本身不可信
proxy               用了近似或代理算法（如 DSR/PBO 的解析近似），不是权威实现
```

`{{core_package}}.review.status` 是唯一实现：`board_status(n_observations, *, minimum, blocked)`
把"多少样本才够"这个判断收在一处；`worst_status(statuses)` 按固定优先级聚合多个状态。**任何板的
`evidence_status` 列都必须通过这两个函数产生**，不得在板函数里各自写 if/else 现算。

“样本不足”与“样本缺失”是两种不同的失败，需要不同的补救（等更多数据 vs. 去发布一次 run）——
一个只能返回真/假的判定层没法区分这两种情况，也就没法区分"暂时没有证据"和"已确认没有证据"。

## 3. `metrics_version`：一个绩效口径入口

`{{core_package}}.review.boards.performance_summary` 是全项目唯一计算 Sharpe/年化收益/波动率/
Sortino/Calmar/最大回撤/胜率的地方，内部委托 `quant_core.evaluation.performance`，不重新实现
任何公式。约定：

- **几何年化 + ddof=1**（`sharpe_ratio(..., method="geometric")`、
  `annualized_volatility(..., ddof=1)`）——与 `calmar_ratio`、`max_drawdown` 共享同一条复合净值
  曲线，避免同一份收益序列里 Sharpe 用算术、Calmar 用几何这种口径分裂；
- 样本低于 `MINIMUM_OBSERVATIONS`（默认 20）时，每个比率是 `None`，不是 `0.0`——`0.0` 会被
  RuleSet 的成对阈值误判成"计算出的真实差值"而不是"证据不足"；
- `METRICS_VERSION` 是这份口径的身份（`<project_id>_review_metrics/1.0`）。改年化方法、改 ddof、
  改最小样本量，都必须升版本号，呼应策略准入框架 §8.1"指标口径变化改 `metrics_version`"。

`admission.metrics.compute_metrics`（准入评估用的买入持有窗口回测）委托同一个
`performance_summary`，不再各自调用 `quant_core.evaluation.performance` 并各自选择方法——
这是本文要解决的具体问题：同一个词（"Sharpe"）不能在 `admission` 和 `review` 两个命令里是
两个不同的数字。

## 4. Period 边界必须显式声明

`period_spec.boundary_convention` 此前只是一个被加载、从未被消费的字段。
`{{core_package}}.review.boards.label_period` 现在真正读它：当一个交易日同时落在两个相邻期间
（例如 research 结束当天与 validation 开始当天重合）时，`boundary_convention` 命名的那个期间
拥有这一天；如果它命名的期间根本不在候选匹配里，`label_period` 直接抛错，而不是隐式选一个。

`period_board` 固定为每个策略输出 research/validation/lockbox/forward 四行，即使某个期间目前
零观测——显式的 `data_missing` 行，而不是这个期间从表里消失。呼应策略准入框架 §5.2："缺证据是
Watch，不是默许通过"：一张只显示存在的行的表，没法区分"这个期间还没到"和"这个期间已到且没问题"。

## 5. 跨 run 仓位结转与 `target_weights`

`manifest.json` 新增 `target_weights`：`strategy_id@version` → 当日完整目标权重，独立于只记录
*变化*标的的 `fills`。下一次 `daily`/`paper` 运行读取最近一次已发布 `COMPLETE` run 的
`target_weights` 作为当日开盘前仓位，按前一交易日与当日收盘价做 mark-to-market
（`accounting.compute_daily_pnl`）。这修复了模板此前的已知限制："仓位不跨 run 结转，
`realized_pnl` 恒为 0"。

两个已发布 `COMPLETE` run 对同一前序交易日给出不同 `target_weights` 时，
`accounting.load_prior_position` 抛 `AmbiguousPriorPositionError`，不猜——与 `data/store.py`
对歧义 data release 的处理方式一致。

`review.load_daily_ledger` 只读这些已发布 run 的 `daily_pnl`（不重算），拼成跨 run 长表；
两个 run 对同一 `(strategy, trade_date)` 记录不同 `net_return` 时抛 `LedgerConflictError`，
不做"后写覆盖前写"的静默合并。

## 6. 本次刻意不建的板

`overlap_risk_board`、`combo_marginal_board`、`execution_board`、`etf_exposure_board` 一类板在
`short-alpha-admission`/`etf-strategy-admission` 都存在，但**没有进入这次的模板改动**：

- 当前 fixture 执行模拟没有部分成交、拒单或滑点分档，`execution_board` 的每一行都会是常量
  `fill_ratio=1.0`，没有真实信号可以驱动它；
- fixture 只有一个策略、一个资产池，没有多策略持仓重叠、行业/风格暴露分组的真实场景。

按 `quant-core` ADR-0004 同样的逻辑："示例 notebook 和尚未建立的未来账户不算真实消费者"——
在没有真实需要驱动它们之前写出这些板，只是把"两个项目各自发明一套重叠口径"换成了"模板提前
发明一套没人验证过的重叠口径"，并不能真正解决口径分裂问题。等第一个真正需要组合层面证据的
生成项目出现时，参照本文档第 2-3 节的模式（六值状态、单一口径入口、显式声明有分歧的参数）
补齐，而不是现在预建。

## 7. 代码位置

```text
templates/strategy-project/src/{{core_package}}/
├── review/
│   ├── status.py    evidence_status 六值 + board_status/worst_status
│   ├── boards.py    performance_summary + label_period + period/yearly/single_strategy 板
│   └── ledger.py    load_daily_ledger（只读已发布 run）
├── accounting/       compute_daily_pnl（mark-to-market）+ load_prior_position（仓位结转）
└── admission/
    └── metrics.py    委托 review.boards.performance_summary，不再自建口径
```

测试：`tests/contracts/test_review_status.py`、`test_review_boards.py`、`test_accounting.py`、
`tests/integration/test_review_ledger.py`，以及 `test_vertical_chain.py` 里的仓位结转端到端用例。

模板自身的验证状态（生成两个不同项目、pytest、ruff、CLI 全链路）见
[`templates/strategy-project/docs/operations/CURRENT_STATE.md`](../../templates/strategy-project/docs/operations/CURRENT_STATE.md)
Batch 7。
