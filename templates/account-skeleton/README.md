# 账户骨架

一个端到端、可运行的最小业务仓库。**复制它，不要 import 它。**

```bash
pip install -e .                                          # 装 numpy/pandas/quant-core
python3 run_backtest.py                                  # 跑完整回测
python3 -m unittest discover -s tests -p 'test_*.py'     # 跑测试
```

不需要凭证、不需要网络、不需要数据源账号。依赖只有 numpy、pandas 和
[quant-core](https://github.com/yuping322/quant-core)——没有它们，
`signal.py` 里调用的 `quant_core.indicators.trend.momentum` 和
`quant_core.factors.cross_section.cross_rank` 无从谈起。

## 1. 它是什么

一份**形状**参考：目录怎么分、数据怎么流、账本长什么样、报告输出什么字段、
每天怎么串起来。九个文件、约 500 行，一小时能读完。

```text
account/
├── config.py    成本与制度参数（所有会变的数值集中在这里）
├── data.py      取数 + PIT 存储 + known_at 截断
├── signal.py    信号（玩具，复制后整个替换）——动量计算调用
│                quant_core.indicators，截面排名调用 quant_core.factors
├── target.py    目标权重（想持有什么）
├── execute.py   可成交性 + 成本 + 成交（能不能买到、花多少）
├── ledger.py    账本（Decimal、不可变、守恒检查）——不调用 quant-core，
│                账本是语义型，见仓库约定第 2 节
├── report.py    AccountReport（交给平台的唯一接口）
└── daily.py     每日流程 + fail-closed
run_backtest.py  串起来跑一遍；绩效统计（年化/Sharpe/回撤/Calmar）
                 调用 quant_core.evaluation
tests/           守恒测试 + 未来函数测试 + quant-core 调用测试
```

## 2. 它不是什么

- **不是框架。** 没有基类、没有插件、没有注册表、没有配置系统。
- **不是 alpha。** `signal.py` 是 20 日动量，教科书例子，复制后请整个替换——
  但动量本身怎么算、截面怎么排名，交给 quant-core，不要跟着重写。
- **不是完整实现。** `report.py` 只填了 `AccountReport` 的必填子集，
  `exposures` 等字段按[组合发布文档](../../docs/architecture/portfolio-coordination.md)自行补齐。
- **不接真实数据源。** 用确定性合成数据。样例一旦依赖真实数据源就会腐烂
  （token 过期、字段改名、接口下线），而样例的价值在形状不在内容。
- **不重新实现 quant-core 已有的确定型计算。** 时序动量、截面排名、
  年化收益、Sharpe、最大回撤、Calmar 全部来自 `quant_core`。骨架自己
  只写业务判断（样本够不够格、选前几名、什么算封板）。

## 3. 跑一遍会看到什么

```text
sessions          129  (blocked 21)
fills             320
fees              20463.36
realized pnl      32875.41
NAV               1048420.64  (+4.84%)
annualized return +9.76%  (geometric)
sharpe            0.52  (geometric)
max drawdown      -13.15%
calmar            0.74
```

**这个结果本身就是骨架要教的第一件事**：换一版选股规则（原始动量排序改成
截面排名 + 中位数以上），结果从亏损变盈利，费用占比、回撤、Sharpe
全部随之变化。这正是回测最容易骗人的地方——同一份数据、同一个大方向的
信号，选股细节一变，绩效指标可以整体翻转。年化收益、Sharpe、最大回撤、
Calmar 这四个数字全部来自 `quant_core.evaluation`，不是骨架自己算的。

`blocked 21` 是 fail-closed 生效的次数——样本不足或当日无行情时不交易，
而不是"尽量做一点"。静默降级比停下来危险得多：它产生看起来正常的错误结果。

## 4. 复制后按顺序改这些

| 顺序 | 文件 | 改什么 |
|---|---|---|
| 1 | `account/config.py` | `account_id`、初始资金、真实费率、涨跌幅与结算规则 |
| 2 | `account/data.py` | 换成真实数据源；**`known_at` 填数据实际到达时间**，不是回填时间 |
| 3 | `account/signal.py` | **整个替换**成该账户的收益机制 |
| 4 | `account/target.py` | 目标构建规则（仓位上限、行业约束、现金防守） |
| 5 | `account/execute.py` | 补该市场的判据（ST、退市、新股、融券可得性） |
| 6 | `account/report.py` | 补 `exposures`、`capacity_cny`、`stress_loss_cny` |
| 7 | `tests/` | **保留这三个测试**（守恒、未来函数、quant-core 调用），按新数据源调整夹具 |
| 8 | 新建 `docs/charter.md` | 冻结目标章程，见[共同框架](../../docs/profit_objectives/00_common_framework.md)第 2 节 |

`ledger.py` 一般**不用改**——现金勾稽和 T+N 跟策略无关。要改的话，
先想清楚为什么这个账户的账和别人不一样。

## 5. 六条约定落在哪

对应[跨仓库共同约定](../../docs/architecture/repo-conventions.md)：

| 约定 | 代码里的位置 |
|---|---|
| 1 时间戳五个名字 | `data.py:Bar.known_at`，测试 `test_every_bar_has_known_at_after_trade_date` |
| 2 只读 `known_at <= decision_at` | `data.py:visible_bars`，测试 `test_visible_bars_excludes_same_day_close` |
| 3 钱用 `Decimal` 并量化 | `ledger.py:quantize`，全部金额字段 |
| 4 账本独立 | `ledger.py:Ledger` 不含其他账户，`report.py` 是唯一对外接口 |
| 5 成本假设集中 | `config.py:Costs`，`execute.py` 只读不写死 |
| 6 复制时标注来源 | 见下一节 |

`visible_bars` 是整个骨架最重要的一个函数。**所有下游计算都必须从它取数据**，
绕过它就等于打开了未来函数，而且回测不会报错。

## 6. 复制之后就断开

这份骨架**不承诺与已复制的仓库保持同步**。

- 复制过去的文件顶部注明来源（约定 6），例如
  `# 抄自 investment-platform/templates/account-skeleton/account/ledger.py @ <commit>`；
- 骨架后续修订**不要求**已有仓库跟进；
- 骨架有 bug 时，改骨架，并按上面的来源注释去通知已复制的仓库——
  这正是约定 6 存在的理由；
- **不要**因为"三个仓库都复制了同一段代码"就把骨架改成可 import 的包。
  那一步就是框架化的起点。真要共享，走
  [quant-core 的分档准入](../../docs/architecture/quant-core-boundary.md)。

## 7. 边界

骨架**不覆盖**这些，真实仓库自己补：

- 券商下单与真实成交回报（这里全是模拟成交）；
- 对账（`unresolved_reconciliation_count` 恒为 0）；
- 每日调度、告警、值班、重跑（`daily.py` 只提供单日函数）；
- 归因分解；
- 数据质量检查与缺失修复。

补的时候仍然守一条：**这些都写在你自己的仓库里，不要抽出来共享**，
除非满足分档准入的条件。
