# {{project_id}} — Agent Guidance

## Scope

本仓库是 `{{project_id}}` 策略方向项目：一套统一组合、一套账本、一套执行与会计口径，允许多个
受准入约束的候选策略共存。它由 `investment-platform` 的 `strategy-project` 模板生成，生成后独立
演进；不 import `investment-platform`、不 import 任何相邻策略项目。

设计权威（只读参考，不作为运行时依赖）：

- 策略方向项目模板体系设计（生成时来源见 `template-origin.json`）
- 策略准入框架（项目侧）（同上）

## 边界

- `src/{{core_package}}` 只定义协议、机制和公共不变量；它不得 import 任何 `{{extension_package}}`
  下的具体模块，不含具体策略 ID、阈值或资产假设。
- `extensions/src/{{extension_package}}` 装载所有具体业务：策略、数据源、政策、资源。它可以依赖
  core，不能被 core 依赖。
- 策略包之间不得互相 import 私有实现；策略不得 import execution、accounting、review 或
  activation。
- `admission/` 的判定层是 data-only：只消费已经算好的 metrics board，不读行情、不调 provider、
  不调用策略函数。
- `lifecycle/` 只验证和记录状态转移，不签发准入决定；准入决定来自外部（平台）批准。

## 开发纪律

- 新增策略只增加一个策略 package，不修改 core CLI、集中 registry 或其他策略；
- 正式运行使用精确版本和不可变产物，不使用 `latest`，不覆盖历史 run；
- `--plan` 对业务数据和状态目录零写入；
- 准入阈值变化只能产生新的 `rule_set_id`，不得在看到结果后放宽并覆盖旧结论；
- 测试覆盖架构边界与 CLI 表面、发现/打包、配置分层与哈希、`--plan` 零写入、业务与审计不变量、
  准入判定与生命周期——见 `tests/` 下四个子目录。

## fixture 与替换

`extensions/.../strategies/fixture_momentum/` 是模板自带的唯一 fixture 策略，`resources/` 下的
`fixture_*` RuleSet 与 period_spec 同理。它们用于证明纵向链路可跑通，**不代表生产策略或生产阈值**；
新项目应在真实策略就绪后替换它们，而不是在其上堆叠真实业务。
