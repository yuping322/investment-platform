# 账户骨架

一个可运行的历史账户形状样例。它不是当前生产契约，也不是普通研究项目入口；只有研究通过
G4、获平台批准进入 G5 后，才可选择性复制其结构，且不得 import 它。

```bash
python3.11 -m pip install -e .                            # 装 numpy/pandas/quant-core
python3.11 run_backtest.py                                # 按 walk-forward 分折跑回测
python3.11 -m unittest discover -s tests -p 'test_*.py'   # 跑测试
```

运行样例不需要凭证、市场网络或数据源账号；首次安装若本机没有 wheel/缓存，仍需从包源和 Git
取得依赖。依赖只有 numpy、pandas 和 [quant-core](https://github.com/yuping322/quant-core)——没有它们，
`signal.py` 里调用的 `quant_core.indicators.trend.momentum` /
`quant_core.factors.cross_section.cross_rank`，`target.py` 里调用的
`quant_core.portfolio.equal_weight`，`liquidity.py` 里调用的
`quant_core.timeseries.pit.trading_days_since_first_seen`，`execute.py`
里调用的 `quant_core.execution.cost.tiered_slippage` /
`almgren_chriss_impact`，`run_backtest.py` 里调用的
`quant_core.evaluation.splitting.walk_forward_split`，都无从谈起。

样例 `pyproject.toml` 的 `quant-core` 来源是浮动教学配置，不能直接用于生产。复制到独立账户后
必须改为审核过的 tag/commit，生成精确锁文件，并按生产账户参考设计记录环境 hash。

## 1. 它是什么

一份**形状**参考：目录怎么分、数据怎么流、账本长什么样、报告输出什么字段、
每天怎么串起来。十个文件、约 1050 行，一到两小时能读完。

```text
account/
├── config.py    成本与制度参数（所有会变的数值集中在这里）——含 ADV 分档表、
│                新股冷启动阈值、walk-forward 分段参数
├── data.py      取数 + PIT 存储 + known_at 截断
├── signal.py    信号（玩具，复制后整个替换）——动量计算调用
│                quant_core.indicators，截面排名调用 quant_core.factors
├── target.py    目标权重（想持有什么）——等权分配调用
│                quant_core.portfolio.equal_weight
├── liquidity.py ADV（分位+绝对值）、波动率、新股在市时长——喂给 execute.py
│                的成本模型和可交易性判据；分位排名调用
│                quant_core.factors.cross_section.cross_rank，在市时长
│                调用 quant_core.timeseries.pit.trading_days_since_first_seen
├── execute.py   可成交性 + 成本 + 成交（能不能买到、花多少）——滑点/冲击
│                成本调用 quant_core.execution.cost
├── ledger.py    账本（Decimal、不可变、守恒检查）——不调用 quant-core，
│                账本是语义型，见仓库约定第 2 节
├── report.py    AccountReport（交给平台的唯一接口）
└── daily.py     每日流程 + fail-closed
run_backtest.py  按 purged walk-forward 分折跑，逐折报 OOS 表现；分段调用
                 quant_core.evaluation.splitting，绩效统计（年化/Sharpe/
                 回撤/Calmar）调用 quant_core.evaluation
tests/           守恒测试 + 未来函数测试 + 两个 quant-core 调用测试
                 （signal 一个、execute+liquidity+target+分段一个）
```

## 2. 它不是什么

- **不是框架。** 没有基类、没有插件、没有注册表、没有配置系统。
- **不是 alpha。** `signal.py` 是 20 日动量，教科书例子，复制后请整个替换——
  但动量本身怎么算、截面怎么排名，交给 quant-core，不要跟着重写。
- **不是完整实现。** `report.py` 是非合规的教学子集，不得作为 `AccountReport` 发给平台；
  schema、策略版本、容量、压力、暴露、有效期、hash 和签名等完整字段以
  [组合发布文档](../../docs/architecture/portfolio-coordination.md)为准。
- **不接真实数据源。** 用确定性合成数据。样例一旦依赖真实数据源就会腐烂
  （token 过期、字段改名、接口下线），而样例的价值在形状不在内容。
- **不重新实现 quant-core 已有的确定型计算。** 时序动量、截面排名、
  等权分配、年化收益、Sharpe、最大回撤、Calmar、ADV 分档滑点查表、
  Almgren-Chriss 冲击成本公式、新股在市时长计数、walk-forward 分段边界，
  全部来自 `quant_core`。骨架自己只写业务判断（样本够不够格、选前几名、
  什么算封板、ADV 分档表长什么样、新股冷启动几天、分几折）。

## 3. 跑一遍会看到什么

```text
walk-forward: 3 折，n_windows=3（区间不够长的折已跳过）

fold 0  test=2026-02-10..2026-03-02 (15 sessions, blocked 0)
  NAV 1000000.00 (+0.00%)  fills 0  fees 0.00
  annualized return +0.00%  sharpe 0.00  max_dd 0.00%  calmar 0.00

fold 1  test=2026-04-10..2026-04-30 (15 sessions, blocked 0)
  NAV 1077041.36 (+7.70%)  fills 44  fees 7096.64
  annualized return +305.77%  sharpe 13.85  max_dd -1.34%  calmar 228.97

fold 2  test=2026-06-10..2026-06-30 (15 sessions, blocked 0)
  NAV 989024.10 (-1.10%)  fills 47  fees 28546.90
  annualized return -8.56%  sharpe -0.50  max_dd -4.66%  calmar -1.84

跨折稳定性：sharpe 均值 4.45 标准差 8.15  年化收益均值 +99.07% 标准差 179.06%
```

**这三折的数字差得离谱，这本身就是骨架现在要教的第一件事。** fold 1
到 fold 2，同一套 20 日动量规则，换一个 15 个交易日的样本外窗口，年化
收益从 +306% 摆到 -9%——不是策略在不同月份真的表现天差地别，是
**15 个交易日的窗口本身噪声就大到年化之后没有意义**。这正是 purged
walk-forward 存在的理由：一次跑完全程只会给你一个数字，掩盖掉这种窗口
到窗口的不稳定；分折之后，"跨折 Sharpe 标准差"这个数字本身就是风险
信号——标准差越大，说明这个策略的样本外表现越不可信，不管全期报告写的
年化数字有多好看。折的边界（train/test 怎么切）调用
`quant_core.evaluation.splitting.walk_forward_split`，不是骨架自己算的；
年化收益、Sharpe、最大回撤、Calmar 这四个数字调用
`quant_core.evaluation`，也不是骨架自己算的。

**fold 0 一笔都没成交，这是第二件要教的事。** `UNIVERSE` 里的 5 只合成
标的都是从数据集第 0 天就存在的（没有真实市场里参差不齐的上市时间），
而 `config.py::Rules.new_listing_cooldown_sessions = 60`（沿用
analysis_v2 的历史基准）意味着"距首次出现不满 60 个交易日不买"——fold 0
的样本外窗口落在第 28~42 个交易日，全程都在冷启动期内，于是全部 5 只
标的整折都买不进。**这不是 bug，是把一条真实的可交易性规则套在一个
"全体标的同一天上市"的玩具宇宙上，必然会撞出的结果**：真实仓库的历史
数据里，标的上市时间是分散的，冷启动只会挡掉少数刚上市的名字，不会
挡掉一整个时间段；这里刻意保留这个撞车，而不是调低冷启动阈值让 fold 0
好看——样例的价值在于诚实展示"规则 A + 数据形状 B"会撞出什么，不在于
每一折都有成交。真实仓库接入真实数据源之后，这条路径会正常工作。
"距首次出现过了几个交易日"由
`quant_core.timeseries.pit.trading_days_since_first_seen` 算，"冷启动
定多少天"是 `config.py::Rules` 的业务判断。

费用比旧版本（固定 5bp 滑点）明显更高——现在滑点按 ADV 截面分位分档
（`quant_core.execution.cost.tiered_slippage`），5 个合成标的的分位天然
粗糙（只有 0.2/0.4/0.6/0.8/1.0 五档），大多数标的落不进最低档，滑点
比旧的固定 5bp 高出一大截。换一个真实市场、几千个标的的分位会平滑得多；
这里刻意保留粗糙分档下的真实数字，而不是调整合成数据让它好看——样例的
价值在于诚实展示模型换了之后会发生什么，不在于报告数字好不好看。

`blocked 0` 是 fail-closed 生效的次数——样本不足或当日无行情时不交易，
而不是"尽量做一点"。静默降级比停下来危险得多：它产生看起来正常的错误
结果。留意它跟 fold 0"一笔都没成交"是两回事：`blocked` 只统计"当天连
信号都算不出来"，不统计"信号算出来了、但目标里的标的全部因为冷启动/
涨跌停/停牌而不可交易"——后者现在只能从 `fills 0` 反推，这是当前实现
的一个已知局限，真实仓库如果要精确区分这两种"没交易"，需要在
`plan_fills` 里把"目标非空但全部不可交易"也计为一种 blocked 原因。

## 4. 复制后按顺序改这些

| 顺序 | 文件 | 改什么 |
|---|---|---|
| 1 | `account/config.py` | `account_id`、初始资金、真实费率、涨跌幅与结算规则、ADV 分档表、新股冷启动天数、walk-forward 折数/窗口 |
| 2 | `account/data.py` | 换成真实数据源；**`known_at` 填数据实际到达时间**，不是回填时间 |
| 3 | `account/signal.py` | **整个替换**成该账户的收益机制 |
| 4 | `account/target.py` | 目标构建规则（仓位上限、行业约束、现金防守）；等权分配一般不用改 |
| 5 | `account/liquidity.py` | 一般不用大改；ADV/波动率窗口、冷启动阈值在 config 里调，公式本身来自 quant-core |
| 6 | `account/execute.py` | 补该市场的判据（ST、退市、融券可得性）——新股冷启动已经有了 |
| 7 | `account/report.py` | 用当前完整 `AccountReport` 契约替换教学子集，补容量、压力、暴露、有效期、hash 和签名 |
| 8 | `tests/` | **保留这四个测试**（守恒、未来函数、两个 quant-core 调用测试），按新数据源调整夹具 |
| 9 | 新建 `docs/charter.md` | 冻结目标章程，见[共同框架](../../docs/profit_objectives/00_common_framework.md)第 2 节 |

`ledger.py` 的**模式**应保留：显式状态转移、不可变旧状态和守恒检查。但复制后必须逐项确认
FIFO、T+N、费用归属、币种精度和公司行动是否适合该账户；这些是业务语义，不是所有现金账户
天然相同的标准答案。样例只演示 Fill，不足以形成生产账本；进入 G5 前还必须实现可重放的
`CashMovement` 与 `CorporateActionEvent`。

## 5. 基础约定落在哪

对应[跨仓库共同约定](../../docs/architecture/repo-conventions.md)：

| 约定 | 代码里的位置 |
|---|---|
| 1 市场事实五类时点 | `data.py:Bar.known_at`，测试 `test_every_bar_has_known_at_after_trade_date` |
| 2 只读 `known_at <= decision_at` | `data.py:visible_bars`，测试 `test_visible_bars_excludes_same_day_close` |
| 3 钱用 `Decimal` 并量化 | `ledger.py:quantize`，全部金额字段 |
| 4 账本独立 | `ledger.py:Ledger` 不含其他账户，`report.py` 是唯一对外接口 |
| 5 成本假设集中 | `config.py:Costs`（含 ADV 分档表），`execute.py`/`liquidity.py` 只读不写死 |
| 6 复制时标注来源 | 见下一节 |

骨架不进行跨账户文件交换，因此没有演示约定 7–10 的标识版本、schema 演进、规范 hash 和签名。
账户进入 G5 并生成 `AccountReport` 前必须补齐这些约定，不能把样例的缺省字段当作生产契约。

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
