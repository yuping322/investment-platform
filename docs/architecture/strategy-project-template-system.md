# 策略方向项目模板体系设计

> 状态：Accepted v1.3
>
> 生效日期：2026-09-10
>
> 所有者：`investment-platform` 架构维护者
>
> 取代：v1.2（2026-09-10）；本次记录 Batch 0–6 的实际完成状态，不改变设计本身
>
> 适用范围：`investment-platform/templates/` 及由模板创建的新策略方向项目

相关既有设计：

- [共同研究、准入与生产框架](../profit_objectives/00_common_framework.md)
- [系统分层与仓库边界](system-landscape.md)
- [跨仓库约定](repo-conventions.md)
- [研究项目约定](strategy-project-conventions.md)
- [交易账户框架设计](trading-account-framework-design.md)
- [跨账户资本协调与组合发布](portfolio-coordination.md)
- [策略准入框架（项目侧）](strategy-admission-framework.md)
- [`quant-core` 使用边界](quant-core-boundary.md)

本文已通过 Batch 0（见[决定记录 0001](decision-0001-multi-strategy-per-project.md)）。
Batch 1 及之后批次的完成状态见[模板当前状态](../../templates/strategy-project/docs/operations/CURRENT_STATE.md)；
本文档本身描述目标设计，不因某个批次尚未完成而降级。

**本文的范围只到工程骨架。** 策略准入的门槛、判定词汇、期间切分、评估冻结、生命周期状态机
和与平台 `AdmissionDecision` 的对接，全部由[策略准入框架（项目侧）](strategy-admission-framework.md)
定义；本文只负责让生成项目具备承载它的目录、CLI、配置和产物结构。两份文档必须同时满足，
任一处冲突以准入框架为准。

本文中的“准入”一律指**策略准入**（一个 `(strategy_id, version)` 能否进入 paper/shadow/live）。
它与 `quant-core` 的**能力准入**（第 15 节）和数据的**数据准入**是三件不同的事，不得混用，
术语区分见[策略准入框架（项目侧）](strategy-admission-framework.md)第 2 节。

## 1. 决策摘要

`investment-platform` 建设的是一套**项目模板体系**，不是一套被所有业务仓库运行时依赖的通用框架。

每个新的策略方向从模板复制出一个独立仓库。复制完成后：

- 项目拥有自己的框架代码、业务代码、配置、CLI、测试、发布节奏和历史兼容策略；
- 项目之间不得互相 import，不共享可变状态，不依赖相邻源码工作树；
- 唯一允许的平级代码依赖是固定版本、可安装、可校验的 `quant-core`；
- 模板后续升级不会自动改变已有项目；已有项目按需人工吸收明确的修复或规范；
- 一个项目只服务一个策略方向和一套组合/账户边界，不承载彼此无关的业务；
- 一个项目可以有多个候选策略和多个策略版本，但最终只有一套统一组合声明、运行链路、账本和损益口径。

模板要沉淀的是已经被 ETF 与 short-alpha 项目证明有价值的工程方式：

1. 用“事先、事中、事后”组织完整生命周期；
2. 框架和业务代码单向依赖、物理分离；
3. 每个策略拥有约定好的自包含代码包；
4. 候选、观察和正式策略共用同一套 CLI、目录、契约和运行主链；
5. 配置以版本控制内的声明式文件为准，运行时解析为强类型配置并计算哈希；
6. 策略只表达意图或信号，不负责成交、成本、会计、准入状态或资本授权；
7. 正式运行使用精确版本和不可变产物，不使用 `latest`，不覆盖历史 run；
8. 以安装后的 wheel 和干净环境作为最终验证对象，而不是只验证源码目录可运行；
9. 准入结论按三轨（工程、数据、经济）分开产出，项目产证据、平台签决定。

这套方案与现有约束的关系是：

- `templates/research-objective/` 继续服务 G0-G4 的小型研究目标，保持线性、简单、无插件；
- 新增 `templates/strategy-project/`，服务已经需要策略目录、统一 CLI、paper、复评、不可变产物和持续迭代的策略方向项目；
- `templates/account-skeleton/` 保留为历史 G5 参考，不作为新项目的默认起点；
- 账户和资本授权仍遵守 `system-landscape.md` 与 `trading-account-framework-design.md` 的边界；策略项目可以完成技术准入和风险投影，但不能自我批准资本。

## 2. 为什么要做成模板，而不是共享框架

ETF 和短周期项目有相似的工程问题，但业务稳定点不同：

- ETF 更强调标的池、调仓日、目标权重和基金交易约束；
- 短周期更强调候选策略组合、日常编排、快速复评和统一组合发布；
- 后续项目还可能使用完全不同的信号、数据、执行时点和策略生命周期。

如果抽成运行时共享框架，任一项目的业务变化都会形成跨仓库升级、兼容和发布耦合，最后通常出现：

- 为照顾多个项目而产生大量可选参数和抽象层；
- 老项目阻止新项目演进，新项目反过来污染老项目；
- 线上问题难以确定属于共享框架版本还是业务版本；
- 项目无法独立回放历史，也无法独立冻结运行环境。

复制型模板保留了统一习惯，同时让每个仓库可以删掉无用能力并独立演进。这里的复用发生在**创建时**，不是**运行时**。

统一的对象应当是：

- 目录语义；
- 核心协议和不变量；
- CLI 形状；
- 配置、版本、哈希和产物规则；
- 测试和发布门槛；
- 失败语义和审计方式。

不统一的对象应当是：

- 策略公式、特征、标的池和参数；
- 数据源选择和资产特有校验；
- 调仓频率、执行时点、成本模型和风险阈值；
- 组合决策方式；
- 每个项目不需要的扩展点和历史兼容代码。

## 3. 两个现有项目可沉淀的做法

### 3.1 ETF 项目

ETF 项目最值得沉淀的是策略与运行框架之间的契约：

- `strategies/<strategy_id>/` 是一个自包含策略单元；
- 策略有自己的元数据、数据需求、配置、实现、fixture 和测试；
- 策略以精确的 `(strategy_id, version)` 被发现和选择；
- 框架负责构造公共字段和验证输出，策略只构造目标组合意图和观测字段；
- 成交、成本、会计、复评和生命周期不进入策略代码；
- 新增策略不应修改既有策略实现。

ETF 当前“每个策略单独一个 wheel 和 entry point”的方式隔离性很强，但发布单元过多时维护成本较高。因此模板要把两个边界分开：

- **代码边界**：每个策略必须是独立 Python package；
- **发布边界**：默认整个业务扩展层发布为一个 wheel，只有确实需要独立部署、独立权限或独立发布时，才把某个策略拆成独立 wheel。

ETF 当前对 `analysis_v2` 的使用属于既有项目事实，不进入新模板。新项目只能复用 `quant-core` 的固定发布版本。

### 3.2 short-alpha 项目

short-alpha 本次重构最值得沉淀的是统一运行面：

- 公共 CLI 收敛为五个平级命令：`daily`、`admission`、`data-refresh`、`paper`、`review`；
- `daily` 是唯一调度入口，其他命令用于显式阶段运行、诊断和回放；
- 候选、观察和正式策略不再拥有不同的 CLI 和不同的代码主链；
- 运行以统一组合发布和外部批准产物为输入，而不是由策略仓库自己选择资本；
- 命令层保持很薄，实际顺序由 workflow 组织；
- 强类型配置、严格的 `--set`、稳定配置哈希和 `--plan` 只读预演降低了运行歧义；
- 日运行具有锁、幂等键、状态码、manifest 和阶段化失败处理；
- review 读取统一账本和损益产物，不回调策略代码重算结论。

同时必须区分“当前已经完成”和“下一步目标”：short-alpha 已经完成统一 CLI 和主 workflow 重构，但策略仍主要是扁平模块，集中 registry 仍然存在。“每个策略自包含包、只注册一次 namespace、自动发现直接子包”应当作为模板目标，不能描述成当前项目已经完全实现的事实。

### 3.3 两个项目的准入做法

这是两个项目最值得沉淀、也最难重建的部分。完整规范在
[策略准入框架（项目侧）](strategy-admission-framework.md)，这里只记录它们各自证明有价值的做法：

ETF 项目：

- 阈值集中在按不可变 id 加载的版本化 RuleSet（`etf_decision_rules/2.0`）里，指标口径单独用
  `metrics_version` 版本化；
- 判定层是 data-only——只消费算好的 metrics board，不读行情、不调 provider、不调用策略函数，
  因此结论可以脱离数据环境重放；
- 每项检查用成对阈值（promote / reject）产生 `PASS`/`WATCH`/`REJECT`，中间区间是 `Watch` 而不是二选一；
- 聚合 fail-closed：数据或工程阻断优先于经济结论，产出 `DataBlocked`；
- evaluation freeze 把 card、profile、ruleset、metrics、期间、依赖锁、数据快照和基准组合压成一个
  `freeze_id`，任一变化都要求新的不可变 run；
- 生命周期是 11 态状态机，与统计判定分离：`Promote` 只是建议，每次转移都要批准记录。

short-alpha 项目：

- 把“技术能跑”、“证据够格”、“获得仓位”三个结论分开，技术接入不以历史收益为硬门槛；
- 决策台账逐策略记录 `admission_decision` × `engineering_status` × `data_status` 加 `reason_codes`，
  可机器比较、可跨批次汇总；
- 观察模式（例如 `admission.defer_return_gate`）让证据不全的策略先在 `Watch` 下运行，而不是伪装成通过；
- 期间切分（research / validation / lockbox / forward）带显式边界归属约定；
- 相似性按四层治理：入库前只阻止确定性重复，评估前建相似性板，组合决策层消费分类，运行后用实际 PnL 校正。

两个项目共同缺失、模板必须补上的：批准的有效期与过期行为、门槛延后的到期机制、`period_spec`
作为独立版本化文件、与平台 `AdmissionDecision` 的实际对接。

### 3.4 不直接复制的内容

模板不应整体复制任何一个现有仓库。以下内容必须排除：

- 旧命令别名、兼容脚本和已经废弃的 `ops/`、`tools/` 入口；
- 项目特有策略、阈值、交易日假设和历史数据迁移逻辑；
- ETF 项目的 `analysis_v2` 依赖；
- 股票专属 ST、印花税、固定 tranche 等资产假设；
- short-alpha 当前的集中策略映射和扁平策略目录；
- 为兼容旧 artifact、旧 profile 或旧路径而存在的分支；
- 任何真实密钥、账户、生产路径和运行数据。

模板应重新实现一个最小、干净、可安装的纵向样例，而不是从生产仓库裁剪代码。

## 4. 模板产品线

### 4.1 `research-objective`

适用于 G0-G4 的单一研究问题：

- 一条线性链路：数据 → 目标/信号 → 成本回测 → 结论；
- 一个目录只回答一个目标；
- 不引入 Engine、Manager、Registry、Workflow 或插件系统；
- 只有研究通过并需要长期 paper/准入/复评时，才升级为独立策略项目。

### 4.2 `strategy-project`

适用于满足以下任一条件的策略方向：

- 同一方向下存在多个候选策略或多个并行版本；
- 需要长期 `daily`、paper、技术准入、复评和不可变运行产物；
- 需要统一数据发布、执行、成本、会计或组合风险检查；
- 需要安装包验证、明确 API 版本和跨版本回放。

它不是“多业务平台”。一个生成项目必须填写唯一的：

- `project_id`；
- 资产域和市场日历；
- 策略输出模型；
- 统一组合/账本身份；
- CLI 名称；
- `quant-core` 精确版本。

一个项目内允许多个策略，是因为它们共同服务同一策略方向和同一组合目标；不允许把 ETF、股票短周期、期货 CTA 等无关方向塞进同一生成项目。

从 `research/<objective>/` 毕业为策略项目时的模块映射、证据继承清单和最小复现要求，见
[策略准入框架（项目侧）](strategy-admission-framework.md)第 14 节。研究阶段的收益数字不能
直接充当准入收益证据，必须由项目内统一会计口径重新产生。

### 4.3 `account-skeleton`

现有 `account-skeleton` 继续作为历史 G5 形态的阅读材料。新模板完成后应在总目录中标记为 `historical-reference`，避免用户误把它当成当前生产契约。

## 5. “一个项目”与“多个策略”的边界

为避免重新形成大平台，生成项目必须同时满足下面四条：

1. 只有一个最终组合或账户账本身份；
2. 只有一套执行、成本和 DailyPnL 口径；
3. 所有策略使用同一种项目级输出契约；
4. 所有策略接受同一个外部组合决策边界。

如果两个策略需要不同账户、不同会计口径、不同市场日历或独立的资本授权，它们应当生成两个项目。

“一个项目一个生产目标”与“一个项目多个策略包”并不冲突：策略包是候选算法或版本单元，项目级组合发布才是唯一被执行和记账的目标。不得为每个候选策略复制一套 scheduler、账本或 review 主链。

## 6. 单次运行的三阶段

所有生成项目都按“事先、事中、事后”组织**一次运行**，但阶段内的业务规则归项目自己所有。

这里说的是 run 生命周期，不是策略的准入生命周期。两者不可互相替代：

| | 单次运行生命周期 | 策略准入生命周期 |
|---|---|---|
| 周期 | 一天/一次 | 数月至数年 |
| 状态 | `COMPLETE`/`SKIPPED`/`FAILED`/`BLOCKED`/`DEGRADED` | `draft` → … → `scale`/`retired` |
| 谁改变状态 | 运行本身 | 只有带签名和有效期的批准记录 |
| 定义位置 | 本文第 10 节 | [策略准入框架（项目侧）](strategy-admission-framework.md)第 11 节 |

运行成功不代表策略合格，运行 `DEGRADED` 也不自动否定已有准入结论。

| 阶段 | 目标 | 框架职责 | 业务插件职责 | 主要产物 |
|---|---|---|---|---|
| 事先 | 证明本次运行可以开始 | 解析配置、发现精确版本、验证外部发布/批准、锁与幂等、PIT 和数据完整性预检、生成 plan | 声明数据需求、策略能力、业务 Gate 和风险限制 | `run_plan`、`preflight_report`、输入哈希清单 |
| 事中 | 以唯一顺序生成可审计结果 | 数据发布、调用策略、组合装配、风险投影、执行模拟/下单适配、成本和会计、原子写入 | 生成信号/意图，提供资产特定数据适配和政策实现 | intent/signal、orders/fills、ledger、DailyPnL、manifest |
| 事后 | 判断运行是否可信和是否继续 | 对账、完整性检查、review、告警、索引、可重放验证 | 提供项目特有复评指标和解释字段 | reconciliation、review artifact、alert、decision input |

硬错误必须在事先或事中阻断：数据不完整、PIT 违规、版本不一致、批准签名错误、执行或会计不平衡，不能被收益表现覆盖。

## 7. 建议目录结构

`investment-platform/templates/` 的目标结构：

```text
templates/
├── README.md
├── research-objective/
├── strategy-project/
│   ├── TEMPLATE.md
│   ├── template.toml
│   ├── AGENTS.md
│   ├── README.md
│   ├── pyproject.toml
│   ├── src/
│   │   └── {{core_package}}/
│   │       ├── cli.py
│   │       ├── commands/
│   │       ├── config/
│   │       ├── contracts/
│   │       ├── data/
│   │       ├── strategy_api/
│   │       ├── discovery/
│   │       ├── workflows/
│   │       ├── execution/
│   │       ├── accounting/
│   │       ├── artifacts/
│   │       ├── paper/
│   │       ├── admission/
│   │       ├── lifecycle/
│   │       └── review/
│   ├── extensions/
│   │   ├── pyproject.toml
│   │   └── src/
│   │       └── {{extension_package}}/
│   │           ├── strategies/
│   │           ├── data_sources/
│   │           ├── market_contexts/
│   │           ├── activation_policies/
│   │           ├── coordination/
│   │           ├── integrations/
│   │           └── resources/
│   │               ├── profiles/
│   │               ├── policies/
│   │               ├── rule_sets/
│   │               ├── period_specs/
│   │               └── calendars/
│   ├── schemas/
│   ├── tests/
│   │   ├── architecture/
│   │   ├── contracts/
│   │   ├── integration/
│   │   └── fixtures/
│   └── docs/
│       ├── adr/
│       ├── operations/
│       └── strategy-cards/
└── account-skeleton/
```

目录语义中容易被误读的三个：

- `admission/`：期间切分解析、metrics board 装配、RuleSet 编译与判定聚合、evaluation freeze；判定层是
  data-only，不读行情、不调 provider、不调用策略函数。
- `lifecycle/`：合法状态转移与批准记录的读写和验签。它只验证和记录，**不签发**决定。
- `coordination/` 与 `activation_policies/`：只承载项目侧的确定性可行性投影、净额化和启停策略。
  组合数值优化不属于生成项目（第 11 节），这两个目录不得出现优化器。

`src/{{core_package}}` 和 `extensions/` 是同仓库中的两个安装分发包：

- core 只定义稳定协议、运行机制和公共不变量；
- extensions 实现所有具体业务；
- extensions 可以依赖 core；
- core 在任何层级都不得 import 具体 extension 模块；
- workflow 通过协议和发现结果加载业务实现；
- 两个 wheel 都必须能在没有仓库源码路径的干净环境中安装和运行。

框架目录不是功能收容所。只有被两个以上业务实现使用、且不含具体策略 ID、路径或阈值的代码，才有资格进入 core。

## 8. 策略包规范

每个策略身份必须有且只有一个自包含 Python package：

```text
extensions/src/{{extension_package}}/strategies/
└── quality_rotation/
    ├── __init__.py
    ├── plugin.py
    ├── implementation.py
    ├── helpers.py                 # 可选，只允许本策略使用
    ├── cards/
    │   ├── v1.yaml
    │   └── v2.yaml
    ├── data_requirements/
    │   ├── v1.yaml
    │   └── v2.yaml
    ├── fixtures/
    └── tests/
```

约束如下：

- package 名对应一个稳定的 `strategy_id`；
- 同一策略的多个版本可以共存于同一 package；
- `plugin.py` 只暴露轻量描述符，不在 import 时读取数据、网络或运行状态；
- 实现必须通过 core 的策略协议返回项目级输出；
- 策略不得直接读取数据库、对象存储、环境变量或任意文件路径；
- 策略不得计算 fill、成本、最终收益、账本或修改准入状态；
- 策略之间不得 import 对方的私有模块；
- 策略业务规则、公式、池、Gate、参数或执行假设变化必须产生新版本；
- 多版本并存时必须精确指定版本，禁止隐式选择最大版本或 `latest`。

### 8.1 项目级输出契约

模板不能假设所有策略都输出 ETF 目标权重，也不能为所有可能性设计一个巨大 union。

生成项目时必须选择并固化一种项目级输出模型，例如：

- `target_portfolio`：策略返回目标持仓/权重意图；
- `signal_batch`：策略返回带时间、标的和置信度的标准化信号；
- 项目明确需要的另一种单一模型。

模板生成器据此创建项目本地的 `strategy_api` 契约。生成后，项目内所有策略都遵守它。若后来出现无法使用同一输出模型的方向，应新建项目，而不是把 core 扩成万能协议。

无论选择何种模型，公共不变量始终一致：策略表达“想要什么”，框架决定“能否做、如何成交、如何记账”，外部组合/资本层决定“是否批准和分配多少资本”。

### 8.2 自动发现

> 实现状态：**两个现有项目都没有实现这个机制**。`short-alpha-admission` 是扁平策略模块加集中
> `plugins/registry.py`；`etf-strategy-admission` 是每策略一个 wheel 加 entry point。因此本节是
> 模板的**目标机制**，不是已被生产验证的做法。它必须在 Batch 2 由 fixture 策略和 wheel contract
> test 证明可行；若在 Batch 5 的试生成中被证伪，应退回到“显式注册表 + 架构测试禁止手工遗漏”，
> 而不是保留一个没人用过的发现层。这与本文第 17 节“有第二个真实用例才抽象”是同一条原则。

目标机制是“注册一次 namespace，自动扫描直接子包”：

1. extension wheel 在 `pyproject.toml` 中注册一个策略 namespace；
2. core 只读取这个 namespace entry point；
3. core 使用标准包发现机制扫描 namespace 的直接子 package；
4. 每个子 package 暴露一个标准 `StrategyPluginDescriptor`；
5. core 建立 `(strategy_id, version)` 索引并拒绝重复项。

新增策略时只增加策略 package，不修改：

- core CLI；
- 集中 `registry.py`；
- 其他策略；
- extension 的 `pyproject.toml`。

发现只扫描直接子 package，避免把 `helpers`、测试或内部子模块误识别成策略。正式运行以安装模式发现为准；源码目录发现只用于开发，并必须有与 wheel 模式等价的 contract test。

### 8.3 描述符与资源

描述符至少包含：

- `strategy_id`；
- `strategy_version`；
- `api_version`；
- 实现 factory 的延迟加载位置；
- strategy card 资源；
- data requirements 资源；
- 兼容的输出模型；
- 可选的 capability 标签。

card 和 data requirements 必须通过 `importlib.resources` 读取，不能依赖仓库相对路径。资源接口应返回可从 wheel 或 zip 安装环境读取的对象。

source hash 按策略 package 计算。修改策略 A 不应改变策略 B 的代码哈希；运行 manifest 同时记录 extension 分发包哈希和本次实际使用的策略 package 哈希。

## 9. 框架与业务分层

### 9.1 core 拥有

- CLI 解析和公共退出码；
- 强类型配置模型、合并顺序和哈希算法；
- 策略、数据源、政策和集成协议；
- namespace 发现、重复检测和 API 兼容检查；
- run ID、锁、幂等、重试和原子发布；
- 公共数据切片与 PIT 防线；
- 策略输出验证；
- 执行、成本、会计和统一账本接口；
- artifact schema、manifest、索引和回放；
- workflow 的固定阶段顺序；
- review 的只读输入边界。

### 9.2 extensions 拥有

- 策略实现和版本化 strategy card；
- 数据需求和具体数据源适配；
- 市场状态、交易日和资产特有规则；
- Gate、风险阈值、准入政策和复评指标；
- broker、通知、对象存储等外部集成；
- 声明式运行 profile、policy 和 calendar；
- 组合发布适配和项目特有解释字段。

### 9.3 依赖方向

```text
quant-core
    ↑
project core contracts ← project extensions
    ↓                         ↓
workflow → discovery/protocols → strategy/data/policy plugins
    ↓
intent or signal → risk projection → execution → accounting
    ↓
immutable artifacts → reconciliation → review → external decision
```

禁止反向依赖：

- core 不得知道具体 extension 包名；
- contracts 不得 import workflow、execution 或 review；
- strategy 不得 import execution、accounting、review 或 activation；
- review 不得重新执行 strategy；
- decision 只能读取 review artifact，不能绕过 review 读取策略内部状态。

## 10. 统一 CLI

新模板默认只提供五个公共命令：

```text
{{cli_name}} daily
{{cli_name}} admission
{{cli_name}} data-refresh
{{cli_name}} paper
{{cli_name}} review
```

语义如下：

- `daily`：唯一允许被生产 scheduler 调用的日常编排入口；
- `admission`：执行技术准入、版本验证和必要的候选评估，不授予资本；
- `data-refresh`：显式生成或验证不可变数据发布；
- `paper`：对精确组合发布执行 paper 链路；
- `review`：只读取账本、DailyPnL 和审计产物完成复评。

约束：

- 五个命令平级，不再提供 `ops/*`、`tools/*` 或同义旧入口；
- 命令模块只处理参数、依赖装配和退出，不包含业务流程；
- workflow 是唯一阶段排序位置；
- 候选和正式策略不能分裂为两套命令；
- `--plan` 必须对业务数据和状态目录零写入；
- `--set key=value` 只覆盖 schema 中明确允许的字段，未知字段和类型错误直接失败；
- 每个命令支持精确日期、精确版本和机器可读输出；
- 公共命令集合需要 contract test，防止旧入口重新长出来。

### 10.1 `admission` 的第二层动词

五个平级命令指的是**顶层入口**的数量，不是说准入只需要一个动作。`etf-strategy-admission`
当前有约三十个子命令，其中相当一部分是准入和治理必需的动词。模板把它们收进 `admission`
的第二层，而不是丢弃：

| 第二层 | 职责 | 副作用 |
|---|---|---|
| `admission evaluate` | 装配 metrics board、编译 RuleSet、产出三轨结论与决策台账 | 写不可变 run |
| `admission freeze` | 生成/校验 evaluation freeze 记录 | 写不可变记录，已存在则要求逐字节一致 |
| `admission lockbox` | 揭盲封存期并登记一次性使用 | 写不可变记录 |
| `admission verify` | 验证证据包、依赖锁、注册表锁、信号等价性与资源哈希 | 只读 |
| `admission approve` | 记录并验签外部批准，执行生命周期状态转移 | 写批准记录，**不签发决定** |
| `admission ledger` | 导出决策台账与延后门槛清单 | 只读 |

约束：

- 第二层动词只允许在 `admission` 之下，不得提升为新的顶层命令，也不得散落到 `ops/`、`tools/`；
- 只读动词（`verify`、`ledger`）必须真的零写入，与 `--plan` 同级受测；
- `approve` 是唯一可以改变生命周期状态的入口，且必须校验签名与有效期；判定结果本身永不自动改状态；
- 每个第二层动词的语义由[策略准入框架（项目侧）](strategy-admission-framework.md)定义，本文只固定 CLI 形状。

建议统一日运行状态和退出码：

| 状态 | 含义 | 退出码 |
|---|---|---:|
| `COMPLETE` | 所有要求阶段完成 | 0 |
| `SKIPPED` | 非交易日或幂等命中，无需重复执行 | 0 |
| `FAILED` | 未预期异常或内部错误 | 1 |
| `BLOCKED` | 输入、批准、数据、PIT、风险或会计硬错误 | 2 |
| `DEGRADED` | 主结果可用，但非关键后置能力失败 | 3 |

策略局部状态与 run 状态分开，例如 `READY`、`NO_SIGNAL`、`NO_REBALANCE`、`DATA_BLOCKED`、`FAILED`。局部状态不能直接修改项目或资本层的生命周期状态。

## 11. 候选、观察和正式策略统一

统一不是把不同角色混成没有边界的集合，而是让它们使用同一份策略目录、同一套发现机制和同一条运行主链。

外部组合发布应精确列出：

- 策略 ID 和版本；
- 角色：`active`、`candidate`、`observe` 或 `disabled`；
- 分配或 paper 权重；
- 生效区间；
- 决策产物 ID、版本、哈希和批准信息。

角色不是独立词汇，它必须与平台 `AdmissionDecision.project_state`
（`VALIDATED`/`PAPER`/`ACTIVE`/`PAUSED`/`RETIRED`）、证据等级 E4–E6、项目生命周期状态和
G0–G7 阶段一一对应。唯一映射表在[策略准入框架（项目侧）](strategy-admission-framework.md)
第 4 节，生成项目不得再发明第五套状态词汇。

批准的校验不是“存在即可”：按[跨仓库约定](repo-conventions.md)第 10 条，准入决定和资本发布
除哈希外必须带 `signer_id`、`key_id` 和签名；项目只验签、不签发。批准带有效期，**过期后不得
增加风险敞口**，运行链路必须以 `BLOCKED` 处理，不能沿用上一次批准。

项目本身只能：

- 校验发布和批准；
- 判断策略在技术上是否可运行；
- 计算项目内风险投影；
- 在违反硬限制时拒绝或收缩执行；
- 按同一口径记录策略贡献和组合结果。

项目本身不能：

- 根据自己回测收益把 candidate 自动提升为 active；
- 绕过外部批准增加资本；
- 在风险检查中重新优化并把资本转给另一个策略；
- 运行组合数值优化器（优化归平台/组合决策层所有）；
- 为 candidate 建造第二套隐含生产账本。

多策略项目还必须回答“新策略在现有组合之上增加了什么”。相似性治理分四层（入库前只阻止确定性
重复、评估前建立相似性板、组合决策层消费分类、运行后用实际 PnL 校正），边际证据的最低集合和
分类枚举见[策略准入框架（项目侧）](strategy-admission-framework.md)第 10 节。**入库层不得因
历史 Sharpe 或 PnL 相关性删除候选。**

统一组合建议使用显式版本，例如 `unified_portfolio_v1`。正式执行和 paper 可以拥有不同 mode，但必须来自同一个组合声明和同一个策略 catalog，差异记录在 run config 和 manifest 中，而不是分叉代码。

## 12. 配置设计

### 12.1 配置分层

模板采用四层配置：

1. **框架默认值**：core 中的强类型、保守默认值；
2. **业务声明文件**：extensions resources 中受版本控制的 profile、policy 和 calendar；
3. **环境值**：路径、凭证引用、部署实例和外部 endpoint；
4. **CLI 覆盖**：单次运行的日期、mode 和 schema 允许的少量覆盖。

优先级固定为：

```text
core defaults < named business profile < environment < CLI flags/--set
```

业务配置优先使用 YAML 或 JSON 等声明式文件。算法、条件分支和动态发现不应伪装成配置；需要代码的部分放在有版本的业务插件中。

### 12.2 “配置写死成文件”的准确含义

“写死”指：

- 文件进入版本控制；
- 有 schema、版本、owner 和适用范围；
- 正式运行使用已知名字选择，不能随意传入陌生路径；
- 解析后得到完整强类型对象；
- 规范化为 canonical JSON 并计算稳定哈希；
- manifest 同时保存配置来源、原始文件哈希和最终解析值；
- 任何覆盖都可追溯，未知键、错误类型和未解析变量直接失败。

它不指把密钥、机器路径、日期或临时 run ID 提交进仓库，也不指用大量 Python if/else 隐藏策略版本。

### 12.3 参数归属

- 改变策略结果的公式、池、Gate、参数和调仓规则属于 strategy release，变化必须升版本；
- 改变数据定义、复权、PIT 或质量规则属于 data contract/release，变化必须升版本；
- 改变执行价、滑点、费用和会计规则属于 execution/accounting policy，变化必须升版本；
- 改变准入阈值属于 RuleSet，变化必须产生新的 `rule_set_id`；改变指标口径属于 `metrics_version`；
  两者分开版本化，且**只能在评估开始前收紧，不得在看到结果后放宽**；
- 改变样本切分属于 `period_spec`，变化必须升版本；边界交易日的归属显式声明，lockbox 区间只能向后推移；
- profile 只选择精确版本、角色、日期范围和运行 mode，不定义新算法；
- 凭证只通过环境或 secret manager 注入，不进入 profile 和 artifact 明文。

准入相关配置的完整规则（RuleSet 结构、双阈值、门槛延后的声明与到期）见
[策略准入框架（项目侧）](strategy-admission-framework.md)第 8、9 节。

## 13. 数据与插件边界

数据层按以下顺序工作：

```text
strategy data requirements
        ↓
requirements union by selected releases
        ↓
provider fetch → normalize → validate → PIT check
        ↓
immutable data release
        ↓
bounded data view passed to strategy
```

core 定义数据源协议和发布协议，extensions 中的 provider package 负责具体来源。策略只能读取已经由框架裁剪的、满足 as-of 边界的数据视图。

数据至少区分：

- 策略必需数据：缺失时阻断对应策略；
- 组合/风险必需数据：缺失时阻断整个 run；
- review 数据：可以在主结果完成后补充，但必须明确是否导致 `DEGRADED`；
- 展示数据：不得影响策略、会计或准入结论。

provider、market context、activation policy 和 integration 可以使用与策略相同的轻量描述符模式，但不要一开始为所有目录建立复杂插件系统。只有出现第二个可替换实现时才启用自动发现；单实现先使用显式依赖注入。

## 14. 不可变产物、幂等和回放

正式 run 目录建议至少包含：

```text
runs/<trade_date>/<run_id>/
├── manifest.json
├── run_plan.json
├── resolved_config.json
├── preflight_report.json
├── inputs/
├── strategy_outputs/
├── execution/
├── accounting/
├── admission/
│   ├── evaluation_freeze_record.json
│   ├── period_spec.json
│   ├── rule_set.json
│   ├── metrics/
│   ├── decision_ledger.csv
│   └── evidence_package.json
├── lifecycle/
│   └── approvals/
├── review/
└── receipts/
```

必须遵守：

- 先写 staging，再用原子操作发布完整 run；
- 已存在的完整 run 不覆盖；
- 同一幂等键只能对应一个已发布结果；
- 人类浏览可以有索引，正式输入不能使用 `latest`；
- review 只能读取已发布账本和 DailyPnL；
- decision 只能读取已发布 review artifact；
- 任何重跑都生成新 run 或明确命中原 run，不在原目录静默修改。

默认幂等键至少包含：

```text
trade_date
+ resolved_config_hash
+ portfolio_release_hash
+ portfolio_approval_hash
+ selected_strategy_package_hashes
+ data_release_identity
```

准入运行另外必须把评估身份并入幂等键，否则同一天用两套不同阈值跑出的结论会命中同一个键、
互相覆盖：

```text
+ rule_set_id + rule_set_hash
+ metrics_version
+ period_spec_hash
+ base_portfolio_identity
```

这几项与 `evaluation_freeze_record.freeze_id` 的输入一致；换句话说，**准入运行的幂等键必须
包含 `freeze_id`**。RuleSet、指标口径、样本切分或基准组合任一变化，都必须产生新的不可变 run。

manifest 至少记录：

- CLI、core 和 extension 分发包版本及 wheel 哈希；
- `quant-core` 版本和分发哈希；
- 精确策略 ID、版本、API 版本和 package source hash；
- strategy card、data requirements 和 policy 哈希；
- 解析后的完整配置及哈希；
- 数据发布身份和 as-of 时间；
- 外部组合发布、批准和签名/哈希；
- 阶段状态、起止时间、输入输出文件哈希；
- 执行、成本和会计版本；
- 最终状态、退出码和失败原因。

准入运行的 manifest 还必须记录：

- `freeze_id` 与完整 evaluation freeze 记录；
- `rule_set_id`、RuleSet 哈希和 `metrics_version`；
- `period_spec` 版本与哈希，以及本次是否揭盲 lockbox；
- `base_portfolio` 身份（边际贡献所参照的基准组合）；
- 三轨结论（`engineering_status`、`data_status`、`admission_decision`）与 `reason_codes`；
- 引用的批准 `decision_id`、生效区间和有效期；
- 本次生效的门槛延后声明及其到期时间。

## 15. `quant-core` 与跨项目边界

生成项目只允许通过正常包管理依赖固定版本 `quant-core`：

```toml
dependencies = [
  "quant-core==<approved-version>",
]
```

要求：

- 不允许 editable install 相邻 `quant-core` 工作树；
- 不允许 `sys.path` 修改、`PYTHONPATH` 注入或相对路径 import；
- lockfile 和 manifest 记录精确版本及分发哈希；
- 正式验证必须从构建后的 wheel 安装；
- 新公共能力先在业务项目中被至少两个真实调用方证明稳定，再提议进入 `quant-core`；
- 进入 `quant-core` 的只能是无状态、无业务 ID、无运行 I/O 的纯计算或基础类型；
- 未被 `quant-core` 接受的能力留在项目本地，不能另建一个项目间共享的隐形 common 包。

生成项目之间同样禁止 import。即使两个项目短期存在少量重复代码，也优先保持独立；只有稳定、无业务含义的最小部分才有资格上收 `quant-core`。

## 16. 模板复制和生成机制

建议提供一个仅用于开发期的轻量生成器，例如：

```text
python scripts/scaffold_strategy_project.py \
  --project-id new_direction \
  --package new_direction_admission \
  --extension-package new_direction_extensions \
  --cli new-direction-admission \
  --output ../new-direction-admission \
  --strategy-output target_portfolio
```

生成器只做以下工作：

- 校验命名和目标目录为空；
- 复制模板并替换有限占位符；
- 根据选定输出模型生成一个明确的项目本地协议；
- 写入 `template-origin.json`；
- 删除不适用的可选样例；
- 运行格式、安装和 smoke test；
- 输出后续人工清单。

`template-origin.json` 建议包含：

- template 名称和版本；
- investment-platform commit；
- 生成时间；
- 生成参数；
- 初始文件清单和哈希；
- 选定的 contract variant。

该文件只用于追溯，不建立更新通道。模板不得生成对 `investment-platform` 的包依赖、git submodule 或运行时文件引用。

模板升级采用“公告 + 可选补丁”的方式：

- 安全或正确性修复形成明确 advisory；
- 已有项目自行评估、移植、测试和发布；
- 不运行跨仓库自动同步；
- 不要求老项目仅为目录一致而重构稳定代码。

## 17. 模板中的最小可执行样例

`strategy-project` 必须可运行，但不能复制一个完整生产系统。初始模板只包含一条最小纵向链路：

- 一个 fixture 数据源；
- 一个 fixture 策略 package；
- 一个 fixture 组合发布和批准（含 fixture 签名，标注为不可用于真实验签）；
- 一个 fixture `period_spec` 和一个 fixture RuleSet（含成对阈值和一个中间区间样例）；
- `daily --plan`；
- 一次 paper run；
- 最小执行、成本、会计和 DailyPnL；
- 一次 `admission evaluate`，产出 evaluation freeze、决策台账和证据包；
- 一次只读 review；
- 完整 manifest 和回放测试（含只用已落盘 board 与 RuleSet 的判定重放）。

样例业务必须明显标为 fixture，不能使用看似真实的策略名称、收益门槛或生产账户。新项目创建后应替换 fixture，而不是在其上堆叠真实业务。

模板代码遵守“有第二个真实用例才抽象”的原则：

- 不预建万能 Engine/Manager；
- 不预建未使用的 broker 或云服务适配；
- 不预建所有资产类别的费用模型；
- 不为假设中的未来策略增加开关；
- 不保留无调用方的兼容层。

## 18. 测试与质量门槛

### 18.1 架构测试

- core 源码不得 import extension 的具体模块；
- 策略不得 import execution、accounting、review、activation；
- 策略之间不得跨 package import 私有实现；
- 不得存在 `sys.path`、`runpy`、相邻仓库路径或 editable-only 加载；
- CLI 只能暴露约定的五个公共命令；
- 新增策略 package 不需要修改集中映射。

### 18.2 发现和打包测试

- 源码模式和 wheel 安装模式发现结果一致；
- 重复 `(strategy_id, version)` 必须失败；
- API 版本不兼容必须在运行策略前失败；
- resource 在 wheel/zip 环境可读取；
- 修改策略 A 后，策略 B 的 package hash 不变；
- clean venv 不依赖仓库 cwd 也能运行五个 CLI 命令。

### 18.3 配置测试

- 相同语义产生相同 canonical config hash；
- 未知 profile、字段或错误类型失败；
- `--set` 只能覆盖 allowlist；
- `--plan` 不创建业务状态目录、不写数据、不发外部请求；
- manifest 能还原每一层配置来源。

### 18.4 业务与审计测试

- PIT 边界、交易日和数据缺口均有失败用例；
- 策略输出满足 schema、确定性和数值边界；
- 订单、成交、成本、现金、持仓和 DailyPnL 可对账；
- 硬错误不能被收益 Gate 覆盖；
- review 不调用策略和数据抓取；
- 同一幂等键不会产生两个不同的完整 run；
- 已发布 run 不可覆盖；
- 回放使用 manifest 精确身份，不使用 `latest`。

### 18.5 准入测试

以下用例的完整清单在[策略准入框架（项目侧）](strategy-admission-framework.md)第 16 节，模板必须
自带可运行的最小版本：

- 单项检查在 promote/reject 两侧和中间区间分别产出 `PASS`/`REJECT`/`WATCH`；
- 聚合 fail-closed：`BLOCKED` 优先于 `REJECT`，未知值一律 `DataBlocked`；
- 收益全部达标但存在 PIT 违规时仍然阻断；
- `data_`/`pit_`/`engineering_`/`equivalence_`/`governance_` 域的门槛延后声明被拒绝；
- 被延后项最高只能进入 `observe`，过期延后自动转 `Reject`；
- 同一 `(strategy_id, version, period_spec)` 二次揭盲 lockbox 失败；
- `rule_set_id`、`metrics_version`、`period_spec`、`base_portfolio` 任一变化都产生新 `freeze_id`；
- 同 `freeze_id` 写入不一致内容时失败而不是覆盖；
- 判定重放：只用已落盘的 metrics board 与 RuleSet，脱离数据环境重跑得到逐字节相同的决策台账；
- 非法生命周期转移、无批准记录的转移、引用不存在 `freeze_id` 的批准、过期批准下增加敞口，全部失败。

### 18.6 模板自身测试

CI 每次至少生成两个不同命名的临时项目，并完成：

1. 占位符残留扫描；
2. core 和 extension wheel 构建；
3. clean venv 安装；
4. CLI help 和 `daily --plan`；
5. fixture paper run 和 review；
6. fixture `admission evaluate` 与判定重放；
7. 架构测试；
8. 不可变产物与回放测试。

模板未通过“生成后验证”时，不得只凭模板仓库自身测试宣布可用。

## 19. 可观测性与运维

模板统一事件字段，不统一具体监控平台。日志至少包含：

- `project_id`、`trade_date`、`run_id`、`stage`；
- portfolio release/approval identity；
- strategy ID/version；
- data release identity；
- config hash；
- status、reason code 和 elapsed time。

日志不得包含密钥、完整账户凭证和未经处理的个人信息。

告警按责任区分：

- 输入/批准错误：组合发布或运营 owner；
- 数据/PIT 错误：数据 owner；
- 策略输出错误：策略 owner；
- 执行/会计错误：项目运行 owner；
- 通知失败但主产物完整：`DEGRADED`；
- 审计边界无法证明：`BLOCKED`。

模板应生成 `docs/operations/CURRENT_STATE.md`，只记录真实已完成能力、当前版本和验证证据，不把目标状态写成已完成。生命周期、交易时点、会计或准入门槛变化必须增加 ADR。

## 20. 安全、权限和外部副作用

- `--plan`、schema validation 和 discovery 不得触发网络、写业务数据或发送通知；
- paper 与 live 使用显式 mode，不从目录名或环境猜测；
- live 必须校验外部批准、允许的账户和生效区间；
- broker、对象存储和通知适配使用最小权限凭证；
- 外部写入先生成本地 intent/receipt，再执行并保存幂等键；
- 重试只允许用于已知幂等操作；
- review 和报告默认只读；
- 模板、fixture、测试和文档不得包含真实 endpoint、账户或 token。

## 21. 版本与兼容策略

需要分别版本化：

- template version；
- core package version；
- extension distribution version；
- strategy API version；
- strategy ID/version；
- data contract/release version；
- admission rule set version（`rule_set_id`）；
- admission metrics version（`metrics_version`）；
- period spec version；
- execution、cost 和 accounting policy version；
- artifact schema version；
- portfolio release/approval version。

兼容原则：

- 模板版本只描述创建时来源，不要求生成项目追随；
- core 对不兼容 contract 采用显式 API 大版本；
- artifact reader 可以向后读有限旧版本，writer 只写当前版本；
- 策略新版本不覆盖旧 card、数据需求或 fixture；
- 删除旧版本前必须确认没有正式 run、回放或 review 依赖它；
- RuleSet 与 metrics 版本只增不改：阈值或口径变化产生新版本，旧结论保持原样，不追溯覆盖；
- 兼容代码必须有移除条件和测试，不能永久积累。

## 22. 与现有项目的落地关系

### 22.1 short-alpha

short-alpha 应作为 CLI、配置解析、统一组合、workflow 和 artifact 设计的首要参考，但不要求为了模板立即再次重构。

后续若继续整理，可按独立批次：

1. 为当前行为建立完整 contract/golden tests；
2. 把扁平策略迁为自包含 package；
3. 引入 namespace 一次注册和 package 自动发现；
4. 删除集中策略 registry；
5. 证明 wheel 安装、CLI 和历史行为等价；
6. 把期间切分从证据文档提取为版本化 `period_spec`，把阈值收进版本化 RuleSet；
7. 为门槛延后补上 owner 与到期，并对接平台 `AdmissionDecision`，退役自有准入状态。

这个迁移不是模板建设的前置条件，模板也不能直接 import short-alpha。

### 22.2 ETF

ETF 应作为策略 bundle、精确版本、资源随包和 intent 边界的参考，同时是**准入规则、evaluation
freeze 和生命周期状态机的首要参考**（见第 3.3 节）。现有策略单独 wheel 的方案可以继续保留，
不要求机械合并。

对未来模板只吸收其契约，不复制：

- `analysis_v2` 依赖；
- ETF 专属池、调仓、成交或数据假设；
- 已有运行兼容层；
- 每策略一 wheel 作为强制默认值。

### 22.3 investment-platform

`investment-platform` 负责：

- 维护模板目录、设计文档、生成器和模板测试；
- 发布 template version 和变更说明；
- 维护跨项目最小 conventions；
- 判断能力是否成熟到进入 `quant-core`；
- 提供安全/正确性 advisory；
- 作为平台治理层（L4）**签发** `AdmissionDecision`、`PortfolioRelease` 和资本分配，登记
  `EvidenceRef`，并汇总跨账户风险——见[跨账户资本协调与组合发布](portfolio-coordination.md)。

`investment-platform` 不负责：

- import 或调度生成项目；
- 持有生成项目的运行配置、市场数据、账本和内部产物；
- 强制升级已生成项目；
- 充当跨策略运行框架；
- 生成账户内部的信号、订单或成交。

这里要区分两件容易混淆的事：**平台不持有项目的运行配置和账本，但平台是唯一能签发准入决定和
资本发布的一方。** 项目产出证据包，平台签发带签名和有效期的决定；项目只验签、不签发。接口
细节见[策略准入框架（项目侧）](strategy-admission-framework.md)第 12 节。

## 23. 实施批次

### Batch 0：设计与边界冻结

- 接受本文档与[策略准入框架（项目侧）](strategy-admission-framework.md)；
- 确认 `strategy-project` 名称、适用 Gate 和非目标；
- 为与既有“一个生产策略/账户”表述的关系增加一份决定记录，放在 `docs/architecture/`
  （本仓库当前没有 `docs/decisions/`；生成项目内部的 `docs/adr/` 是项目自己的目录，
  不要求平台与之同构）；
- 在 `templates/README.md` 建立模板选择表；
- 在 `README.md` 的文档入口登记两份新文档。

完成标准：用户能根据当前 Gate 和运行需求唯一选择模板，并且知道准入规则去哪份文档查。

**状态：完成。** 见[决定记录 0001](decision-0001-multi-strategy-per-project.md)、
[`templates/README.md`](../../templates/README.md)。

### Batch 1：生成器与空骨架

- 新建 `templates/strategy-project/`；
- 实现有限占位符生成器和 `template-origin.json`；
- 生成 core/extension 双 wheel；
- 建立 AGENTS、CURRENT_STATE、ADR 和 schema 目录；
- 建立 clean venv smoke test。

完成标准：两个不同名字的项目都能生成、构建、安装，且无占位符残留。

**状态：完成。** `scripts/scaffold_strategy_project.py` 已实现；
`scripts/check_template_generation.py` 每次生成两个不同命名、不同输出模型的项目并验证无占位符
残留。

### Batch 2：契约、发现与策略包

- 实现最小 strategy API；
- 实现 namespace 一次注册和直接子包扫描；
- 提供一个 fixture strategy package；
- 实现资源读取、重复版本和 API 兼容检查；
- 加入架构与 wheel contract tests。

完成标准：新增第二个策略只增加一个 package，其他文件零修改。

**状态：完成。** namespace 发现、重复检测、API 兼容检查、wheel/源码模式一致性均有测试；
新增策略只需在 `strategies/` 下加一个带 `plugin.py` 的子包。

### Batch 3：配置与统一 CLI

- 实现强类型配置、声明式 profile、严格覆盖和稳定哈希；
- 实现五个平级 CLI 和统一退出码；
- 实现 `daily --plan` 零副作用验证；
- 固化 command → workflow 的薄层边界。

完成标准：CLI surface、配置来源和只读 plan 均有 contract test。

**状态：完成。** 四层配置合并、`--set` allowlist、稳定哈希、五个命令加 `admission` 六个
第二层动词、`--plan` 零写入均已实现并测试。

### Batch 4：最小纵向运行链

- fixture data release 和 PIT 检查；
- strategy output → risk → paper execution → accounting；
- DailyPnL、review 和 immutable manifest；
- staging、锁、幂等和回放。

完成标准：生成项目在干净环境完成一条可对账、可重放的 fixture 链路。

**状态：完成。** fixture data release、PIT 检查、strategy→risk→execution→accounting→DailyPnL、
staging/原子发布/幂等键/回放均已实现并测试；已知简化（不跨 run 结转持仓）记录在生成项目的
`docs/operations/CURRENT_STATE.md`。

### Batch 5：准入、冻结与生命周期

- 实现 `period_spec` 与版本化 RuleSet 的加载、深合并和 canonical 哈希；
- 实现 data-only 判定层、六值单项结果和 fail-closed 聚合；
- 实现 evaluation freeze 的生成、去重和不可覆盖写；
- 实现三轨结论、reason code 词表和决策台账导出；
- 实现门槛延后的事先声明、域限制和到期转 `Reject`；
- 实现生命周期状态机、批准记录读写与验签；
- 实现 `AdmissionEvidencePackage` 导出，字段满足 `EvidenceRef` 必填项；
- 补齐第 18.5 节的准入测试。

完成标准：fixture 策略能走完“评估 → 冻结 → 证据包 → 批准记录 → 状态转移”，判定可脱离数据
环境重放，且项目无法在没有批准记录的情况下改变生命周期状态。

**状态：完成。** `period_spec`/RuleSet 版本化加载、六值判定与 fail-closed 聚合、evaluation
freeze（含 `profile_sha256`、`dependency_lock_sha256`）、三轨结论与 reason code、门槛延后
（allowlist 域 + 到期）、11 态生命周期与签名批准、`AdmissionEvidencePackage` 均已实现并测试。

### Batch 6：项目试生成和收敛

- 用模板创建两个临时、不同输出模型的测试项目；
- 记录需要删减或修改的模板代码；
- 删除没有第二个真实用例的抽象；
- 固化 v1.0 模板和使用指南。

完成标准：模板不依赖 ETF、short-alpha 或 investment-platform 源码，也没有为单一项目特例新增开关；
第 8.2 节的自动发现机制要么被两个试生成项目证明可行，要么被替换为显式注册表加架构测试。

**状态：完成。** `scripts/check_template_generation.py` 生成 `target_portfolio` 与
`signal_batch` 两种输出模型的项目，各自独立建 venv、装 wheel、跑通 pytest/ruff/CLI/fixture
链路/准入链路。namespace 发现机制被两次独立生成证明可行，未发现需要退回显式注册表的理由；
试生成中发现的四处模板缺陷（`__pycache__` 污染哈希、release 嵌套路径查找、pandas 提前导入、
准入未捕获的数据异常）已直接修入模板本体，记录在生成项目的 CURRENT_STATE.md。

## 24. 验收清单

模板 v1.0 只有同时满足以下条件才可发布：

- [x] `research-objective`、`strategy-project`、`account-skeleton` 的用途和 Gate 无重叠歧义
  （见 [`templates/README.md`](../../templates/README.md) 选择表）；
- [x] 生成项目不依赖 `investment-platform` 运行（生成后只依赖 `quant-core`，试生成在独立 venv 中
  完整跑通验证）；
- [x] 生成项目之间无 import，唯一平级依赖是固定版本 `quant-core`；
- [x] core 不 import extension，策略不进入执行/会计/review（`tests/architecture/test_layering.py`）；
- [x] 每个策略是自包含 package，新增策略无集中 registry 修改（namespace 发现，无集中 registry）；
- [x] 五个公共 CLI 命令固定，`daily` 是唯一 scheduler 入口；
- [x] candidate/active 由同一组合发布选择，不分裂主链（`daily`/`paper` 共用同一 workflow）；
- [x] 配置声明文件有 schema、版本、稳定哈希和完整来源（四层合并 + `config_sha256` + `sources`）；
- [x] `--plan` 经测试为零业务副作用（`check_template_generation.py` 显式断言 `var/` 未被创建）；
- [x] 精确策略版本、配置、数据和代码哈希进入 manifest（含 `api_version`、`output_model`、card 与
  data requirements 哈希、core/extensions/`quant-core` 的**实际安装版本**）；**批准身份尚未进入
  `daily` manifest**——fixture 链路没有外部 `PortfolioRelease`/批准，批准身份目前只出现在
  `lifecycle/approvals/` 与准入证据包中，接入真实组合发布时必须补进 manifest；
- [x] 正式输入不使用 `latest`，完整 run 不覆盖（`find_release_for` 按 PIT 精确匹配并拒绝歧义；
  `RunConflictError`）；
- [x] hard data/PIT/execution/accounting 错误不可被收益覆盖（准入判定 fail-closed，硬错误短路）；
- [x] wheel clean-install、资源读取、CLI、fixture run 和 replay 全部通过（两个独立命名/输出模型
  的生成项目各自验证）；
- [x] 模板中无真实业务参数、凭证、账户、路径和生产数据（fixture 全部显式标注、测试签名密钥明确
  标注为不安全占位）；
- [x] CURRENT_STATE 只描述真实能力，重大语义变化有决定记录（见生成项目
  `docs/operations/CURRENT_STATE.md` 与[决定记录 0001](decision-0001-multi-strategy-per-project.md)）。

准入相关（与[策略准入框架（项目侧）](strategy-admission-framework.md)第 16.2 节共同生效）：

- [x] 工程、数据、经济三轨结论分开产出，项目不能自签生命周期状态或资本授权（`admission approve`
  只验证外部签名并记录，不生成签名）；
- [x] 角色、`project_state`、生命周期状态、G/E 等级只有一张映射表，项目未发明新词汇（见
  [策略准入框架（项目侧）](strategy-admission-framework.md)第 4 节；模板的 11 态生命周期直接
  复用该表右侧一列）；
- [x] 每项检查有成对阈值和中间区间，聚合 fail-closed 且有测试；
- [x] `reason_codes` 是登记过的稳定枚举，决策台账可机器查询（`admission/reason_codes.py` +
  `decision_ledger.csv`）；
- [x] `period_spec` 与 RuleSet 是版本化文件，阈值放宽只能通过新 `rule_set_id`；
- [x] `freeze_id` 覆盖 card/profile/ruleset/metrics/period/依赖/数据快照/基准组合，且不可覆盖写
  （`dependency_lock_sha256` 取自当前环境已安装版本，不是独立锁文件机制——见生成项目
  CURRENT_STATE 的已知简化）；
- [x] 准入运行的幂等键包含 `freeze_id`（准入产物以 `freeze_id=` 目录发布，重复输入命中同一
  `freeze_id` 而不是生成新目录，等价于把 `freeze_id` 作为幂等键）；
- [x] 门槛延后只能事先声明、只覆盖经济类门槛、带 owner 与到期、可统计（`declare_deferral` +
  `active_deferred_gates` + `expired_deferrals`；`NonDeferrableGateError` 拒绝非 allowlist 域）；
- [x] 生命周期转移合法性受测，每次转移有签名批准与有效期，过期批准不得增加敞口；
- [x] 判定可脱离数据环境重放，证据包满足 `EvidenceRef` 必填项（缺项时 `effective_evidence_level`
  强制降级为 `O-` 前缀）。

## 25. 最终原则

这套模板体系追求的不是“写一次，所有项目共同运行”，而是：

> 把正确的工程习惯复制到每个新项目，然后让项目只为自己的目标负责。

框架稳定在项目内部，业务变化进入自包含插件；策略只表达信号或目标，运行框架负责可信执行和记账，外部决策层负责资本授权。目录和契约统一，代码和发布独立；允许少量有意重复，拒绝跨项目隐性耦合。

当某项抽象不能让生成项目更小、更清楚、更容易审计时，它就不应进入模板。
