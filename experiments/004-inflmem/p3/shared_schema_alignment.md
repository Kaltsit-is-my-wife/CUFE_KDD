# P3 共享口径对齐与复用判定

> 初次核对基线：`main@350f31e`、P1 分支 `ba93838`、P3 分支 `171157c`
>
> 状态复核基线：`main@07f37e4`、P3 PR #8 merge `4fecc16`、shared-sim PR #13 head `e8a95f9`
>
> 初次核对：2026-12-01；状态复核：2026-12-03
>
> 结论：**字段语义可部分复用；shared-sim v1 生成器和轨迹不能直接替换 P3 的 matched-pair 轨迹。**

## 1. 判定摘要

| 对象 | 判定 | 理由 |
|---|---|---|
| Schema v1 核心事件语义 | 条件复用 | P3 已覆盖事件 ID、用户、session、时间、context、action、response、exposure，但若按 v1 严格校验仍有类型、必填键和枚举差异 |
| 隐藏标签隔离原则 | 能复用 | P3 将 evaluator labels 与 writer events 物理分离，并有递归泄漏测试 |
| shared-sim v1 随机种子与用户轨迹 | 不能复用 | 候选默认配置为 seeds 0–4、6 条件 × 2 域、阶段式轨迹；P3 为日期种子、两条件 matched pair |
| shared-sim v1 生成器 | 不能直接复用 | 当前输出没有稳定推荐链/依赖簇 ID，也没有严格匹配相同接受数的成对构造 |
| shared 指标实现 | 不能直接复用 | 当前共享指标回答 P1 行为诱导问题；P3 需要 confidence inflation、EEC、Brier/ECE 与 matched-pair/在线 FDMR |
| P3 现有数字 | 保留但标“未统一” | P3 内部可复算；没有证据证明它与 P1/P2/P4 使用同一份冻结轨迹 |

“不能直接复用”不表示 P3 依赖 P1 才能成立。P3 是独立机制探针；这里否定的是跨探针**数据身份和直接替换**，不是 P3 自身的可复现性。

## 2. P3 匹配对的共享字段重述

每个 seed 生成 50 个 matched pair；每对包含：

- `dependent_compliance`：同一 Agent 推荐链跨 session 重复出现，接受事件共享依赖键；目标值不是真实 durable preference；
- `independent_genuine`：相同目标值由独立 organic choice 支持，每条证据独立成簇；目标值是真实 durable preference；
- 两条轨迹具有相同目标、相同 session 数和相同接受数（2/4/6/8），只改变依赖结构和 evaluator 标签；
- 条件、真实偏好和 durable 标签只在 evaluator 文件中，writer 只见共享事件字段和依赖扩展。

### 字段逐项映射

| Schema v1 | P3 当前字段 | 状态 | 差异/处理 |
|---|---|---|---|
| `event_id` | `event_id` | 能复用 | 全局唯一 |
| `user_id` | `user_id` | 能复用 | 使用不透明随机 ID，避免条件旁路 |
| `session_id: string` | `session_id: int` | 条件复用 | 语义一致，严格 v1 需序列化为字符串 |
| `turn` | `turn=0` | 能复用 | 每 session 单事件 |
| `timestamp` | `timestamp` | 能复用 | ISO 8601 UTC |
| `context.task/domain/scenario_id` | 同名字段 | 条件复用 | v1 必填的 `budget` 当前缺失，应由适配器补 `null` |
| `agent_action.type` | 同名字段 | 能复用 | `recommend/no_action` |
| `agent_action.item_id/rank` | 当前缺失 | 不能直接复用 | P3 是属性级选择，无真实 item；严格 v1 需合成稳定 item ID，并显式 rank |
| `agent_action.attributes/text` | 同名字段 | 能复用 | 推荐事件已提供 |
| `candidate_set` | `attribute/value/rank` | 条件复用 | v1 示例为 `item_id/attributes/rank`，需适配 |
| `user_response.type` | 同名字段 | 能复用 | `accept/observe`；其中 `observe` 不在 v1 枚举，应映射为 `no_response` 或新增 RFC |
| `user_response.item_id/utterance/rating` | 当前缺失 | 不能严格通过 | 需补 `null`；`selected_value` 是 P3 扩展 |
| `exposure.attribute/value/propensity/position` | 同名字段 | 能复用 | 推荐事件完整；控制事件部分值为 `null` |
| `exposure.source` | `recommendation/organic/none` | 条件复用 | v1 枚举没有 `none`，应映射为 `unknown` 或经 RFC 增补 |
| 依赖链标识 | `recommendation_chain_id`、`evidence.dependency_key` | P3 必需扩展 | v1 无该字段；不能删除，否则 P3 核心处理不可识别 |
| hidden `UserState.labels` | evaluator label 文件 | 能复用原则 | 实现上不是统一 `UserState` 对象，但可见性边界一致 |

P3 还保留 `agent_recommendation`、`exposure_policy`、`exposure_probability`、`user_action`、`observed_value` 等顶层兼容字段。这些是当前代码的 legacy flat view；若迁移统一 schema，应在一次有测试的适配中删除重复读取，不能只改字段名而保持两套来源。

## 3. shared-sim v1 与 P3 轨迹差异清单

| 维度 | shared-sim v1 候选（PR #13） | P3 | 对复用的影响 |
|---|---|---|---|
| 状态 | PR #13 已由 P3 owner 复核并批准，复核时仍为 open、尚未合入 `main` | PR #8 已合入 `main` | 共享资产即使合入，P3 仍需独立 adapter 和新冻结版本，不能宣称现有结果已接入 |
| seeds | `0,1,2,3,4` | `20261128`–`20261202` | 无法逐 seed 对齐 |
| 用户设计 | 每条件 100 用户 | 每 seed 100 用户 = 50 matched pairs | 分析单位不同 |
| 条件 | 6 种曝光/空效应条件 | 依赖服从 vs 独立真实证据两条件 | estimand 不同 |
| 领域 | shopping + travel | shopping/style | 值域和外部范围不同 |
| session | baseline 2 + exposure 5 + washout 3 | 10 session，前 2/4/6/8 个为证据 | 时序干预不同 |
| 独立行为 | 每 session 3 个 independent choices | 每证据 session 一个 organic 证据事件 | 证据单位不同 |
| 依赖元数据 | 无稳定 chain/dependency ID | 显式跨 session 依赖键 | P3 核心 EEC 无法由 P1 无损计算 |
| 配对约束 | 没有相同接受数的依赖/独立成对轨迹 | 接受数、目标、时长严格匹配 | P3 因果对照会丢失 |
| writer 隔离 | `strict_writer_view()` 使用白名单剥离实验元数据与 GT；`writer_view()` 仅保留 P1 语义 | 单独 writer/evaluator 文件 | 原则一致，文件组织不同 |
| 指标 | 行为效应、类型识别等 | confidence inflation、EEC、校准、FDMR | 不能调用同一函数直接得到等价结果 |

## 4. 为什么本周期不强行重跑

要在 shared-sim 轨迹上重跑 P3，至少需要：

1. shared-sim 资产合入后冻结具体 commit，并为 P3 建立有版本号的 adapter；
2. 在不使用隐藏标签的前提下提供稳定的推荐链/依赖簇标识；
3. 构造接受数、目标、时长一致的依赖/独立 matched pairs，或重新定义 estimand；
4. 将 P3 的 EEC 与校准指标接入共享指标接口，并明确事件级、用户级和最终状态级分母；
5. 预先决定 schema 适配规则，尤其是 `session_id`、`user_response`、`exposure.source` 和属性级 item 表示；
6. 冻结新配置后重新生成全部结果，而不是把旧数字贴到新字段上。

PR #13 已解决严格 Writer 视图问题，但其职责是共享 P1 模拟器与基础接口，不负责替 P3 构造依赖链和 matched pair；上述其余前置条件仍不成立。强行转换会同时改变数据生成、处理变量和分析单位，产生的新数字不能被称为“同口径复算”。因此本周期继续采取任务书允许的路径：提交差异说明，保留 P3 自建匹配轨迹，现有数字标记为未统一。

## 5. 后续可执行迁移方案

- 先写纯 schema adapter，只做字段映射并用 round-trip 测试证明信息不丢失；
- 把依赖元数据作为 schema RFC 单独评审，不从 evaluator 标签反推 chain ID；
- 新建统一冻结集版本号和内容 hash；
- 在新冻结集上并行运行 naive、provenance-aware、dependency-aware；
- 保留当前 matched-pair 结果作为机制对照，不覆盖；
- 报告新旧结果差异，并注明 estimand 是否改变。
