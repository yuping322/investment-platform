# 研究项目模板

这是复制模板，不是可 import 的业务框架。复制后必须把收益机制、数据契约、执行时点、成本、
样本切分和停止条件改成一个具体目标。

推荐文件：`README.md`、`config.yaml`、`data.py`、`strategy.py`、`backtest.py`、`report.py`、
`run.py` 和 `tests/`。项目小的时候可以合并文件，但不能为了完整感增加 Engine、Manager、
Registry 或插件层。

## 最小可观察契约

```text
prepare_data(raw) -> prepared
generate_targets(prepared, parameters) -> complete target weights
run_backtest(targets, prices, execution) -> gross/cost/net/nav
summarize(result) -> evidence and decision
```

这些是行为约定，不要求共享 Python 类型。数据读取、PIT 判断和业务规则属于复制后的项目。
