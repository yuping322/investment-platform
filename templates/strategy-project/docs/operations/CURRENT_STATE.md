# 当前状态

> 只记录已经跑通并有测试证据的能力；未完成项保持未勾选，不写成目标状态。

本项目由模板生成，生成时刻的完成度见生成目录根的 `template-origin.json`（模板树本身不含这份
文件，它由生成器写入）。

以下勾选表描述**模板自身**的验证状态，由 `investment-platform/scripts/check_template_generation.py`
和模板自带的 `tests/` 套件实际执行验证，不是目标声明。截至最近一次验证：

- 生成两个不同命名、不同项目级输出契约（`target_portfolio` 与 `signal_batch`）的临时项目；
- 每个项目独立建 venv、安装 core+extensions 两个 wheel（editable）与 `quant-core`（git 固定 commit）；
- 每个项目跑通自己的 `pytest -q`（62 项，含架构、契约、集成、准入）与 `ruff check`；
- 每个项目跑通 CLI：`--help`、`daily --plan`（验证零写入）、`data-refresh` → `daily` → `review`、
  `admission evaluate` → `admission verify`。

## Batch 1 — 生成器与空骨架

- [x] 两个不同命名的项目都能从模板生成、构建、安装
- [x] 生成结果无 `{{` 占位符残留（生成器写入前扫描，`check_template_generation.py` 生成后复扫）
- [x] `template-origin.json` 记录生成参数、来源 commit 和初始文件哈希

## Batch 2 — 契约、发现与策略包

- [x] `fixture_momentum` 策略可被 namespace 发现机制找到
- [x] 重复 `(strategy_id, version)` 注册失败（`DuplicateStrategyError`，用运行时注入的合成策略包验证）
- [x] 源码模式与 wheel 安装模式发现结果一致（`tests/integration/test_wheel_parity.py`：构建真实 wheel、
  装入独立 venv 比对）
- [x] 修改策略 A 不改变策略 B 的 package hash（含 `__pycache__` 不得进入哈希的回归测试）

## Batch 3 — 配置与统一 CLI

- [x] 五个公共命令 + `admission` 六个第二层动词可用（`--help` 在两个生成项目上都验证）
- [x] 相同语义产生相同 canonical config hash
- [x] `--plan` 对业务数据和状态目录零写入（`check_template_generation.py` 显式断言 `var/` 未被创建）
- [x] `--set` 只能覆盖 allowlist 字段，未知键失败

## Batch 4 — 最小纵向运行链

- [x] fixture data release 通过 PIT 检查（`data_gap`/`data_insufficient_window` 均有失败用例）
- [x] strategy output → risk → paper execution → accounting → DailyPnL 全链路可跑通
- [x] 同一幂等键不产生两个不同的完整 run（`idempotent_hit` 断言）
- [x] 已发布 run 不可覆盖（`RunConflictError`），回放使用 manifest 精确身份

已知限制（如实记录，不隐藏）：会计口径不跨 run 结转持仓，`realized_pnl` 在建仓当次恒为 0；
`signal_batch` 输出模型的 fixture 执行/会计目前只产生空 fills（把信号转成可执行目标是项目特有
业务逻辑，模板不代为发明）。两点均已在代码注释和 AGENTS.md 中标注。

## Batch 5 — 准入、冻结与生命周期

- [x] `admission evaluate` 产出 evaluation freeze、决策台账和三轨结论
- [x] 同一 `(strategy, version, period_spec)` 二次揭盲 lockbox 失败（`LockboxAlreadyUsedError`），
  带 `override_evidence_ref` 的重评估可以成功
- [x] 判定可脱离数据环境重放（`judge()` 只消费 metrics 字典，两次调用得到逐字节相同结果）
- [x] 生命周期非法转移失败（`IllegalTransitionError`），批准记录需签名（`UnverifiedApprovalError`）
  与有效期（过期批准同样被拒），且 `from_state` 与实际当前状态不符时拒绝（`StaleFromStateError`）
- [x] 门槛延后只对 `return_`/`overlap_`/`attribution_` 域生效，`risk_` 等域的延后请求直接报错
  （`NonDeferrableGateError`），且延后到期后自动失效（`expired_deferrals`）

## Batch 6 — 试生成与收敛

- [x] 两个不同输出模型的临时项目完整走完 fixture 链路（含 admission）
- [x] 自动发现机制（namespace 一次注册 + 直接子包扫描）被两次独立生成证明可行，未发现需要退回
  显式注册表的理由

## 试生成中发现并已修复的问题

这些是 Batch 2-6 迭代过程中通过"生成 → 构建 → 跑测试"实际发现的缺陷，记录下来避免复犯：

1. `strategy_package_source_hash` 最初会把 `__pycache__` 的 `.pyc` 内容一并哈希，导致同一份源码
   在两次进程调用间产生不同哈希（`.pyc` 内嵌源文件 mtime）。修复：哈希前显式排除
   `__pycache__`/`.pytest_cache` 目录和 `.pyc`/`.pyo` 文件。
2. `find_release_for` 最初只扫描 `releases/` 下一层目录，但 `release_id` 本身可能包含 `/`
   （`source/version/hash`），导致嵌套发布的 release 永远找不到。修复：改用递归查找
   `release.json`。
3. `contracts/data_source.py` 的 `ProviderResult` 最初在模块顶层 `import pandas`，导致只需要
   策略元数据（不需要真正跑策略）的场景也被迫拉入 pandas 依赖。修复：配合
   `from __future__ import annotations`，把 pandas 引用移到 `TYPE_CHECKING` 保护下。
4. 准入评估遇到数据窗口不足（PIT/warmup 不满足）时最初会抛出未捕获异常而不是产出
   `data_status = BLOCK` 的干净判定。修复：`_prepare_evaluation` 显式捕获并降级。

这些修复已经进入模板本体，不是留给使用者的已知问题。
