# quant-core 公共 utils 与模板运行机制：详细设计

- 日期：2026-09-16
- 边界决策：已确认；实现状态：待迁移，本文不代表代码已经切换。
- 范围：quant-core、strategy-project 模板、ETF/SAA 本地加载入口。
- 本文在 runtime 归属问题上取代 quant-core ADR-0007 的例外设计；原 ADR 在代码切换时标记 Superseded，保留历史。

## 1. 决策与非目标

`quant-core` 是独立安装、固定版本的公共量化 utils，不是平台内核。它只拥有可独立验证的计算函数、不可变计算参数/结果和显式状态转换算法。无 I/O 是必要条件，不是充分条件：策略身份、准入回执、加载和执行协议即使不做 I/O，也不属于 utils。

`investment-platform/templates/strategy-project` 拥有可复制的项目机制样板。生成后，代码属于生成项目，不通过 import 或运行时依赖回到 investment-platform。本文迁移的是 `quant_core.runtime` 的职责，不是把整个 quant-core 放进 templates。

不新增 shared-runtime 包，不创建跨项目 Engine/Registry，不统一 ETF/SAA 请求和结果，不复制整个模板覆盖已有项目，不改策略公式、账户规则、成交或会计语义。不将 G5 模板机制加入 G0–G4 的简单研究项目。

## 2. 核心项目关系

以下是目标业务职责链，不表示所有接线已经存在：

| 项目 | 独立职责 | 对外关系与当前缺口 |
|---|---|---|
| quant-data-platform | 数据采集、规范化、PIT、质量、不可变快照 | 提供数据产物；到 factor-compute 的字段/面板适配仍需落实 |
| factor-compute | 因子规格与计算 | 消费标准输入，提供因子结果；provider-backed 字段声明不等于已实现计算 |
| qsearch | 因子/策略发现与样本外验证 | 向组合决策提供研究证据；与 FPE 重叠的生产职责需另行收敛 |
| factor-portfolio-engine（FPE） | 股票目标组合决策和不可变发布 | SAA 消费其发布/批准文件；不成为 ETF 的强制上游 |
| short-alpha-admission（SAA） | 股票消费者接入、paper 与账户语义 | 本地验证策略/产物，拥有自己的运行协议 |
| etf-strategy-admission（ETF） | ETF 目标、再平衡、paper 与账户语义 | 独立闭环；现存 analysis_v2 依赖另批替换 |
| investment-platform | 研究规范、证据、批准、资本协调和模板 | 通过文档/产物/批准协作，不提供各项目运行所需的中央服务 |

主链可以概括为：数据 → 因子 → 研究证据 → 股票组合发布 → SAA；ETF 是独立策略业务链。平台横向管理证据与政策。具体接口是否接通，以消费者契约测试为准。

quant-core 不进入上述业务链，只在代码依赖清单中出现：各项目按需调用，不能为了架构整齐强迫所有项目安装它。analysis_v2 定位为历史实现和迁移对照来源，不扩展为新的共同内核。

## 3. 当前实现与差距

已检查以下本地实现：

- quant-core 的 `runtime/kernel.py` 与 `runtime/receipts.py`：双回执 PASS/身份检查、loader 调用、异常包装；没有验证回执来源、运行环境或实际加载代码是否匹配摘要。
- 模板 `contracts/bundle.py`：已有 BundleValidationReceipt、静态字段检查和 bundle_digest 计算；继续作为唯一静态契约实现，不复制第二套。
- 模板 `discovery/namespace.py`：发现时校验 Bundle，但公开 `load_implementation(descriptor)` 可脱离校验结果直接调用。
- 模板 `workflows/daily.py`：静态发现后直接加载并 generate，尚无消费者集成回执门禁。
- 模板策略协议是 `generate(view, params)`，不是 core runtime 的两参数 callable；不能直接套用后者强改协议。
- ETF/SAA 本地 `runtime.py` 目前仅转发到 quant_core.runtime，且这些文件及测试存在未跟踪改动；不等于已经接入真实主工作流。
- 模板 namespace 和 plugin 发现使用 Python import；所谓“静态”目前只意味着不显式加载 implementation，不是对不可信 Python 的安全沙箱。

因此迁移必须包含实际调用点收口，不能只改 import 后宣告完成。

## 4. 职责与文件落点

下列模板路径均相对 `templates/strategy-project/src/{{core_package}}/`。

| 现有 core runtime 职责 | 目标位置 | 处理方式 |
|---|---|---|
| BundleIdentity | `contracts/bundle.py` | 扩展现有契约，复用 descriptor 的策略标识，不新增第二套身份权威 |
| AdmissionReceipts | `contracts/receipts.py`（新增） | 改称 RuntimeReceipts，避免与策略收益准入/平台批准混淆 |
| ReceiptGate.verify | `admission/runtime_gate.py`（新增） | 函数式 `verify_runtime_receipts`，只处理显式输入，不读文件、不调用策略 |
| RuntimeKernel.load | `discovery/namespace.py` | 增加受门禁保护的正式加载入口，底层 import helper 私有化 |
| LoadedStrategy | `strategy_api/loaded.py`（新增） | 保存已验证身份与本项目 StrategyProtocol 实例，不改 generate 协议 |
| RuntimeKernel.execute | 现有 `workflows/daily.py` | 在既有调用点保留异常因果和策略身份；不额外创建仅转发的 execute 框架 |
| runtime 异常 | 对应本地 contracts/discovery 模块 | 继承本地异常或 ValueError/RuntimeError，不再继承 QuantCoreError |

ETF/SAA 按自身目录约定落地同一职责，不要求复制同样的包树。短期可保留 `load_admitted_strategy`/`execute_admitted_strategy` 本地函数名以限制调用方变更，但实现不再依赖 quant_core.runtime。

## 5. 身份、回执与来源

### 5.1 身份

策略身份由 `strategy_id + strategy_version + bundle_digest` 确定；consumer_id 是消费上下文，不是策略自身的新版本。正式运行还绑定 consumer 协议版本、消费者代码/安装产物摘要、实际参数摘要及精确依赖锁摘要。

优先沿用现有 bundle_digest 算法。更改摘要覆盖范围或规范化方式必须提升 schema，旧回执不得静默改写。当前包内源码摘要不能自动覆盖包外依赖，因此依赖锁和消费者产物要单独绑定。实际生效参数必须与获测参数匹配，不能只验证 parameters 文件后继续运行任意 config 覆盖值。

### 5.2 两类技术回执

| 回执 | 谁产生 | 最低内容 |
|---|---|---|
| BundleValidationReceipt | 当前 Bundle 静态验证器 | schema、策略 ID/版本、bundle_digest、源码摘要、consumer/protocol/output_model 的验证证据、validator 版本、PASS |
| ConsumerIntegrationReceipt | 目标消费者自己的集成验证命令 | schema、策略身份、consumer_id、consumer/protocol 版本、消费者产物/依赖锁/参数摘要、测试套件版本、测试证据摘要、PASS |

新增字段须通过版本化 schema 引入。门禁拒绝缺失字段、未知版本、非 PASS、身份不匹配和已被可信来源撤销的回执。摘要须先检查类型与十六进制格式，再按规范化规则比较；不能将任意 Mapping 的 `status=PASS` 视为完整验证。

门禁只验证技术可运行性。平台的经济准入、paper/live 权限、额度和批准继续由已有 admission/lifecycle 负责：双回执 PASS 不等于批准交易，也不能替代批准。

### 5.3 信任与可变性

回执 reader 属于项目 I/O 边界；只读取明确指定的不可变证据产物，不自动取 latest。来源由现有可信发布/批准记录确认，不接受策略包自带声明直接充当消费者集成证据。摘要能验证内容一致，不能证明签发者可信；本批不虚构签名或 PKI 能力。

解析完成后转换成不可变、类型化字段，不把调用者可变 dict 保存在已验证对象内。运行 manifest 记录所用回执内容摘要及来源标识。加载前检查实际安装产物身份；正式运行采用不可变 wheel/锁定环境，不允许验证后热替换源码。重复 hash 无法代替不可变部署。

## 6. 两条加载路径，避免循环依赖

### 6.1 验证路径

消费者集成验证先做 Bundle 静态验证，再在隔离测试进程中加载 implementation，使用测试数据检查协议、输出、异常和禁止副作用，最后发布 ConsumerIntegrationReceipt。它不要求预先存在自己正在生成的集成回执。

这条入口仅用于测试/验证，不持有真实账户写入路径或券商凭证，不接受正式 daily/paper 调度调用。用独立入口和测试保障隔离，不增加可在正式配置中开启的 `skip_gate=true`。

模板 fixture 必须通过自身测试生成真实 fixture 集成回执，不能在 daily 中伪造 PASS。生成项目用户先执行消费者集成验证，再运行 paper。具体新增 CLI 子命令应遵循现有 admission 命令布局，并验证帮助文本与独立安装行为。

### 6.2 正式路径

1. 读取固定 Bundle 与安装产物，完成现有静态验证，得到 DiscoveredStrategy。
2. 读取并解析目标消费者集成回执，解析实际参数及环境身份。
3. 门禁核对静态结果、集成回执与当前运行身份；加载器尚未调用。
4. 经门禁的唯一正式入口调用私有 implementation loader，返回本地 LoadedStrategy。
5. 既有 workflow 调用原策略协议，原位置进行输出验证，再进入本地风险/执行/会计流程。
6. manifest 写入 Bundle、双方回执摘要、环境和参数身份；继续遵守原批准及生命周期门禁。

概念接口如下，类型名在实现时按现有契约收敛，不单独引入服务容器：

```python
verify_runtime_receipts(identity, receipts, execution_identity) -> None
load_admitted_strategy(discovered, receipts, execution_identity) -> LoadedStrategy
# workflow 中仍然直接调用本项目协议
result = loaded.implementation.generate(view, params)
```

正式入口不能接收与 DiscoveredStrategy 无关的任意 loader。ETF/SAA 如暂时保留 adapter_loader，必须在本地入口确认它对应已验证的 entry point/产物，不能只拿合法身份包装任意 callable。

LoadedStrategy 是内部已验证结果，不是安全令牌；禁止从任意外部 JSON 反序列化后直接执行。Python 进程内恶意代码防护不在本门禁承诺内。

## 7. 失败与副作用

- 回执缺失/不匹配：策略记为 BLOCKED，不调用 loader，不产生该策略目标、订单或账本变化。
- import/factory 失败：保留原异常 cause，记录策略身份和加载阶段，不自动换版本或替代策略。
- generate/输出校验失败：沿用项目失败策略，不偷偷重试交易，不返回空目标冒充成功。
- 一个策略失败后其他策略能否继续，属于项目现有组合政策；本批不更改。拒绝项不得进入组合聚合。
- 审计允许写失败证据，但与成功目标/账本发布区分。`--plan` 保持零业务状态写入，并不加载 implementation。
- 不复制静态校验、PIT、输出校验和经济准入判断；每项规则仅一个权威实现。

## 8. 分批迁移与回滚

### M1：模板机制

扩展 contracts、增加 data-only gate、收口 discovery loader，接入 daily/paper 共用调用点；增加隔离验证入口及 fixture 回执生成，更新 schemas、manifest、README、TEMPLATE 和 CURRENT_STATE。基于当前 2.0.0 模板，强制新增运行前置条件按破坏性模板变更发布，拟用 3.0.0；最终版本以实施时仓库状态为准。

不整体替换目前已有未提交的 Bundle、多表数据和 paper 改动。修改前逐文件检查 diff，做增量合并。

### M2：已有消费者

ETF/SAA 分别把门禁和加载改为本地实现，接到真正执行路径，补本地协议/回执测试。已有 Request、DataView、Result、T+1、持有期及会计不变。已有未跟踪 runtime 文件按用户工作保留并增量修改，不能删除覆盖后重建。

两仓库精确依赖与隔离安装单独验证；不能靠相邻目录 PYTHONPATH 通过。ETF 不为迁移 runtime 新增不需要的 quant-core 依赖。旧回执保留可读；正式新路径要求新证据时必须重跑验证，不能自动补 PASS 字段。

### M3：quant-core 清理

先确认所有在用消费者已切走，再删除 runtime 子包及专属测试，更新 API snapshot、README、架构说明、包描述及相关清单，新增 ADR 明确恢复严格 utils，并将 ADR-0007 标记 Superseded。重新跑数值回归，确保没有以迁移为名改公式。

不保留从 quant-core 反向 import 模板的兼容 shim。旧消费者若未迁移，继续固定旧版本，不升级到移除 runtime 的版本。新版本明确列出 API 删除，不假定当前 dev 版本意味着删除无影响。

account-skeleton 是历史参考，不扩展或运行；完成时将其旧 runtime 示例明确标记为历史版本依赖，避免被误认为新模板入口。历史引用与活动代码引用分开统计。

### M4：交付与回滚

各仓库分别记录代码 revision、模板版本、依赖锁、wheel hash 和测试结果；不自动提交、推送或发布。生成项目通过 template-origin 追溯来源，模板修复不会自动传播，消费者有选择地吸收并重跑自己的契约测试。

回滚以整个应用发布单元及对应依赖锁/回执恢复，不能只回退 core 版本却混用新 schema。保留历史证据，不覆写历史 run。迁移期间不把“旧门禁失败则退回无门禁”作为兼容策略。

## 9. 验收清单

| 类别 | 必须证明的行为 |
|---|---|
| 门禁 | 缺失/FAIL/未知 schema、每个身份字段错配、错误 consumer、参数或环境变化均拒绝 |
| 加载顺序 | 拒绝情况下 loader/factory 调用次数为零；通过只调用一次；不能绕过公开入口 |
| 真实调用链 | daily 与 paper 都经过门禁；ETF/SAA 实际工作流覆盖，而非仅 wrapper 单测 |
| 协议 | 模板 generate(view, params) 不变；ETF/SAA 结果对象与异常 cause 保留 |
| 静态发现 | implementation 未提前 import；namespace/plugin 不间接 import implementation；明确可信代码前提 |
| 身份 | 源码/参数/锁改变使旧回执失效；另一策略变动不污染当前策略摘要 |
| 验证路径 | 无预先集成回执也能在隔离测试中产出证据，但不能借此执行正式账户写入 |
| 副作用 | 拒绝策略不产生目标、订单、账本更新；plan 零写入；审计记录与交易状态分离 |
| 模板分发 | 生成两个不同包名项目，独立 build/install/test/CLI，不从平台或邻仓导入 |
| core | 活动消费者无 quant_core.runtime 引用；数值/API/catalog 检查通过，所有 skip/error 明示 |

仅 wrapper 单测通过、静态 PASS 或 editable 环境成功，均不算迁移完成。

## 10. quant-core 建设清单

| 优先级 | 建设项 | 完成标准 |
|---|---|---|
| P0 | 移除 runtime；统一文档、公开 API 与能力目录 | 无策略准入/加载语义；清单与实际符号一致 |
| P0 | 精确可安装版本和消费者采用记录 | 隔离安装可复现，目录采用声明有真实调用证据 |
| P0 | 数值正确性与边界说明 | 单位、形状、NaN、时间、精度清晰，独立 oracle/性质/差分测试 |
| P1 | 时间序列与面板计算补缺 | 按真实调用缺口补最小函数，不机械封装 pandas |
| P1 | 因子与评估原语 | 检查面板语义、正交化、分组收益、换手/衰减等已有 API 后再确定缺口 |
| P1 | FPE 中重复确定型数学函数收敛 | 例如 PSD 投影，差分通过后消费者删除重复权威实现 |
| P2 | 成本、可成交性、会计公式 | 业务规则参数显式传入；口径一致且满足消费者精度后采用 |
| P2 | 参考回测与归因 | 只做可验证纯计算，不增加运行调度、策略注册或账户状态服务 |

确定型数学计算以独立正确性证据准入；带业务口径的语义型计算仍需真实消费者证明一致。目录名字存在不代表能力完整，列表中的候选也不代表必建公共 API。

## 11. 本次交付边界

本次交付为基于现有代码的详细设计文件。运行时代码、依赖版本、回执 schema 和 ADR-0007 尚未修改；M1–M4 是后续实现的验收顺序，不能据本文宣称迁移已完成。
