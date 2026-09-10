# `manifest.json` — run_manifest/1.0

一次 `daily`/`paper` 运行发布的唯一权威清单，位于 `<runs_root>/<run_id>/manifest.json`。
写入方式是先 staging、再原子重命名；已发布的 run 不覆盖。

| 字段 | 类型 | 含义 |
|---|---|---|
| `run_id` | string | 运行标识；发布后不可变 |
| `command` | string | 产生这次运行的命令 |
| `trade_date` | string (ISO date) | 交易日 |
| `stages` | string[] | 实际完成的阶段，按固定顺序 |
| `status` | string | `COMPLETE`/`SKIPPED`/`FAILED`/`BLOCKED`/`DEGRADED` |
| `config_sha256` | string | 解析后配置的 canonical 哈希 |
| `resolved_config` | object | 解析后的完整强类型配置 |
| `data_release_id` | string | 使用的数据发布身份（不使用 `latest`） |
| `data_release_sha256` | string | 数据发布内容哈希 |
| `strategy_local_status` | object | `strategy_id@version` → `READY`/`NO_SIGNAL`/`NO_REBALANCE`/`DATA_BLOCKED`/`FAILED` |
| `strategy_failure_reasons` | object | 失败策略的原因文本，仅诊断用 |
| `strategy_package_hashes` | object | `strategy_id@version` → 策略包源码哈希（不含字节码缓存） |
| `strategy_identities` | object | 每个策略的 `api_version`、`output_model`、发行包、card 与 data requirements 哈希 |
| `distributions` | object | core / extensions / `quant-core` 的**实际安装版本** |
| `fills` | object | 每个策略的模拟成交记录 |
| `daily_pnl` | object | 每个策略的换手、成本、已实现与净损益 |

## 幂等键

发布时使用的幂等键由以下内容哈希得到，记录在 `<runs_root>/_idempotency_index.json`：

```text
trade_date + resolved_config_hash + data_release_identity + selected_strategy_package_hashes
```

同一幂等键只能对应一个已发布结果；重复运行命中原 run 并返回 `SKIPPED`，不会写第二份产物。

准入运行使用另一套身份（`freeze_id`），见 `<admission_root>/freeze_id=<id>/evaluation_freeze_record.json`。
