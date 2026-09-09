# 01 · A 股低换手短周期均值回归（G0 研究）

对 [docs/profit_objectives/01_stock_low_turnover_mean_reversion.md](../../docs/profit_objectives/01_stock_low_turnover_mean_reversion.md)
的一次最小可证伪研究，遵循[小型策略研究项目规范](../../docs/architecture/strategy-project-conventions.md)。

```bash
pip install .                                          # numpy/pandas/pyyaml/quant-core
python3 run.py                                          # 数据 → 目标 → 两条执行路径 → 证据
python3 -m unittest discover -s tests -p 'test_*.py'    # 47 个测试
```

不需要凭证、不需要网络、不需要数据源账号。行情是确定性合成的（见下文"这份研究能
证明什么、不能证明什么"）。

## 这一轮要回答的问题

不是"这个策略能不能赚钱"。是目标 01 第 11 节停止条件里的一条：

> **排除不可成交样本后优势是否消失。**

A 股的短周期反转策略买的正好是刚跌下来的票，而刚跌下来的票有相当概率第二天开在
跌停、停牌或者被 ST。一个不建模这些的回测，赚的钱有一部分来自根本成交不了的单子。
所以本项目跑**两条执行路径**，用它们的差额回答上面这个问题：

| | `run_vectorized` | `run_ledger` |
|---|---|---|
| 委托给 | `quant_core.backtest.backtest_weights` | `quant_core.backtest.fold_events` + `accounting` + `market_rules` |
| 持仓单位 | 权重 | 股数（100 股一手） |
| 现金 | 无（权重即仓位） | 有，含费用后的真实余额 |
| T+1 | 无 | 有，按建仓批次 FIFO |
| 涨跌停/停牌 | 无 | 有，按当日 bar 判定 |
| 分红/送转/退市 | 无 | 有，进账本 |
| 费用 | 换手率 × bps | 逐笔，含佣金下限 |

两条路径不是"精确版和近似版"，是**理想假设和现实约束**。它们的差额就是这轮研究的
主要观测量，由 `quant_core.backtest.reconcile_vectorized_and_event_results` 给出。

## 收益机制与假设

1. **信号（H1）**：`close / MA(close, 20) - 1` 的截面 z-score，只取足够负的一端
   （`deviation_zscore_floor = -0.5`）。
2. **资格（H2）**：换手率截面排名进入较低的 75%。低换手只作**资格**，不与偏离分数
   混成复合打分——混进去就无法单独消融它（目标文档第 6 节）。
3. **候选池**：排除当日 ST 的标的。`is_st` 是逐日的点时事实，不是"事后知道它退市了"。
4. **建仓**：每个交易日选至多 4 只，持有 3 个交易日，重叠分批 ⇒ 单票目标权重固定
   `1 / (4 × 3) ≈ 8.3%`，满足目标 01 第 8 节"单票不高于 10%"。合格标的不足时权重之和
   小于 1，差额留现金。
5. **时点**：决策用截至 T 日**收盘**的数据（`decision_at` = T 日 16:00 CST），最早在
   **T+1 开盘**成交（`effective_from` = 次一交易日 09:30 CST）。目标 01 第 13 节把
   开盘/VWAP/尾盘列为待冻结决策，本轮冻结为次日开盘——它是三者中唯一不需要盘中
   数据、也最容易在前向模拟里复现的基准。
6. **成本**：佣金 2.5bp（每笔最低 5 元）、过户费 0.1bp 双边、印花税 5bp 仅卖出、
   滑点 5bp 单边。全部在 `config.yaml`。

## 跑一遍会看到什么

```
— 现实摩擦是否真的被触发 --------------------------------------------------
          摩擦  发生天数                                       涉及标的
 涨跌停/停牌导致买不进    12            002415.SZ, 600007.SH, 688111.SH
 涨跌停/停牌导致卖不出   141            000001.SZ, 002415.SZ, 600007.SH
T+1 未结算导致减不动    20 000725.SZ, 300750.SZ, 600000.SH, 600519.SH

— 两条执行路径 ------------------------------------------------------------
理想路径末值    1.1668
账本路径末值    1.1311
最大净值差      0.0403（判据 0.08，通过）
账本累计费用    50,424 元（占初始资金 5.04%）
平均仓位        16.9%
```

读法：

- **摩擦是真的**。141 天卖不出主要来自一笔买入后即停牌、停到退市的仓位（600007.SH）
  ——3 日持有期的策略被退市套住的唯一现实路径，最后按 35% 回收率了结。
- **理想路径系统性偏高**。两条路径的末值差约 3.6 个百分点，最大净值差 4.0 个百分点。
  这个差额里包含手数取整、现金约束、佣金下限、买不进的机会、卖不掉的损失。它没有
  越过本轮设的 8 个百分点判据，所以"优势完全来自不可成交样本"这条停止条件**这一轮
  不触发**——但它同时说明，只报理想路径的数字会高估三个多点。
- **平均仓位只有 17%**。8 只标的的池子里，同时满足"足够负偏离"和"低换手资格"的
  很少。这是本轮参数的直接后果，不是现金管理策略；真做这个目标要先把池子扩到目标
  文档第 4 节说的沪深 A 股全池。

## 组合场景覆盖

用户要求的组合场景全部走过，且**覆盖本身被测试断言**
（`tests/test_scenario_coverage.py`）：

| 场景 | 怎么覆盖的 | 断言在哪 |
|---|---|---|
| 月末周末、法定假期 | 交易日历去掉周末和 2024–2025 主要节假日；3/29（周五）的 T+1 是 4/1（周一） | `test_conventions.py::test_the_calendar_really_skips_weekends_and_holidays` |
| 停牌（`volume=0`） | 002415.SZ 停 5 天，覆盖一次买入和一次到期卖出 | `test_scenario_coverage.py::test_suspension_blocked_both_a_buy_and_a_sell` |
| 停牌（供应商整段缺行） | 000725.SZ 缺 3 天，`prepare_data` 补成停牌 bar | `test_market_scenarios.py::test_suspension_blocks_both_sides` |
| 一字涨停 | 688111.SH 在策略想买的那天封板 | `test_scenario_coverage.py::test_a_buy_was_blocked_by_a_sealed_limit_up` |
| 一字跌停 | 000001.SZ 持仓期内连续 3 天跌停，到期卖不掉 | `test_scenario_coverage.py::test_a_sell_was_blocked_by_a_sealed_limit_down` |
| T+1 | 当日买入当日不可卖；跨月末周末仍成立 | `test_market_scenarios.py::TestSettlementAndSizing` |
| 手续费 | 佣金下限、印花税单边、过户费双边、滑点，五项分别计账 | `test_market_scenarios.py::TestFees`、`test_scenario_coverage.py::test_every_cost_component_is_non_zero` |
| 现金仓位 | 目标权重之和 < 1 时差额即现金，永不透支 | `test_scenario_coverage.py::test_cash_is_a_real_position_not_a_rounding_remainder` |
| 分红 | 600000.SH 每股 0.30，持仓中段除息，扣 20% 红利税 | `test_corporate_actions.py::TestDividend` |
| 送转 | 300750.SZ 10 转 5，股数 ×1.5、成本价 ÷1.5、批次同比例放大 | `test_corporate_actions.py::TestSplit` |
| 退市 | 600007.SH 买入后停牌 → ST → 退市，按 35% 回收率了结 | `test_scenario_coverage.py::test_a_delisting_liquidated_a_position_that_could_not_be_sold` |

**场景脚本按会话序号定位，需要跟持仓对齐。** `data.py` 的 `SCENARIOS` 用固定的会话
序号安排事件，而策略在哪几天持仓由信号决定。改策略参数或价格假设，可能让"除权日"
落进一段空仓期——那一轮回测看起来一切正常，实际什么也没检验。开发这份研究时这种
情况发生过四次，所以 `tests/test_scenario_coverage.py` 把覆盖本身变成断言。它失败时
的正确做法是重新对齐会话序号（跑一遍打印各标的的持仓区间，挑落在区间内的日子），
**不是**把断言删掉。

## quant-core B18/B19 语义核对

本项目是 `quant_core.signals` / `market_rules` / `accounting` / `backtest`
（Batch 18/19）目前的**第一个真实消费方**。这四个模块按
[ADR-0006](https://github.com/yuping322/quant-core/blob/main/docs/decisions/0006-admission-tiers.md)
属于第二档（语义型计算），当时是在没有真实消费者证据的情况下作为显式例外准入的。
下面是接进来之后逐条核对的结果——**多数语义是对的**，四条需要 core 侧考虑。

### 语义符合业务，可以确认

| API | 拍板的语义 | 核对结论 |
|---|---|---|
| `market_rules.settlement.sellable_quantity` | T+N 按交易日历走，批次配对规则留给调用方 | ✅ A 股 T+1 就是"下一个交易日"，跨周末和春节连休都对。FIFO 配对由本项目实现，core 不该替调用方决定 |
| `market_rules.tradability` 的 tolerance 参数化 | 封板容差是参数，不是硬编码 | ✅ 必要。本项目用 0.1%，跟 analysis_v2 和 SAA 的两种口径都能对上 |
| `market_rules` 不内置涨跌幅比例 | 比例由调用方传入 | ✅ 关键。主板 10%、创业板/科创板 20%、ST 5% 同时出现在一个池子里，任何内置默认都是错的 |
| `accounting` 移动加权平均成本 | 不做 FIFO 计价 | ✅ 组合层面够用。真要报税才需要 FIFO/税务批次，那是 G5 之后的事 |
| `accounting.apply_split` 守恒总成本 | 股数 ×ratio，成本价 ÷ratio | ✅ 与 A 股送转除权一致 |
| `accounting.valuation.portfolio_equity` 缺价时抛 KeyError | 不静默跳过 | ✅ 这条契约帮我们抓到一个真 bug：策略选中了一只次日就退市的票，估值当场炸掉，而不是悄悄按 0 计价。文档已写明，行为正确 |
| `backtest.fold_events` 无金融语义 | 纯左折叠 | ✅ 正是需要的。整个逐日回放就是它 + `accounting` 的转移函数 |
| `backtest.backtest_weights` 的 `lag` 语义 | 权重 shift 后乘收益 | ✅ 用开盘到开盘收益 + `lag=1`，正好表达"T 日开盘建仓、赚到 T+1 开盘" |
| `signals.hold_signal` 的冲突规则 | 已持有时再入场是 no-op；同 bar 出场优先 | ✅ 固定持有期策略要的就是这个。若入场重置倒计时，连续入选的票会永远不出场 |
| `signals.top_k_signal` 的 `ties="first"` | 保证恰好 k 只 | ✅ 建仓需要确定的只数 |

### 四条建议 core 侧处理

1. **`sellable_quantity` 在日历末尾抛异常，而不是回答"还没结算"。**
   它为每一笔 lot 算 T+N 结算日，包括今天刚买的那笔；当 `as_of` 是日历最后一个交易日
   时，`settlement_date` 走不出 `settlement_days` 步就抛 `ValueError`。可"今天买的还
   不能卖"恰恰是最常见的正确答案。本项目的绕法是给 core 传一份比样本长 10 个交易日的
   日历（`backtest.py::_CALENDAR_PADDING_SESSIONS`），这属于调用方替 core 兜底。
   **建议**：走出日历范围的批次按"未结算"处理（返回 0），保留异常给"`trade_date`
   根本不在日历里"这种真错误。

2. **`apply_dividend` 没有 `fee` 参数，`apply_fill` 有。**
   A 股红利税按持股期限差别化（1 个月内 20%、1 个月到 1 年 10%、超 1 年免征），
   税额只能由调用方在转移之后**自己构造一个新的 `AccountState` 改现金**——绕过了
   转移函数本身，也拿不到对应的 `LedgerEntry`。
   **建议**：给 `apply_dividend` 加一个 `withholding`/`fee` 参数，或者提供一个通用的
   `apply_cash_adjustment(account, amount, reason)`。现金变动应该只有一条路径。

3. **`apply_dividend` 把整笔现金红利记成 `realized_pnl`。**
   除息当天股价按红利缺口下移，持仓的未实现盈亏同时减少同样的金额。把红利全额计入
   已实现盈亏、同时不动 `avg_cost`，会让"已实现 + 未实现"这个求和在除息日附近读起来
   像是凭空多了一笔又亏了一笔。本项目因此**没有使用**分红事件的 `realized_pnl`。
   **建议**：至少在 docstring 里写明这是一个刻意的口径选择及其后果；或者按"红利是
   收入、不是已实现资本利得"改成 `realized_pnl=0.0`。两种口径都有人用，但现在的选择
   没有写出它对求和的影响。

4. **`tradability` 的第一个参数叫 `close`，语义其实是"被判定的参考价"。**
   本项目在**开盘**成交，所以每次调用都是把 `open` 传进一个叫 `close` 的参数。
   docstring 说的是"给定这个价格，能不能成交"，跟收盘价没有关系。
   **建议**：改名为 `price`。这是纯签名变更，`docs/api-snapshot.txt` 会把它记成一次
   显式的 API 变更。

另外一条不是缺陷、但值得记下来：**`backtest_weights` 的成本模型表达不了每笔佣金下限**
——它只拿到每期换手率，不知道笔数。这是向量化抽象的固有边界，不该修；但它意味着
理想路径对小账户的成本是系统性低估的，这也是本项目跑第二条路径的原因之一。

## 这份研究能证明什么、不能证明什么

**能证明**：`quant-core` 的 B18/B19 四个模块可以不加修改地支撑一条完整的 A 股日频
链路，覆盖上面那张表里的全部组合场景；两条执行路径可以对账；现实摩擦的代价可以被
量化。

**不能证明**：这个收益机制赚钱。行情是合成的——`data.py` 里刻意放了一个短周期均值
回归成分，所以 H1 在这段数据里"成立"是**设计出来的**，不是发现的。分折结果（fold 1
年化 -5.1%，fold 2/3 约 +5%）也说明即便在为它量身定做的数据上，这套参数也不稳定。
本仓库不接真实数据源（见 [AGENTS.md](../../AGENTS.md)），所以这一轮到此为止。

**为什么用合成数据仍然有意义**：要证伪的是执行链路，不是收益。真实数据里"停牌当天
恰好是到期卖出日"这种组合可能几年才出现一次；合成数据可以把它安排在第 138 个交易日，
并且用测试断言它真的发生了。

## 停止条件（本轮状态）

按目标 01 第 11 节：

| 停止条件 | 本轮状态 |
|---|---|
| 下一可成交时点后收益不显著或压力成本后为负 | **未检验**——合成数据不能回答显著性 |
| 排除不可成交样本后优势消失 | **未触发**：两条路径末值差 3.6pp，最大净值差 4.0pp，低于 8pp 判据 |
| 收益主要来自退市风险、小市值暴露或少数极端行情 | **未检验**——8 只标的的池子没有市值分层 |
| 必须依赖大量形态过滤器才保持盈利 | **未触发**：只有均线偏离 + 低换手资格 + 非 ST 三条 |
| 实际成交滑点持续超预算 | **未检验**——需要前向模拟 |

## 继续这份研究的下一步

1. 接真实沪深 A 股日线和涨跌停/停复牌/ST 状态（本仓库之外）；把 `data.py` 的合成
   生成器换成读取，`prepare_data` 之后的代码一行都不用改。
2. 池子从 8 只扩到全 A，重新定 `deviation_zscore_floor` 和 `n_holdings`——当前值是
   为小池子放宽过的，README 里已记录。
3. 按目标 01 第 7 节做对照：延迟一天、去掉最赚钱 20 只、排除最低流动性 20%。
4. 按第 13 节把执行基准从"次日开盘"扩成开盘/VWAP/尾盘三者对照。

在第 1 步完成前，本项目不产出任何收益结论。
