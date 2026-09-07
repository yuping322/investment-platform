# 小型策略研究项目规范

> 状态：Accepted v1.1
>
> 生效日期：2026-09-05
>
> 所有者：`investment-platform` 研究架构维护者
>
> 取代：2026-09-04 的未版本化 Accepted 规则
>
> 适用范围：`investment-platform/research/<objective>/` 下的 G0–G4 小型策略研究；股票和 ETF
> 日频研究可直接使用，其他资产按第 4.4 节补充契约
>
> 非适用范围：获准进入 G5 后的 paper/live 账户、券商接入和跨账户资本协调

## 1. 目的

本规范让不同小策略使用相同的投研语言和数据流，使项目容易阅读、比较和继续开发。它只指导
Agent 和开发者如何组织代码，不提供公共业务包，不要求继承基类，也不在运行时检查“是否符合
规范”。

默认目标是在最少代码中回答一个问题：某个明确的收益机制，在点时数据、现实执行和成本之后，
是否仍值得继续研究。

## 2. 默认数据流

```text
raw data
   -> prepare_data
   -> generate_targets
   -> run_backtest
   -> summarize
```

研究阶段的公共终点是目标权重和成本后结果，不是 Order、Fill 或账户账本。项目通过 G4 并由
平台批准进入 G5 时，才使用生产账户参考设计扩展订单、成交、账本、对账和每日运行。

## 3. 逻辑模块

| 模块 | 输入 | 输出 | 唯一职责 |
|---|---|---|---|
| `data` | 文件、查询结果或已有 DataFrame | `PreparedData` | 读取、字段统一、单位转换、股票池和 PIT 截断 |
| `strategy` | `PreparedData`、冻结参数 | `TargetWeights` | 将当前可见事实变成完整目标权重 |
| `backtest` | `TargetWeights`、价格、执行与成本假设 | `BacktestResult` | 应用成交时点，计算换手、成本、收益和净值 |
| `report` | `BacktestResult` | 表格或 Markdown 结论 | 展示证据、反例和继续/停止决定 |
| `run` | 配置和路径 | 无新增业务对象 | 按上述顺序调用模块 |

这些是逻辑职责，不要求一项职责对应一个包、类或文件。小型研究可以合并 `backtest` 与
`report`；只有出现独立变化原因时才拆分。

依赖方向保持单向：

```text
run -> data
run -> strategy -> quant-core
run -> backtest -> quant-core
run -> report
```

`data` 不调用策略，`strategy` 不读取文件，`backtest` 不重新生成目标，`report` 不修改结果。

## 4. 研究接口

接口规范描述可观察行为，不要求共享 Python 类型。项目可以使用函数、简单 dataclass 或 pandas
对象，但不得为了形式一致创建抽象父类。

```python
prepared = prepare_data(raw_data, decisions=decision_schedule)
targets = generate_targets(prepared, parameters=parameters)
result = run_backtest(targets, prices=prepared, execution=execution)
summary = summarize(result)
```

### 4.1 PreparedData

股票日频研究的标准字段语义：

| 字段 | 含义 |
|---|---|
| `trade_date` | 市场交易日，不代替信息可用时间 |
| `instrument_id` | 带市场的稳定证券标识；供应商代码在 `data` 内转换 |
| `known_at` | 当前版本最早可以被策略合法使用的时间 |
| `open/high/low/close` | 明确复权口径的价格 |
| `volume`、`amount` | 明确单位的成交量与成交额 |

A 股与沪深 ETF 的 `instrument_id` 统一使用大写的 `六位代码.交易所`：上海 `.SH`、深圳 `.SZ`、
北京 `.BJ`，例如 `600000.SH`、`000001.SZ`。`.XSHG`、`.XSHE`、`sh600000` 或供应商原始代码只在
`data` 边界出现，进入 `PreparedData` 前完成转换。

其他字段由策略决定。价格表的 `(trade_date, instrument_id)` 必须唯一。使用财务、公告或其他会
修订的数据时，`prepare_data` 应直接产出 `(decision_at, instrument_id)` 唯一的决策面板，并保证
形成该行的所有原始版本都满足 `known_at <= decision_at`；禁止用回测结束时的一个总 cutoff 过滤
整段历史。所有瞬时时间戳使用带时区的 `Asia/Shanghai` 时间。主键、单位、时间和 PIT 处理都在
`prepare_data` 完成；下游不再重复判断同一条记录是否可见。

### 4.2 TargetWeights

最小字段：

| 字段 | 含义 |
|---|---|
| `decision_at` | 目标正式产生时间 |
| `effective_from` | 目标最早可以成交的时间 |
| `instrument_id` | 稳定证券标识 |
| `target_weight` | 占组合净值的目标比例，小数形式 |

`(decision_at, instrument_id)` 必须唯一。每个决策时点输出完整目标，而不是只有新增标的。允许
现金时，目标权重之和可以小于 1；是否允许
做空、杠杆和缺失标的必须在项目 README 中写清。

如果信号分数本身是研究对象，可以由 `strategy` 同时返回一张诊断表；回测只能读取目标权重，
不得依据诊断列再次选股。

### 4.3 BacktestResult

逐期结果至少包含：

```text
trade_date, gross_return, turnover, cost, net_return, nav
```

同时必须保留能够重建上述结果的最小审计表：每个决策时点的完整目标权重、使用的收益区间、
成交基准、不可成交处理，以及佣金、税费、价差/滑点和冲击成本分项。摘要必须记录基准收益、
样本切分、数据版本、配置 hash、代码 commit、实验次数和参数空间。研究阶段可以不用 Order/Fill
对象，但不能只保存汇总净值。

执行价、信号到成交的时间差、手续费、税费和滑点在 `config.yaml` 中明确。禁止用当日收盘信息
产生信号并假设同一收盘价足额成交，除非研究对象就是有可证明执行条件的收盘撮合。

### 4.4 非股票资产补充契约

非股票研究仍使用同一条线性数据流，但在项目 README 和结果中增加下列最小字段：

- 期货：真实合约、乘数、保证金、结算、换月、夜盘归属和逐日盯市；
- 可转债：转股价与条款版本、余额、强赎/回售/下修状态；
- 基金：产品类型、净值/IOPV 可得时间、申赎状态、份额和资金到账；
- 日内：时区、bar/盘口时间边界、价差、参与率和端到端延迟；
- A/H：权益映射、FX、税费、双市场日历和历史可卖空资格；
- 期权：合约调整、乘数、Greeks 重算输入、保证金、行权/交割和多腿失败路径。

其中任何一项需要真实订单、持续状态或账户级保证金才能验证时，G0–G4 只完成数据与离线证伪；
通过 G4 后另写资产特定生产设计，不把 CNY 现金股票/ETF 参考设计假装成通用实现。

## 5. 判断只做一次

避免层层业务判断的规则：

- 数据是否可见、字段是否可用：在 `data` 判断一次。
- 某只股票是否应该持有：在 `strategy` 判断一次。
- 某个目标如何映射到收益：在 `backtest` 判断一次。
- 结果是否通过本轮证伪：在 `report` 或研究结论中判断一次。
- 同一个条件不得同时出现在 data filter、signal gate、portfolio guard 和 runner fallback 中。
- 边界失败直接停止本轮研究；不把错误转换成空表、零权重后继续。

配置保存参数，不保存流程。不要用多组布尔开关拼出多个策略，也不要让 `run.py` 根据配置选择
不同实现。

## 6. 小代码原则

- 一个项目只有一个主入口和一个主策略。
- 函数能解决的问题不创建类。
- 一个实现不创建 Protocol、Factory、Registry 或插件接口。
- 不创建只转发参数或改名的 Service、Manager、Engine、Adapter。
- 不为每个 DataFrame 建立包装对象；只有轴、单位或不变量容易误用时才引入值对象。
- 少量项目内重复优于提前建设共享业务层。
- 直接调用 `quant-core` 函数，不复制算法，也不包一层同名函数。
- 文档中的阶段和名词不是待创建的类清单。

## 7. 使用 quant-core

`quant-core` 当前可直接使用的是其公开导入面，例如 `quant_core.indicators`、
`quant_core.factors` 和 `quant_core.evaluation` 中已经导出的纯函数。它的 README 还列有未来候选
领域；候选模块名不等于可调用 API，写研究代码前应以当前 `__init__.py` 导出为准。

调用时传入带索引的 Series/DataFrame 和显式关键字参数，保留返回索引，不改写输入。研究项目
负责把长表按需要转换成 core 函数要求的序列或面板；不创建本地同名 wrapper，也不要求 core
理解 `instrument_id`、数据源或策略身份。

## 8. 项目最小内容

```text
research/<objective>/
├── README.md
├── config.yaml
├── data.py
├── strategy.py
├── backtest.py
├── run.py
└── tests/
```

`README.md` 至少写明收益机制、数据范围、决策/成交时点、成本、样本切分、本轮参数和停止条件。
项目可以合并文件，但不应新增与当前问题无关的基础设施。

测试优先覆盖：

1. 增加未来数据不改变历史目标；
2. `effective_from` 不早于 `decision_at`，且符合项目声明的成交延迟；
3. 零成本时净收益等于毛收益；
4. 相同输入与参数得到相同输出；
5. 一个小型手算样本得到预期目标和收益。

## 9. 升级为账户的条件

普通研究项目不实现订单、成交、持仓 lot、Decimal 账本、对账、调度和生命周期状态。只有通过
G4、获准进入 G5 并需要连续前向模拟时，才依据
[生产账户参考设计](trading-account-framework-design.md)建立这些能力。

升级时允许在原研究目录之外建立独立账户项目，不要求把研究代码原样扩成生产框架。应优先冻结
策略的 `generate_targets` 行为，再用窄适配连接生产数据和执行。

## 10. Agent 开发检查

开始写代码前只确认四件事：

1. 这次要证伪的单一假设是什么；
2. 哪些数据在决策时真实可见；
3. 策略输出的完整目标权重是什么；
4. 用什么成交时点和成本评价。

完成前再检查：是否新增了没有当前消费者的抽象，是否在多处重复同一个业务判断，是否提前实现
了生产账户能力。若有，先删除或合并，再交付。
