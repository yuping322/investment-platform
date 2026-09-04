# quant-core 使用边界、收益与必要性

> 日期：2026-09-03
> 结论：有条件采用，但先缩小范围，不把十一领域设计一次性实现。

## 1. 当前事实

`/Users/yuping/Downloads/git/quant-core` 当前处于架构与契约设计阶段：

- 已有总体架构、跨领域契约、领域设计和路线图；
- `packages/` 尚无实现代码；
- 根包依赖为空；
- 因此当前对业务项目的直接代码减量接近零；
- 它目前最大的价值是帮助判断 mechanism 与 policy 的边界。

## 2. 是否会让业务项目更简单

会，但必须只复用真正相同的机制。

适合下沉的能力：

- 时间、交易日历、`known_at` 和 PIT join；
- 稳定 ID、内容哈希、manifest 和 replay；
- 金额、数量、货币、费率和单位类型；
- Order、Fill、Position、Cash 等事实对象；
- 追加式现金和持仓会计；
- 通用契约测试、账本恒等式和时间泄漏测试夹具。

不适合下沉的能力：

- ETF 池、趋势窗口和现金防守规则；
- 均值回归因子、低换手条件和分批资金预算；
- 公告事件定义、盈利变化评分和事件持有期；
- 单账户风险预算、生产参数和停止条件；
- 策略准入、生产 alias、当前状态和审批；
- 数据商选择、缓存路径、账户和券商流程。

## 3. 推荐依赖关系

```mermaid
flowchart TD
    Platform[investment-platform<br/>目标、证据、生命周期、资本协调]
    ETF[ETF 独立业务项目]
    MR[均值回归独立业务项目]
    Event[单一事件独立业务项目]
    Core[quant-core<br/>无业务、无状态的 mechanism]
    Vendor[数据/券商适配器]

    Platform -.业务政策.-> ETF
    Platform -.业务政策.-> MR
    Platform -.业务政策.-> Event

    ETF --> Core
    MR --> Core
    Event --> Core

    ETF --> Vendor
    MR --> Vendor
    Event --> Vendor

    Core -.禁止反向依赖.-> Platform
```

`investment-platform` 不应成为日常信号和订单的中心化运行时。每个业务账户即使平台不可用，也应能够独立产生目标、订单并维护自己的账本。

## 4. quant-core 第一阶段应缩减为五类能力

当前设计包含 types、data、features、evaluation、portfolio、execution、accounting、runtime、simulation、artifacts 和 testkit 十一类包。若全部同时实现，会重新形成一个横向大平台。

建议第一阶段只实现：

```text
quant-types        ID、时间、金额、数量、Order/Fill/Position 契约
quant-temporal     交易日历、as-of/PIT join、时间完整性检查
quant-artifacts    hash、manifest、原子写入、replay receipt
quant-accounting   追加式现金/持仓账本和估值恒等式
quant-testkit      契约、PIT、账本、重放 fixture
```

暂缓：

```text
quant-features
quant-evaluation
quant-portfolio
quant-runtime
quant-simulation
```

理由：这些能力看似通用，实际上更容易受到具体资产、策略研究协议、持仓批次和成交路径影响。先在业务项目中做对，再根据第二个真实消费者抽取。

`quant-execution` 第一阶段只保留 Order/Fill 类型和纯费用计算；股票涨跌停、ETF 溢价、期货保证金、期权多腿等执行政策留在各业务项目。

## 5. 代码影响估算

若不使用 `quant-core`，三个项目会各自实现约 1,500–2,500 行相似的契约、哈希、PIT、账本和测试辅助代码。

若实现上述最小核心：

| 项目 | 预计减少的生产重复代码 | 相对原生产代码 | 仍必须保留的业务代码 |
|---|---:|---:|---|
| ETF 趋势与防守 | 1,200–1,800 行 | 约 25%–40% | ETF 数据、信号、目标、成交政策、归因 |
| 低换手均值回归 | 1,500–2,300 行 | 约 20%–30% | 股票 PIT 资格、批次、涨跌停、策略归因 |
| 信息扩散 | 1,500–2,500 行 | 约 15%–30% | 公告版本、事件状态、事件批次与漂移归因 |

最小 `quant-core` 自身预计需要：

- 生产代码约 3,500–5,500 行；
- 契约与性质测试约 3,000–5,000 行。

因此前三个项目同时建设时，总代码行数未必显著下降。真正的收益是：

- 账本、时间和重放只需要做对一次；
- 修复关键 bug 时三个项目同时受益；
- 跨账户汇总时对象含义一致；
- 降低回测与每日运行的语义漂移；
- 减少高风险代码的重复审计。

## 6. 必要性判断

| 情况 | 建议 |
|---|---|
| 只实现一个业务账户 | 不需要 quant-core，业务项目本地实现更简单 |
| 确定实现 ETF 与一个股票账户 | 只共享 types、artifacts、calendar/testkit；账本待第二个账户验证 |
| 三个以上账户进入 paper/daily | 最小 quant-core 很有价值 |
| 需要跨账户资本分配和统一对账 | types、accounting、artifacts 基本必要 |
| 只是希望架构更“完整” | 不应建设 |

当前建议：先让 ETF 账户作为第一个消费者；均值回归成为第二个消费者。只有二者都出现相同、稳定、已测试的实现时，才把能力迁入 `quant-core`。不要先实现十一套包，再等待业务接入。

## 7. 能力准入规则

一段代码进入 `quant-core` 必须同时满足：

1. 已有两个真实业务消费者；
2. 不包含策略名、账户名、数据商、路径或 production 配置；
3. 输入和输出具有稳定契约；
4. 函数确定性且不依赖全局状态；
5. 两个消费者的行为要求真实一致，而非名称相似；
6. 有契约测试、性质测试和 replay 测试；
7. 迁入后删除业务项目里的重复权威实现；
8. 不为了兼容所有历史版本引入大型适配层。

## 8. 最终判断

“底层无业务含义的共用，上层每个业务独立”是正确方向，但应修正为：

> 底层共享经过两个真实业务证明相同的无业务 mechanism；上层每个收益目标拥有完整、独立、可运行的业务闭环。

不是所有无业务代码都值得共享。只有高风险、难做对、重复价值高且语义稳定的能力，才有必要进入 `quant-core`。
