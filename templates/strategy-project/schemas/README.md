# 产物 schema

本目录记录本项目**已发布产物**的字段契约。产物 schema 有独立版本号，与策略版本、RuleSet 版本
分开升级（见模板体系设计第 21 节）。

- [`run_manifest.schema.md`](run_manifest.schema.md)：`runs/<run_id>/manifest.json`

reader 可以向后读有限的旧版本，writer 只写当前版本；删除旧版本前必须确认没有正式 run、回放或
复评依赖它。
