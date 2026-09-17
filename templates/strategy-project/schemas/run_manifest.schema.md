# `manifest.json` — run_manifest/1.0

一次 `daily`/`paper` 运行发布的唯一权威清单，位于 `<runs_root>/<run_id>/manifest.json`。
写入方式是先 staging、再原子重命名；已发布的 run 不覆盖。

| 字段 | 类型 | 含义 |
|---|---|---|
| `run_id` | string | 运行标识；发布后不可变 |
| `command` | string | 产生这次运行的命令 |
| `trade_date` | string (ISO date) | 交易日 |
| `stages` | string[] | 实际完成的阶段，按固定顺序 |
| `status` | string | `COMPLETE`/`SKIPPED`/`BLOCKED` (`artifacts.RunStatus`; corrected here to match the actual closed enum -- this line previously listed `FAILED`/`DEGRADED`, which no code ever produced) |
| `config_sha256` | string | 解析后配置的 canonical 哈希 |
| `resolved_config` | object | 解析后的完整强类型配置 |
| `data_release_id` | string | 使用的数据发布身份（不使用 `latest`） |
| `data_release_sha256` | string | 数据发布内容哈希 |
| `strategy_local_status` | object | `strategy_id@version` → `READY`/`NO_SIGNAL`/`NO_REBALANCE`/`DATA_BLOCKED`/`FAILED` |
| `strategy_failure_reasons` | object | 失败策略的原因文本，仅诊断用 |
| `strategy_package_hashes` | object | `strategy_id@version` → 策略包源码哈希（不含字节码缓存） |
| `strategy_identities` | object | 每个策略的 `api_version`、`output_model`、发行包、card 与 data requirements 哈希 |
| `distributions` | object | core / extensions / `quant-core` 的**实际安装版本** |
| `fills` | object | 每个策略的模拟成交记录（仅记录*发生变化*的标的；未变权重不出现在这里，见 `target_weights`） |
| `daily_pnl` | object | `strategy_id@version` → `{trade_date, turnover, cost, market_return, realized_pnl, net_return, note}`。`net_return`/`market_return` 是**相对于名义本金的分数**（与 `quant_core.evaluation.performance` 的收益口径一致），不是绝对金额；`realized_pnl` 在本 fixture 账本中恒等于 `market_return`（没有独立的未实现台账） |
| `target_weights` | object | `strategy_id@version` → 当日完整目标权重（不论是否成交都记录）。下一次运行的仓位结转（`accounting.load_prior_position`）读取的是这个字段，不是 `fills` |

## 跨 run 仓位结转

每次 `daily`/`paper` 运行会读取该策略最近一次**已发布、`COMPLETE`** 的 run 的 `target_weights`，
把它当作当日开盘前的仓位，按当日与前一交易日收盘价做 mark-to-market（`accounting.compute_daily_pnl`）。
第一次运行没有可结转的仓位，`market_return` 恒为 0，只有成本拖累——这是正确答案，不是遗留限制。
若同一个 `before_trade_date` 之前存在两个 `COMPLETE` run 记录了不同的 `target_weights`，仓位结转会
拒绝猜测并抛出 `AmbiguousPriorPositionError`（呼应 `data/store.py` 对歧义 release 的处理方式）。

## 幂等键

发布时使用的幂等键由以下内容哈希得到，记录在 `<runs_root>/<run_id>/.idempotency.json`
（每个 run 目录旁的哨兵文件，而不是一个 runs_root 级别的中心索引——发布是逐个 run 目录原子化的，
一个共享索引文件会引入不必要的并发写入点）：

```text
trade_date + resolved_config_hash + data_release_identity + selected_strategy_package_hashes
```

同一 `run_id` 下幂等键不同即视为冲突（`RunConflictError`），原有内容不会被覆盖；幂等键相同则
命中原 run 并返回 `SKIPPED`，不会写第二份产物。

准入运行使用另一套身份（`freeze_id`），见 `<admission_root>/freeze_id=<id>/evaluation_freeze_record.json`。

## Review 板

`review` 命令只读取本文档描述的已发布 manifest，从未回调策略代码或重新取数
（`{{core_package}}.review`）。它把所有 `COMPLETE` run 的 `daily_pnl` 拼成一条跨 run 的长表
（`review.load_daily_ledger`），再用 `review.boards.performance_summary` 统一计算年化收益、
波动率、Sharpe、Sortino、Calmar 和最大回撤——年化口径固定为**几何 + ddof=1**
（`review.boards.METRICS_VERSION`），`admission.metrics.compute_metrics` 与 `review` 共用同一
口径入口，二者不会对同一个词给出两个不同的数字。样本量低于 `MINIMUM_OBSERVATIONS`（默认 20）
时每个比率返回 `None` 而不是 0.0，避免被规则误判为"计算出的真实差值"。
