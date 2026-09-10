# `strategy-project` 模板

这是复制起点，不是可 import 的运行时框架。设计权威见
[策略方向项目模板体系设计](../../docs/architecture/strategy-project-template-system.md)与
[策略准入框架（项目侧）](../../docs/architecture/strategy-admission-framework.md)；本文件只说明
这份模板树的机械规则。

## 占位符机制

模板树里出现的 `{{project_id}}`、`{{core_package}}`、`{{extension_package}}`、`{{cli_name}}`、
`{{strategy_output_model}}`、`{{asset_domain}}` 是字面 token，同时出现在：

- 目录名与文件名（例如 `src/{{core_package}}/`）；
- 文件内容（import 路径、`pyproject.toml` 的包名、CLI entry point、文档字符串）。

完整定义在 [`template.toml`](template.toml)。`scripts/scaffold_strategy_project.py` 是唯一的解析
器：它按 `pattern`/`choices` 校验每个值，然后对整棵树做路径与内容替换，不接受未声明的占位符，
也不允许输出目录残留 `{{`。

**因为路径本身包含 `{{core_package}}`，这份模板树本身不可 import、不可直接跑 pytest。** 模板自
身的行为验证，通过[`scripts/check_template_generation.py`](../../scripts/check_template_generation.py)
生成一到两个具体命名的临时项目、再对生成结果跑完整测试和 CLI 来完成——这也是设计文档 §18.6
"CI 每次至少生成两个不同命名的临时项目"的具体实现。

## 双 wheel

`src/{{core_package}}` 与 `extensions/src/{{extension_package}}` 是两个独立可安装分发包：

- core 定义协议、发现机制、配置、CLI 外壳、执行/会计/准入/生命周期的机制层，不含任何具体策略、
  阈值或资产假设；
- extensions 装载 `fixture_momentum` 这一个 fixture 策略、fixture 数据源、fixture RuleSet 和
  fixture period_spec，全部标注为占位样例，生成后应替换而不是堆叠。

## 目录语义速查

| 目录 | 归属 | 职责 |
|---|---|---|
| `src/{{core_package}}/admission/` | core | period_spec 解析、metrics board 装配、RuleSet 编译与 data-only 判定聚合、evaluation freeze |
| `src/{{core_package}}/lifecycle/` | core | 合法状态转移与批准记录的读写、验签；不签发决定 |
| `src/{{core_package}}/discovery/` | core | namespace 一次注册、直接子包扫描、重复检测、API 兼容检查 |
| `extensions/.../strategies/fixture_momentum/` | extensions | 唯一的 fixture 策略包，Batch 2 起的发现测试对象 |
| `extensions/.../resources/rule_sets/` | extensions | 版本化 RuleSet YAML |
| `extensions/.../resources/period_specs/` | extensions | 版本化期间切分 YAML |

完整目录树与每个目录的设计意图，见模板体系设计文档第 7、8 节。
