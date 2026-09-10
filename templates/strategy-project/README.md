# {{project_id}}

由 `investment-platform` 的 `strategy-project` 模板生成。资产域：`{{asset_domain}}`；项目级输出
契约：`{{strategy_output_model}}`。生成来源记录在生成目录根的 `template-origin.json`（模板树本身
不含这份文件，它由生成器写入）。

本项目不 import `investment-platform`，也不 import 任何相邻策略项目；唯一允许的平级代码依赖是
固定版本的 [`quant-core`](https://github.com/yuping322/quant-core)。

## 安装

```bash
python3.11 -m venv .venv
.venv/bin/pip install -e . -e extensions
```

## 五个公共命令

```bash
.venv/bin/{{cli_name}} daily --help          # 唯一 scheduler 入口
.venv/bin/{{cli_name}} admission --help      # 技术准入、版本验证、候选评估（含第二层动词）
.venv/bin/{{cli_name}} data-refresh --help   # 生成/验证不可变数据发布
.venv/bin/{{cli_name}} paper --help          # 对精确组合发布执行 paper 链路
.venv/bin/{{cli_name}} review --help         # 只读复评
```

`admission` 的第二层动词：`evaluate`、`freeze`、`lockbox`、`verify`、`approve`、`ledger`。

## fixture 纵向链路

```bash
.venv/bin/{{cli_name}} data-refresh
.venv/bin/{{cli_name}} daily --date 2026-02-19 --plan     # 只读预演，零写入
.venv/bin/{{cli_name}} daily --date 2026-02-19             # 打印 run_id 和 manifest 路径
.venv/bin/{{cli_name}} review --run-id <上一步打印的 run_id>
.venv/bin/{{cli_name}} admission evaluate --strategy-id fixture_momentum --strategy-version v1 \
    --trade-date 2026-02-19                                 # 打印 freeze_id
.venv/bin/{{cli_name}} admission verify --freeze-id <上一步打印的 freeze_id>
```

`paper --date <date>` 与 `daily --date <date>` 共用同一条阶段顺序，用于显式重跑或回填一个日期。

## 测试

```bash
.venv/bin/pytest -q
```

## 文档

- [`AGENTS.md`](AGENTS.md)：开发边界与纪律
- [`docs/operations/CURRENT_STATE.md`](docs/operations/CURRENT_STATE.md)：本项目真实完成度
- [`docs/adr/`](docs/adr/)：语义变化的决定记录
- [`docs/strategy-cards/`](docs/strategy-cards/)：策略卡片
