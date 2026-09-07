# 06 · ETF 趋势与现金防守（G0 研究）

## 这是什么

对 [docs/profit_objectives/06_etf_trend_defense.md](../../docs/profit_objectives/06_etf_trend_defense.md)
的一次最小可证伪研究，遵循
[小型策略研究项目规范](../../docs/architecture/strategy-project-conventions.md)。
定位是 **验证基础设施**：quant-core 的确定型函数（动量、截面排名、等权分配、
换手成本、walk-forward 分段、绩效统计）能不能不做修改，直接支撑一个跟
`templates/account-skeleton` 完全不同的收益机制（跨资产相对强度 + 绝对趋势
过滤 + 现金防守）——不是要证明这个策略能赚钱。

```bash
pip install .                                      # 装 numpy/pandas/pyyaml/quant-core
python3 run.py                                      # 跑一遍：数据→目标→回测→分折结论
python3 -m unittest discover -s tests -p 'test_*.py'  # 跑测试
```

不需要凭证、不需要网络、不需要数据源账号——依赖只有 numpy、pandas、pyyaml 和
[quant-core](https://github.com/yuping322/quant-core)。数据是确定性合成的
（见 `data.py`），不接真实数据源。

## 收益机制

固定一个 5 只合成 ETF 的小池子（2 只权益、2 只债券、1 只黄金，见
`config.yaml`），每 5 个交易日决策一次：

1. 算每只标的近 `lookback_sessions` 日的动量（`quant_core.indicators.trend.momentum`）。
2. **绝对趋势过滤**：动量必须严格为正才算"在涨"，不及格的直接出局（H1）。
3. 幸存者做**截面相对强度排名**（`quant_core.factors.cross_section.cross_rank`），
   取排名最高的 `top_n` 个等权持有（`quant_core.portfolio.equal_weight`，H2）。
4. 全部标的都没通过第 2 步时，本次目标为空——不持有任何风险资产，落到
   现金。这不是一个额外的分支，是"空目标"这个既有语义的自然结果。

理想化 MOC 假设：决策在盘前（09:00）用**前一交易日**收盘为止的数据算出，
当天（同一交易日）收盘价决定成交（`effective_from` 跟 `decision_at` 同一
交易日、更晚），成本从收盘时刻的净值里扣除。跟 `templates/account-skeleton`
最新版本的假设一致（见该目录 `account/daily.py` 顶部注释）。

## 决策/成交时点、成本

见 `config.yaml` 和 `strategy.py`/`backtest.py` 顶部说明；一句话版本：
决策用 T-1 收盘为止的数据，T 收盘成交，成本 = 固定费用（佣金+印花税）+
Almgren-Chriss 冲击（`quant_core.execution.cost.turnover_cost` 一次调用
给出整次调仓的 bps 成本，不在本项目里重新实现滑点或冲击公式）。

## 样本切分

用 `quant_core.evaluation.splitting.walk_forward_split` 把 2023-01-02 到
2026-06-30（约 900 个交易日）切成 3 折，每折只看自己的样本外窗口——一次
跑完全程报一个数会掩盖折间的不稳定性。

## 本轮参数（玩具值，未冻结）

`lookback_sessions=25`、`absolute_trend_threshold=0.0`、`top_n=1`、
`rebalance_every_sessions=5`。这些是这一轮验证基础设施用的最简参数，不是
调过的最优值；继续这份研究前请按
[06 号目标文档](../../docs/profit_objectives/06_etf_trend_defense.md)
第 13 节"待冻结决策"重新定，尤其是 `top_n=1` 且没有排名缓冲——见下面
"跑一遍会看到什么"里 fold 2 的解释。

## 跑一遍会看到什么

```text
决策次数：183（每 5 个交易日一次）
实际发生换手的次数：71（差值 112 是目标权重跟前一次决策完全相同）

fold 0  test=2023-10-26..2024-02-29  annualized return +109.18%  sharpe 5.51  max_dd -11.30%
fold 1  test=2024-12-25..2025-04-30  annualized return +24.40%   sharpe 2.20  max_dd -2.46%
fold 2  test=2026-02-24..2026-06-30  annualized return -40.57%   sharpe -2.92  max_dd -19.35%

最终净值：1035833.37（起始 1000000.00）
成本对净值的累计拖累：7.21%
```

合成数据的三段 regime（`data.py`：权益上涨 → 权益下跌/黄金对冲 → 走平）
用固定的交易日阈值切分（不是样本总长度的分数——早期版本用过分数切分，
被 `tests/test_no_lookahead.py` 逮到"延长样本会改变历史目标"的 bug，见
`data.py` 里 `_PHASE1_END_SESSION`/`_PHASE2_END_SESSION` 的说明），恰好跟
walk-forward 的三等分窗口对上，所以三折分别落在三种市场状态里，不是巧合。

**fold 2 的 -40.57% 不是 bug。** 走平段里动量信号在几只标的之间反复横跳
（`top_n=1`、没有排名缓冲、绝对趋势阈值只要求"严格为正"），每次换手都是
完整清仓再建仓，交易成本把收益啃掉一大截。`docs/profit_objectives/
06_etf_trend_defense.md` 的最小策略闭环第 5 步专门写了"排名缓冲减少来回
切换"——这一版故意没做那个缓冲，fold 2 如实展示了不做缓冲会撞上什么，
不是把参数调好看。继续这份研究，加缓冲/换手阈值是最值得做的下一步。

## 测试

覆盖 `strategy-project-conventions.md` 第 8 节的五条测试优先级（未来数据
不改变历史目标、执行时点延迟、零成本时净收益等于毛收益、确定性、手算样本），
外加一个端到端现金防守场景和一组 quant-core 委托检查（动量/截面排名/
等权/换手成本/walk-forward 分段必须是 quant-core 自己的函数对象，不是
本项目偷偷重写的同名实现）。

## 边界

- 不实现订单、成交、持仓 lot、Decimal 账本、对账、调度——那是生产账户
  （`templates/account-skeleton/`）的职责，只有通过 G4、获准进入 G5 才会
  按需建立，见 `AGENTS.md`。
- ADV/波动率只在决策当天已知的历史上计算，不看决策之后才发布的数据。
- 现金部分不计任何收益（06 号目标文档提到的"现金拖累"在这里体现为
  未投资部分权重乘以 0 收益，不是刻意假设现金一定亏钱）。
