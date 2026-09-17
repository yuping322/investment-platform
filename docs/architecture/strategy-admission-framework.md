# 策略准入框架（项目侧）

> 状态：Accepted v1.0
>
> 生效日期：2026-09-10
>
> 所有者：`investment-platform` 架构维护者
>
> 取代：无（首版；此前项目侧准入只散落在 `short-alpha-admission` 与 `etf-strategy-admission` 的项目文档中）
>
> 适用范围：通过 G4、获平台批准进入 G5 的独立策略项目，以及由 `templates/strategy-project/` 生成的新项目
>
> 非适用范围：G0–G4 研究项目（见[小型策略研究项目规范](strategy-project-conventions.md)）；
  平台侧资本分配（见[跨账户资本协调与组合发布](portfolio-coordination.md)）

相关既有设计：

- [共同研究、准入与生产框架](../profit_objectives/00_common_framework.md)
- [跨账户资本协调与组合发布](portfolio-coordination.md)
- [系统全景与仓库边界](system-landscape.md)
- [生产账户参考设计](trading-account-framework-design.md)
- [小型策略研究项目规范](strategy-project-conventions.md)
- [策略方向项目模板体系设计](strategy-project-template-system.md)
- [`quant-core` 能力准入矩阵](core-admission-matrix.md)
- [Review 板契约：跨项目统一口径](review-board-contract.md)

## 0. 权威关系

本文不新建门槛体系，只补齐项目侧的空白：

| 对象 | 定义权 | 本文的做法 |
|---|---|---|
| G0–G7 阶段、E0–E6 证据等级、默认准入门槛 | `00_common_framework.md` | 只引用和映射，不重新定义、不放宽 |
| `AdmissionDecision`、`PortfolioRelease`、`CapitalAllocation`、签名要求 | `portfolio-coordination.md`、`repo-conventions.md` | 只消费和对接，不在项目侧另立一套 |
| 项目内部如何产生证据、如何做技术准入、如何冻结评估、如何复评 | 此前无权威文档 | **本文定义** |

本文已通过 Batch 0 接受。它仍然不追溯改变任何既有项目已完成的运行行为、资本授权和已签发
决定；第 17 节的差距对照如实反映两个既有项目当前尚未对接的部分。

## 1. 要解决的问题

两个已有项目各自摸索出了一套准入做法，但它们只存在于各自仓库里，形式和词汇都不同：

- `etf-strategy-admission` 有版本化 RuleSet、evaluation freeze、11 态生命周期和签名批准记录；
- `short-alpha-admission` 有三结论分离、相似性四层治理、决策台账和观察模式。

下一个从模板生成的项目，如果只读[策略方向项目模板体系设计](strategy-project-template-system.md)，会拿到完整的工程骨架（目录、CLI、配置、不可变产物），
但拿不到上面任何一条准入机制。本文补的就是这一段：**一个项目怎么把“这个策略可以开始花钱”这句话，变成可复核、可重放、可撤销的证据链。**

非目标：

- 不定义策略应该赚多少钱；收益门槛在 `00_common_framework.md` 第 9 节，目标章程可在研究开始前收紧；
- 不替平台做资本分配；
- 不要求既有项目立即改造，见第 17 节的差距对照。

## 2. 术语：三种“准入”

同一个词在本仓库有三个互不相干的含义，任何文档在使用前必须先限定：

| 术语 | 对象 | 权威文档 | 判定者 |
|---|---|---|---|
| **能力准入** | 一段计算是否进入 `quant-core` | [`quant-core` 能力准入矩阵](core-admission-matrix.md)、[quant-core 使用边界](quant-core-boundary.md) | 平台架构维护者 |
| **数据准入** | 一个数据集/字段是否可用于正式结论 | `00_common_framework.md` 第 5 节 | 数据 owner |
| **策略准入** | 一个 `(strategy_id, version)` 是否可以进入 paper/shadow/live | 本文 + `portfolio-coordination.md` | 项目产证据，平台签决定 |

本文只讲**策略准入**。项目文档中出现“准入”而未限定时，默认指策略准入。

## 3. 三个必须分开的结论

最常见的错误是把“技术上能跑”、“证据够格”和“拿到资本”混成一个布尔值。三者必须分开产出、分开存储、分开授权：

| 结论 | 回答 | 依赖历史收益 | 谁产出 | 谁可以改 |
|---|---|---|---|---|
| `INTEGRATION_READY` | 插件、数据、PIT、信号语义、执行语义、版本和依赖是否可用 | 否 | 项目 `admission` 命令 | 项目（自动） |
| `EVIDENCE_QUALIFIED` | 期间、成本、容量、风险、重叠和边际贡献证据是否完整并达标 | 是 | 项目 `admission` / `review` 命令 | 项目（自动，但受冻结约束） |
| `ADMITTED` | 是否获得生命周期状态与资本额度 | 是 | 平台 `AdmissionDecision` | **只有平台，且需签名** |

命名对照（不要再造第四套）：`short-alpha-admission` 现有文档把中间那个结论叫
`OPTIMIZER_ELIGIBLE`，把第三个叫 `SELECTED/ACTIVE`。它们与本表逐项对应，新项目统一使用
`INTEGRATION_READY` / `EVIDENCE_QUALIFIED` / `ADMITTED`；已有项目改名时同步更新自己的台账字段，
不要求立即改。

三条规则：

1. 项目可以自动得出前两个结论，**永远不能**自动得出第三个；
2. 前两个结论是“建议”，措辞必须是 `Promote`（建议进入下一状态）而不是 `Promoted`；
3. 一次运行的状态码（`COMPLETE`/`BLOCKED`/`DEGRADED`…）与这三个结论是不同维度，不得互相替代。运行成功不代表策略合格，运行 `DEGRADED`
   也不自动否定已有结论。

## 4. 状态与等级映射

系统里同时存在四套词汇。本表是唯一映射；新项目不得再发明第五套。

| 平台阶段 | 证据等级 | `AdmissionDecision.project_state` | 项目生命周期状态 | 组合发布 role | 可获得的资本 |
|---|---|---|---|---|---|
| G0–G3 | E0–E3 | 不签发 | `draft` | 不出现在发布中 | 无 |
| G4 进行中 | E3 | 不签发 | `registered` → `import_validation` | 不出现在发布中 | 无 |
| G4 通过 | E4 | `VALIDATED` | `admission_validated` | `candidate` | 无 |
| G5 模拟前向 | E4 | `PAPER` | `paper` / `shadow` | `observe` | 只有模拟名义额度 |
| G6 小额实盘 | E5 | `ACTIVE` | `small_live` | `active` | 受限真实资本 |
| G7 扩容/维护 | E6 | `ACTIVE` | `scale` | `active` | 按容量曲线分阶段 |
| 任意阶段暂停 | 保留 | `PAUSED` | `degrade` | `disabled` | 冻结，不得新开仓 |
| 退役 | 保留 | `RETIRED` | `retired` / `rejected` | 移出发布 | 无 |

说明：

- `paper` 与 `shadow` 都映射到 `PAPER`/`observe`，差别在于 `shadow` 持续产生执行证据但不占用任何风险预算；这个差别记录在项目生命周期状态，
  不需要平台区分。
- `candidate` 只表示“在发布清单里、可被运行链路发现”，不表示已获批准。
- `DataBlocked` 是**评估结果**，不是生命周期状态，不自动改变上表任何一列。阻断解除后用同一冻结版本重新评估。

## 5. 判定词汇与聚合

### 5.1 单项检查

每一项检查只能返回六个值之一：

| 值 | 含义 |
|---|---|
| `PASS` | 达到 promote 阈值 |
| `WATCH` | 落在 promote 与 reject 阈值之间 |
| `REJECT` | 越过 reject 阈值 |
| `BLOCKED` | 输入不可信：数据、PIT、版本、对账或签名错误 |
| `INSUFFICIENT` | 样本或字段不足以判断 |
| `NOT_APPLICABLE` | 该产品/角色不适用此项 |

阈值必须成对（promote 阈值与 reject 阈值），**中间区间必须存在**。单阈值会把所有边缘情况推成非黑即白，是历史上最常见的门槛放宽路径。

### 5.2 聚合顺序（fail-closed）

```text
任一 BLOCKED           -> DataBlocked
任一 REJECT            -> Reject
出现未知值             -> DataBlocked
任一 WATCH/INSUFFICIENT -> Watch
全部 PASS/NOT_APPLICABLE -> Promote
```

必须先判阻断、再判拒绝，最后才判通过。硬错误（数据缺口、PIT 违规、版本不一致、批准签名错误、执行或会计不平衡）**不可被任何收益指标覆盖**，也不可被 `NOT_APPLICABLE` 绕过：
把一项标为不适用需要在 RuleSet 里显式声明产品或角色条件，不能由运行时数据缺失推导。

### 5.3 三轨输出

一次准入评估对每个 `(strategy_id, version)` 至少输出三个独立字段，不得合并：

```text
engineering_status : PASS | WARN | FAILED | DATA_BLOCKED   工程与接入
data_status        : PASS | WARN | BLOCK                   数据与 PIT
admission_decision : Promote | Watch | Reject | DataBlocked 经济与组合结论
```

加上稳定的 `reason_codes`，构成决策台账的一行。台账必须以机器可读格式随 run 落盘（CSV 或 parquet），并在仓库中保留一份人类可读快照。

## 6. reason code 词表

`reason_codes` 是稳定枚举，不是自由文本。它是跨批次、跨项目比较决定的唯一手段，也是 `AdmissionDecision.reason_codes` 的来源。

命名规则：`<domain>_<condition>`，小写下划线，只增不改；含义变化必须使用新 code 并在词表中标注取代关系。

| 域 | 示例 code | 触发 |
|---|---|---|
| `data_` | `data_gap`、`data_stale`、`data_calendar_repaired`、`data_snapshot_missing` | 数据完整性与新鲜度 |
| `pit_` | `pit_violation`、`pit_known_at_missing`、`pit_rule_superseded` | 时点可得性 |
| `engineering_` | `engineering_import_failed`、`engineering_version_mismatch`、`engineering_dependency_unlocked` | 接入与依赖 |
| `equivalence_` | `equivalence_pending`、`equivalence_rejected` | 与外部参考实现的信号等价性 |
| `period_` | `lockbox_missing`、`lockbox_reused`、`validation_sessions_insufficient`、`forward_sessions_insufficient` | 期间切分与样本量 |
| `return_` | `return_gate_failed`、`return_gate_deferred` | 收益门槛 |
| `risk_` | `risk_drawdown_exceeded`、`risk_exposure_breach`、`capital_usage_exceeded` | 风险预算 |
| `cost_` | `cost_stress_sign_flip`、`fill_ratio_below_gate`、`drift_above_gate` | 成本与执行 |
| `capacity_` | `capacity_insufficient`、`participation_exceeded` | 容量 |
| `overlap_` | `same_family_overlap_high`、`behaviorally_redundant`、`combo_marginal_negative`、`combo_marginal_observation_only` | 组合重叠与边际 |
| `attribution_` | `style_attribution_missing`、`style_attribution_observation_only` | 归因完整性 |
| `governance_` | `approval_expired`、`approval_signature_invalid`、`ruleset_superseded` | 治理 |

项目可以扩展词表，但必须：在项目 `docs/` 中登记；不得复用已有 code 表示别的含义；不得用一个 code 同时表示阻断和观察。

## 7. 期间切分契约

期间切分是准入的地基，也是最容易被静默破坏的部分。它必须是版本化的声明式文件，而不是命令行参数。

```yaml
period_spec:
  spec_id: short_alpha_periods/1.2
  research:   [2021-01-01, 2022-12-31]
  validation: [2023-01-01, 2024-09-24]
  lockbox:    [2024-09-24, 2026-07-10]
  forward:    [2026-07-11, null]
  boundary_convention: lockbox_owns_shared_session
```

规则：

1. **边界归属必须显式声明。** 相邻期间共享的那一个交易日只能属于一个期间；约定写进 `boundary_convention`，不靠代码默认值。
2. **lockbox 一次性。** 同一 `(strategy_id, version, period_spec)` 的 lockbox 只能揭盲一次。再次使用需要满足以下之一，并记录
   reason code：策略产生新版本；`period_spec` 升版本并向后推移 lockbox 区间；平台批准的显式重评估。禁止“换个日期再跑一次直到通过”。
3. **参数不得回填。** 揭盲后修改任何影响结果的参数，等价于产生新版本，旧 lockbox 结论作废。
4. **最小样本量在 RuleSet 中，不在代码里。** 例如 validation 最少 126 个 session、lockbox 最少 63 个、forward 复评 60 个、升级
   120 个。数值属于项目，机制属于本文。
5. **forward 区间只增不改。** 前向观察的起点一旦写入 evaluation freeze 就不可修改；中断需要新增记录说明，不得缩短已有区间。

`period_spec` 的哈希进入 evaluation freeze 和幂等键。

## 8. 版本化 RuleSet 与 evaluation freeze

### 8.1 RuleSet

所有阈值集中在按不可变 id 加载的声明式文件里，编译成只读判定板：

```text
config/<rule_set_id>/rules.yaml
  rule_set_id      例：etf_decision_rules/2.0
  metrics_version  例：etf_metrics/2.0
  product_policies      按资产/产品类别（跟踪误差、是否要求跟踪、跨境陈旧标的等）
  common_paper_gates    与角色无关的公共门槛（成交率、偏离、回撤、最小 session）
  evaluation_profiles   按策略角色的门槛（趋势轮动、择时叠加、分散器、相对价值、日内执行）
  forward_gates         前向观察、复评、升级 session 数与降级/停止线
  recommended_allocations  系统建议的 paper 权重（建议值，不是授权）
```

约束：

- **判定层是 data-only。** 规则评估只消费已经算好的 metrics board，不读行情、不调 provider、不调用策略函数。这样准入结论可以脱离数据环境重放。
- **metrics 与 rules 分两个版本号。** 指标口径变化改 `metrics_version`，阈值变化改 `rule_set_id`；两者都进入冻结身份。
- 阈值只能在评估开始前收紧或按机制调整，**不得在看到结果后放宽**。放宽必须新建 `rule_set_id`，旧结论保持原样，不追溯覆盖。
- 默认值内置在代码里、项目文件覆盖，两者深合并后计算 canonical JSON 哈希。

### 8.2 evaluation freeze

一次准入评估的完整身份，落盘为不可变记录：

```text
freeze_id = sha256(
    run_id, strategy_id, strategy_version,
    card_sha256, profile_sha256,
    rule_set_id, rule_set_sha256, metrics_version,
    period_spec, dependency_lock_sha256, data_snapshot_sha256,
    base_portfolio            # 边际贡献所参照的基准组合身份
)[:24]
```

规则：

- 同一 `freeze_id` 已存在时，除 `created_at` 外的内容必须逐字节一致，否则报错而不是覆盖；
- 上述任一输入变化都必须产生**新的不可变 run**，不得在原目录上修改；
- 生命周期批准必须引用 `freeze_id`；找不到对应冻结记录的批准无效；
- `base_portfolio` 必须进入身份：同一策略对不同基准组合的边际贡献是不同的结论。

## 9. 门槛延后与观察模式

现实中确实需要“证据不全但先让它在观察模式下跑起来”。这条通道必须存在，也必须收窄，否则它会变成绕过一切门槛的默认路径。

规则：

1. **只能事先声明。** 延后写在运行 profile 里（例如 `admission.defer_return_gate: true`），在评估开始前进入配置哈希。看到结果后再改配置重跑，
   属于放宽门槛。
2. **只能延后经济类门槛。** `data_`、`pit_`、`engineering_`、`equivalence_`、`governance_` 域的检查**永不可延后**；
   `return_`、`overlap_`、`attribution_` 类可以延后为观察。
3. **延后不产生 Promote。** 被延后的项目一律记为 `Watch` 并附 `*_deferred` reason code，最高只能进入 `observe`/`shadow`，不得成为
   `active`。
4. **必须有到期时间。** 每条延后声明带 `expires_at` 与 `owner`；到期未补齐证据自动转为 `Reject` 并触发降级复核，不得静默续期。
5. **必须可统计。** 决策台账要能一句查询答出“当前有多少个策略靠延后门槛在跑、分别欠哪几项证据、什么时候到期”。

## 10. 组合边际准入与相似性治理

单策略通过 ≠ 可以进组合。多策略项目必须额外回答“它在现有组合之上还增加了什么”。

### 10.1 四层相似性治理

| 层 | 位置 | 只做什么 |
|---|---|---|
| 入库前 | 注册与接入 | 只阻止确定性重复：相同 `(strategy_id, version)` 重复注册、代码/参数/信号指纹相同却换名、缺少 `family_id` 或父版本 |
| 评估前 | signal/PIT 之后、组合决策之前 | 在共同日期与共同标的池上计算相似性板，输出分类，不删策略 |
| 组合决策 | 平台侧优化 | 消费相似性分类，施加 family 上限、来源上限、冗余惩罚或组内代表选择 |
| 运行后 | 复评 | 用实际 PnL、共同大亏日和暴露漂移校正分类 |

相似性分类（稳定枚举）：

| 分类 | 含义 | 默认动作 |
|---|---|---|
| `EXACT_DUPLICATE` | 信号与实现基本相同 | 阻止注册，只保留一个版本 |
| `FAMILY_VARIANT` | 同源参数/持有期/约束变体 | 归入同一 family，限制家族总贡献 |
| `BEHAVIORALLY_REDUNDANT` | 来源不同但长期输出与风险高度相似 | 冗余惩罚或组内稀疏选择 |
| `CONDITIONALLY_DISTINCT` | 平时相似但在环境/容量/退出上有稳定差异 | 保留，差异交给组合决策层 |
| `INSUFFICIENT_EVIDENCE` | 共同样本不足 | 保留候选，设保守来源上限 |

**入库层不得根据历史 Sharpe 或 PnL 相关性删除候选**——那是组合决策层的职责，在入库层做会让证据永远无法积累。

### 10.2 边际证据的最低集合

进入 `active` 前必须齐备（缺项记 `Watch`，不记 `Promote`）：

- 截面 `score`/`rank` 相关与 Top-N 重叠（Jaccard、权重重叠）；
- 方向冲突率、换手与持有期相似度；
- 日 PnL 相关、共同大亏日、共同回撤；
- 行业/风格/容量/流动性暴露；
- 相对**明确基准组合**（`base_portfolio`）的边际 Sharpe、边际回撤与容量占用；
- family/lineage 与代码/参数指纹。

### 10.3 项目侧的权力边界

项目可以：校验发布与批准、判断技术可运行性、计算确定性可行性投影与风险投影、在违反硬限制时拒绝或收缩执行、按统一口径记录贡献。

项目不可以：运行组合数值优化器、根据自身回测把 `candidate` 提升为 `active`、绕过批准增加资本、在风险检查中把资本从一个策略转给另一个、为 `candidate`
建第二套隐含生产账本。

## 11. 生命周期状态机与批准记录

### 11.1 合法转移

```text
draft            -> registered | rejected
registered       -> import_validation | rejected
import_validation-> admission_validated | rejected
admission_validated -> paper | rejected
paper            -> shadow | degrade | retired
shadow           -> small_live | degrade | retired
small_live       -> scale | degrade | retired
scale            -> degrade | retired
degrade          -> paper | shadow | retired
rejected         -> (终态)
retired          -> (终态)
```

不在表中的转移必须失败。状态机由项目实现并测试，但**任何一次转移都需要一条批准记录**。

### 11.2 批准记录

每条转移至少记录：`freeze_id`、`strategy_id`、`strategy_version`、`from_state`、`to_state`、`decided_at`、
`expires_at`、`approver_id`、`signer_id`、`key_id`、`decision_hash`、`signature`、`reason_codes`、
`evidence_ref_ids`。

规则：

- 评估结果（`Promote`/`Degrade` 建议）**永不自动改变状态**；
- 项目不得签发自己的准入决定（`repo-conventions.md` 第 10 条：跨账户交换对象必须带 `signer_id`、`key_id` 和签名）；
- 历史决定不覆盖，新决定追加；
- **每条批准必须有有效期。** 有效期内没有续期即视为过期，过期后不得增加风险敞口，运行链路必须以 `BLOCKED` 而不是“沿用上次”处理。

### 11.3 降级与退休触发

数据源失效、PIT 规则被推翻、标的或产品结构重大变化、前向收益持续衰减、成本/容量/溢价恶化、与其他策略重叠升高、风险预算或回撤越限、实际滑点连续超过压力预算、策略不再可维护。
任一触发即进入降级复核，不等下一个复评周期。

## 12. 项目与平台的接口

```text
项目                                   平台
────                                   ────
admission run
  -> evaluation_freeze_record
  -> metrics boards
  -> decision ledger (3 轨 + reason codes)
  -> AdmissionEvidencePackage  ──────>  登记 EvidenceRef
                                          |
                                          v
                                       人工复核
                                          |
                                          v
  <──────────────────────────────────  AdmissionDecision（签名、带有效期）
                                          |
                                          v
  <──────────────────────────────────  PortfolioRelease（角色、权重、生效区间）
daily/paper run
  -> 校验发布与批准 -> 执行 -> 账本 -> DailyPnL
  -> AccountReport  ──────────────────>  跨账户风险汇总与资本分配
```

`AdmissionEvidencePackage` 是项目侧唯一对外交付物，至少包含：`freeze_id` 与完整冻结记录；决策台账；三轨结论与 reason codes；期间切分与样本量；
成本/容量/风险/边际证据摘要；不可变 run 的定位标识与内容哈希；`quant-core`、core 与 extension 的版本与分发哈希。

它必须满足 `00_common_framework.md` 对 `EvidenceRef` 的全部必填要求，并且**能从引用重放**、不依赖未版本化的本机路径。缺任一必填项时，只能登记为带
`O-` 前缀的观察等级，不得用于提高正式 E 等级。

反向约束：

- 项目在没有有效 `PortfolioRelease` 或批准过期时，不得增加风险敞口，但可以在既有额度内完成日常运行；
- 项目不得读取或缓存平台的私钥、审批人身份或额度决策逻辑；只验签、不签发；
- 平台不持有项目的运行配置、数据、账本；项目不持有资本授权。

## 13. 复评节奏与再准入触发

| 频率 | 检查 | 是否可自动升级 |
|---|---|---|
| 每日 | 数据新鲜度与 PIT、标的状态、intent/订单/成交差异、硬阻断与启停、幂等与账本平衡 | 否 |
| 每周 | 成交率、滑点、容量、调仓偏离与换手、现金残留、信号覆盖、候选池异常 | 否 |
| 每月 | 20/60/120 日前向表现、回撤与共同大亏、regime 适配、集中度、风格漂移、组合边际贡献，输出 Continue/Watch/Degrade 建议 | 否 |
| 每季度或累计足够 session | 完整纵向复评、与原 validation/lockbox 的偏差、真实执行与研究假设差异、升级/降级/退休建议 | 否 |

复评只读已发布账本、DailyPnL 和审计产物，**不回调策略代码重算结论**，不重新抓数据。

以下变化必须新版本并重新准入（不是“改个参数继续跑”）：标的池或分类语义、因子公式/窗口/标准化/合成权重、Gate、Top-K 与上限、权重算法、调仓频率或触发条件、执行时点、拒单后重分配、
风险覆盖逻辑。

只改变回测日期、输出目录或新增执行压力场景，不改变策略版本。

## 14. 毕业路径：从研究项目到策略项目

`research/<objective>/` 的线性五模块与策略项目的映射：

| 研究模块 | 迁入位置 | 变化 |
|---|---|---|
| `data.py` | extensions 的 data source + data requirements 声明 | PIT 判断上移到框架的数据发布与切片，不再由策略读文件 |
| `strategy.py` | 策略 package 的 `implementation.py` + strategy card | 参数冻结进版本化 card；输出改为项目级输出契约 |
| `backtest.py` | 拆成框架的 execution / cost / accounting | 研究口径的成本假设变成可版本化的 execution policy，不再和信号在同一文件 |
| `report.py` | review + 准入 metrics board | 结论从“人读的表格”变成“规则可消费的 board” |
| `run.py` | 消失 | 顺序由 workflow 拥有；CLI 只做参数装配 |
| `config.yaml` | 运行 profile + `period_spec` + RuleSet | 一份配置拆成三种不同变更节奏的对象 |

**证据继承清单**（毕业时必须一并迁移，否则 G4 结论作废、必须重跑）：

- 冻结的参数与代码 commit；
- 数据版本/快照标识与哈希；
- 期间切分及其边界约定，尤其是 lockbox 区间与是否已揭盲；
- trial census（实验次数、参数数量、已尝试与已放弃的变体）；
- 研究阶段的 `EvidenceRef` id 列表；
- 停止条件与目标章程链接。

**不可继承**：研究阶段的收益数字本身不能直接作为准入收益证据。外部或研究期回测只做对照，正式结论必须由项目内统一会计口径重新产生；两者差异必须能归因于代码适配、PIT 修复或明确的执行口径变化。

**最小复现要求**（adapter 正确性检查，不是重新验证收益）：固定一小段输入 fixture 或数据 release，固定参数与代码版本，在明确容差内重现相同的信号集合、方向、排序和权重。

## 15. 产物与目录

准入相关产物落在项目不可变 run 目录下，与日常运行同构：

```text
runs/<trade_date>/<run_id>/
├── manifest.json
├── admission/
│   ├── evaluation_freeze_record.json
│   ├── period_spec.json
│   ├── rule_set.json                 # 解析后的完整 RuleSet 与哈希
│   ├── metrics/                      # 各 board，data-only
│   ├── decision_ledger.csv           # 三轨结论 + reason codes
│   └── evidence_package.json
├── lifecycle/
│   └── approvals/<decision_id>.json  # 批准记录（含签名）
└── review/
```

`manifest.json` 在模板体系已有字段之外，必须额外记录：`freeze_id`、`rule_set_id` 与哈希、`metrics_version`、`period_spec` 哈希、
`base_portfolio` 身份、三轨结论与 reason codes、引用的批准 `decision_id` 与有效期。

## 16. 测试与验收

### 16.1 准入专属测试

- 阈值双向：同一 metrics 在 promote/reject 两侧和中间区间分别产出 `PASS`/`REJECT`/`WATCH`；
- fail-closed 顺序：`BLOCKED` 与 `REJECT` 同时出现时结论为 `DataBlocked`；未知值同样为 `DataBlocked`；
- 硬错误不可被收益覆盖：收益全部达标 + 一个 PIT 违规 → 仍然阻断；
- 门槛延后：`data_`/`pit_`/`engineering_`/`equivalence_`/`governance_` 域的延后声明必须被拒绝；被延后项最高只能到 `observe`；
  过期延后自动转 `Reject`；
- lockbox：同一 `(strategy, version, period_spec)` 二次揭盲失败；边界交易日只归属一个期间；
- 冻结：改 `rule_set_id`、`metrics_version`、`period_spec` 或 `base_portfolio` 任一项都产生新 `freeze_id`；同
  `freeze_id` 内容不一致时写入失败；
- 判定重放：只用已落盘的 metrics board 与 RuleSet，脱离数据环境重跑，得到逐字节相同的决策台账；
- 生命周期：非法转移失败；无批准记录的转移失败；引用不存在 `freeze_id` 的批准失败；过期批准下增加敞口失败；
- 相似性：`EXACT_DUPLICATE` 阻止注册；入库层不因 PnL 相关性删除候选；
- 接口：`AdmissionEvidencePackage` 缺必填项时只能产出 `O-` 观察等级。

### 16.2 验收清单

- [ ] 三个结论分开产出、分开存储，项目不能自签 `ADMITTED`；
- [ ] 四套状态词汇有唯一映射表，项目未发明第五套；
- [ ] 每项检查有成对阈值和中间区间；聚合顺序 fail-closed 且有测试；
- [ ] `reason_codes` 是登记过的稳定枚举，台账可机器查询；
- [ ] `period_spec` 是版本化文件，边界归属显式，lockbox 一次性有测试；
- [ ] RuleSet 按不可变 id 加载，判定层不读行情/provider/策略函数；
- [ ] 阈值放宽只能通过新 `rule_set_id`，旧结论不被追溯覆盖；
- [ ] `freeze_id` 覆盖 card/profile/ruleset/metrics/period/依赖/数据快照/基准组合，且不可覆盖写；
- [ ] 门槛延后只能事先声明、只覆盖经济类、带 owner 与到期、可统计；
- [ ] 边际证据最低集合齐备后才可进入 `active`；
- [ ] 生命周期转移合法性受测，每次转移有签名批准与有效期；
- [ ] 证据包满足 `EvidenceRef` 必填项并可从引用重放；
- [ ] 决策可脱离数据环境重放；
- [ ] 毕业时证据继承清单逐项迁移，研究期收益未被直接当作准入收益。

## 17. 与现有两个项目的差距

诚实标注当前事实，避免把目标写成已完成：

| 机制 | `etf-strategy-admission` | `short-alpha-admission` | 模板目标 |
|---|---|---|---|
| 版本化 RuleSet + 双阈值 | 已实现（`etf_decision_rules/2.0`） | 未实现 | 必须 |
| data-only 判定层 | 已实现 | 部分 | 必须 |
| evaluation freeze | 已实现（`evaluation_freeze/1.0`） | 未实现 | 必须 |
| 生命周期状态机 + 签名批准 | 已实现（11 态） | 未实现 | 必须 |
| 三轨结论 + reason codes | 已实现 | 已实现（决策台账） | 必须 |
| 门槛延后/观察模式 | 未形式化 | 已实现但缺到期机制 | 必须补到期与可统计 |
| 相似性四层治理 | 部分（clone group、同亏） | 已设计，实现为目标 | 必须，分层落地 |
| `period_spec` 作为版本化文件 | 部分 | 部分（写在证据文档里） | 必须 |
| 与平台 `AdmissionDecision` 对接 | 未对接 | 未对接（旧准入代码待退役） | 必须 |
| 证据包可重放 | 部分 | 部分 | 必须 |

两个项目都不需要为本文立即重构。本文对它们是目标状态与词汇统一；对新生成项目是默认要求。
