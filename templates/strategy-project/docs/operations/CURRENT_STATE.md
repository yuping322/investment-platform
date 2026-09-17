# 当前状态

> 只记录已经跑通并有测试证据的能力；未完成项保持未勾选，不写成目标状态。

本项目由模板生成，生成时刻的完成度见生成目录根的 `template-origin.json`（模板树本身不含这份
文件，它由生成器写入）。

以下勾选表描述**模板自身**的验证状态，由 `investment-platform/scripts/check_template_generation.py`
和模板自带的 `tests/` 套件实际执行验证，不是目标声明。截至最近一次验证：

- 生成两个不同命名、不同项目级输出契约（`target_portfolio` 与 `signal_batch`）的临时项目；
- 每个项目独立建 venv、安装 core+extensions 两个 wheel（editable）与 `quant-core`（git 固定 commit）；
- 每个项目跑通自己的 `pytest -q`（101 项，含架构、契约、集成、准入）与 `ruff check`；
- 每个项目跑通 CLI：`--help`、`daily --plan`（验证零写入）、`data-refresh` → `daily` → `review`、
  `admission evaluate` → `admission verify`，以及非交易日 `SKIPPED`、重复运行命中幂等键、
  发布后无 staging 残留三项断言。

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
- [x] 相同语义产生相同 canonical config hash（`tests/contracts/test_config.py`，同时验证强类型
  视图与合并字典的哈希一致——否则 manifest 哈希和 run-id 哈希会描述两个不同对象）
- [x] `--plan` 对业务数据和状态目录零写入（`tests/integration/test_plan_zero_writes.py` 对七个
  planning 入口逐个断言工作目录**完全没有新增文件**，不只是检查 `var/`）
- [x] `--set` 只能覆盖 allowlist 字段，未知键、错误类型、畸形输入均失败
- [x] CLI 表面固定：恰好五个顶层命令、`admission` 恰好六个第二层动词、第二层动词不得升为顶层、
  core 下不存在 `ops`/`tools` 包（`tests/architecture/test_cli_surface.py`）

## Batch 4 — 最小纵向运行链

- [x] fixture data release 通过 PIT 检查（`data_gap`/`data_insufficient_window` 均有失败用例）
- [x] 非交易日返回 `SKIPPED`（退出码 0），覆盖区间之外的日期仍然 `BLOCKED`（退出码 2）
- [x] 幂等命中返回 `SKIPPED` 而不是第二次 `COMPLETE`
- [x] 发布不留 staging 残留，半写入的 staging release 不可被发现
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

## 复审中发现并已修复的问题（第二轮）

模板首次全绿之后又做了一轮针对性复审，发现下面这些——它们都能通过测试却仍然是错的，说明
"测试通过"不等于"实现正确"：

5. **半写入的数据发布可以被当成正式发布选中。** `release_id` 含 `/`，用它拼出的 staging 目录名
   会在发布树内部产生嵌套目录：重命名之后残留空目录，而一次中途死掉的发布会留下一个带
   `release.json` 的半成品，被 `find_release_for` 当作真实候选（实测直接导致
   `AmbiguousReleaseError`，所有运行被卡住）。修复：staging 改为发布树下唯一保留目录
   `.staging/<uuid>` 扁平存放，发现逻辑显式跳过该目录。
6. **非交易日被判为硬阻断。** scheduler 每个自然日调用 `daily`，周末会拿到 `BLOCKED`/退出码 2，
   也就是设计里状态表专门要避免的误报。修复：新增 `is_non_trading_day`，落在发布覆盖区间内但
   不是交易日 → `SKIPPED`/0；落在覆盖区间之外仍然 `BLOCKED`/2（缺数据不等于休市）。
7. **幂等命中返回 `COMPLETE`。** 设计状态表明确写着"幂等命中"对应 `SKIPPED`。修复后重复运行返回
   `SKIPPED` 并附 `idempotency_hit`。
8. **`Reject` 的证据包仍然自称 E4。** `claimed_evidence_level` 是硬编码的，与判定结果无关。
   修复：只有干净的 `Promote` 能声明正式 E 等级，`Watch`/`Reject`/`DataBlocked` 一律降级为 `O-`
   观察等级。
9. **证据包里的版本号是硬编码字符串。** core/extensions/`quant-core` 的版本写死为字面量，可能与
   环境里真正安装的版本不符——"看起来可审计但其实是错的"比不写更糟。修复：统一由
   `artifacts.installed_distributions()` 从环境读取，`dependency_lock_sha256` 也复用它。
10. **manifest 缺少设计第 14 节要求的溯源字段。** 补齐分发包实际版本、策略 `api_version`、
    `output_model`、card 与 data requirements 哈希。
11. **`StrategyLocalStatus` 枚举定义了却没人用**（workflow 里用的是裸字符串），以及
    `load_json_arg`、`DataSourceDescriptor`、测试里的 `_module_dotted_name` 三处死代码，
    `schemas/` 与 `resources/calendars/` 两个空占位目录。已分别接上、删除、或补上真实内容。
12. **配置层与 CLI 表面完全没有测试**，而 CURRENT_STATE 却已经把对应条目打勾——这正是本文件
    最该避免的那种失真。已补 `test_config.py`、`test_cli_surface.py`、`test_plan_zero_writes.py`
    共 39 项，测试总数从 62 升到 101。

这些修复已经进入模板本体，不是留给使用者的已知问题。

## 事故记录：`artifacts` 包曾经丢失（本 Batch 之前）

在 Batch 7 开始前发现：`admission/__init__.py`、`workflows/daily.py`、`lifecycle/approval.py`
等 12 个文件一直在 `from ..artifacts import ...`，但 `src/{{core_package}}/artifacts/` 包在仓库里
**从未被提交过**——不是本文件漏记，是真实缺失。根因是仓库根 `.gitignore` 曾有一行未加前缀的
`artifacts/`，在任意深度匹配同名目录，把这个包每次 `git add` 都静默排除在外；`CURRENT_STATE.md`
早前"101 项 pytest 全绿"的记录因此描述了一个从未真正被提交、因而从未真正被运行过的状态。

修复：`.gitignore` 该行改为 `/artifacts/`（仅锚定仓库根），并按其余模块的实际调用方（`sha256_json`/
`canonical_json`/`installed_distributions`/`exit_code_for`/`RunStatus`/`StrategyLocalStatus`/
`run_store.publish`/`run_store.load_manifest`）逐一重建了这个包。Batch 7 开始时用生成的临时项目
（本地 `quant-core` 路径，绕开网络）先验证了重建后的 101 项测试全部通过，才开始下面的新增工作。

**教训**：`.gitignore` 里任何不打算全局匹配的规则都必须锚定到仓库根（`/name/`），否则同名目录在
仓库任意位置都会被静默吞掉且没有任何报错——这类问题不会被测试发现，因为文件从未存在于工作区，
CI 也就无从针对它失败。

## Batch 7 — Review 层与跨 run 仓位结转

口径与设计见 [Review 板契约：跨项目统一口径](../../../../docs/architecture/review-board-contract.md)；
本节只记录验证状态。

上一轮 batch 只建成了准入链路（RuleSet/freeze/生命周期），`review` 从未真正实现——
`tests/architecture/test_layering.py::test_review_never_imports_strategies_or_discovery_load_implementation`
早就写好，等待一个从未出现的 `{{core_package}}.review` 包，这也是本 batch 的起点。

- [x] `review/status.py`：六值 `evidence_status`（`ok`/`not_applicable`/`data_missing`/
  `insufficient_sample`/`blocked`/`proxy`），`board_status`/`worst_status` 是唯一的判定入口
- [x] `review/boards.py`：`performance_summary` 是全项目唯一的绩效口径入口，年化收益/Sharpe 固定为
  **几何 + ddof=1**（`METRICS_VERSION`），全部委托 `quant_core.evaluation.performance`；样本低于
  `MINIMUM_OBSERVATIONS`（20）返回 `None` 而不是 0.0
- [x] `review/boards.py::label_period`：显式消费 `period_spec.boundary_convention` 解决相邻期间共享
  边界日的归属，而不是让代码默认值悄悄决定（此前 `boundary_convention` 字段只被加载、从未被消费）
- [x] `review/boards.py::period_board`：固定输出 research/validation/lockbox/forward 四行，即使某个
  期间零观测也显式给出 `data_missing` 行，而不是让该期间从表里消失——"证据缺失"必须可见，不能被
  "这行不存在"悄悄等同于通过
- [x] `review/ledger.py`：`load_daily_ledger` 只读已发布 `COMPLETE` run 的 `daily_pnl`，拼成跨 run
  长表；两个 run 对同一 `(strategy, trade_date)` 记录不同 `net_return` 时抛 `LedgerConflictError`，
  不做"后写覆盖前写"的静默合并
- [x] `accounting`：修复此前"仓位不跨 run 结转、`realized_pnl` 恒为 0"的已知限制——新增
  `load_prior_position`（读取最近一次已发布 `COMPLETE` run 记录的 `target_weights`）与
  `compute_daily_pnl` 的 mark-to-market 计算；两个 run 对同一前序交易日给出不同权重时抛
  `AmbiguousPriorPositionError`
- [x] `workflows/daily.py`：接入真实的 `prior_weights`/`prior_prices`，并把当日完整目标权重记入
  manifest 的新字段 `target_weights`（独立于只记录*变化*标的的 `fills`，否则持仓不变的日子会在
  下一次结转时丢失该标的）
- [x] `admission/metrics.py`：Sharpe/最大回撤改为委托 `review.boards.performance_summary`，不再
  各自调用 `quant_core.evaluation.performance` 并各自选择方法——此前 `admission` 用的是算术 Sharpe、
  `review`（新建）用几何 Sharpe，同一个词在两个命令里是两个不同的数字
- [x] `workflows/review.py` / `commands/review.py`：`review --run-id` 在原有单 run 摘要之外，
  同时返回基于全部已发布 run 的 `single_strategy_board`/`period_board`/`yearly_board`
- [x] 新增 35 项测试（contracts：`test_review_status.py`、`test_review_boards.py`、
  `test_accounting.py`；integration：`test_review_ledger.py`，`test_vertical_chain.py` 新增仓位
  结转端到端用例），测试总数从 101 升到 136，用本地 `quant-core` 路径生成的临时项目全绿

已知限制（如实记录）：

- 未实现 `execution_board`/`exposure_board`/`overlap_board`/`combination_board`——当前 fixture 的
  执行模拟没有部分成交/拒单，也没有多策略持仓/暴露分组的真实数据可以诚实地驱动这些板，先不建立
  无真实消费者的脚手架；等一个真实项目需要它们时再按同样的口径补齐；
- `admission/metrics.py` 仍是买入持有窗口回测（策略在 validation 起点生成一次目标权重，整个窗口不
  再调仓），不是读取 `review` 的真实逐日 run 历史；把 admission 评估改为消费真实发布历史是一个更大
  的行为变更（会要求评估前已存在覆盖 validation+lockbox 的 `daily` 历史），这次只统一了两者的数值
  口径，没有合并数据来源，留给下一次单独决定；
- `schemas/run_manifest.schema.md` 中 `status` 字段此前错误地列出了从未被任何代码产生的
  `FAILED`/`DEGRADED`，本 batch 已按 `artifacts.RunStatus` 的真实三值改正。
