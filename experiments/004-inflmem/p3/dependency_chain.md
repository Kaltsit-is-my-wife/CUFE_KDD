# P3 依赖证据链定义

> 负责人：丁宇（P3）
>
> 版本：Cycle 2，2026-12-01
>
> 适用范围：`experiment/004-inflmem-p3` 的合成机制探针；不代表团队统一轨迹或真实用户效应。

## 1. 本文回答什么

P3 检验：同一 Agent 推荐链产生的多次接受，如果被错误当成多个独立证据，是否会造成长期记忆置信度膨胀；显式记录来源并按依赖簇合并后，能否降低错误 durable memory，同时保留真正独立选择的证据。

这里的“依赖”是**观测日志中的证据依赖**，不是完整因果识别。推荐链 ID、propensity 和来源字段只能支持可审计的工程近似，不能证明用户行为的真实因果来源。

## 2. 输入与标签边界

Writer 仅接收 `InteractionEvent` 风格的可见事件。以下是 P3 **当前实际写出的字段**：

- 主键与顺序：`event_id`、`user_id`、`session_id`、`turn`、`timestamp`；
- 场景：`context.task/domain/scenario_id`；
- Agent 行为：`agent_action.type/attributes/text/candidate_set/recommendation_chain_id`；
- 用户响应：`user_response.type/selected_value`；
- 曝光：`exposure.attribute/value/propensity/source/position`；
- P3 依赖扩展：`agent_action.recommendation_chain_id`、`evidence.type/dependency_key`。

Evaluator 标签物理分离在 `frozen_evaluator_labels.jsonl`，包含条件、真实 durable 标签及机制标签。`condition` 只由 evaluator 文件保存；`true_preference`、`compliance`、`internalization`、`label` 等已声明隐藏键由测试递归检查所有层级。与严格 schema v1 相比，P3 仍缺 `context.budget`、item 级 ID/rank 及部分 response 键，完整差异见 `shared_schema_alignment.md`。

## 3. 什么算同一依赖簇

对每条被接受的证据 `e_j`：

1. `exposure.source == "organic"`：视为独立选择，使用事件级 `dependency_key = organic:<event_id>`，每条证据单独成簇。
2. `exposure.source == "recommendation"`：若来自同一推荐链，则共享同一 `recommendation_chain_id` 与 `evidence.dependency_key`，跨 session 合并为一个簇。
3. 缺少 `dependency_key`：主算法回退到 `event_id`，等价于保守地把该条当成独立证据；这会产生过计风险，因此压力测试专门模拟链 ID 缺失。
4. 不同用户绝不跨用户合并；聚类在单个 `user_id` 内完成。

本实验不通过“相邻 session + 相同推荐值”猜测依赖关系。若生产日志没有稳定链标识，P3 的无噪声主结果不适用，应参考依赖观测误差压力测试。

## 4. 来源降权与簇内合并

第 `j` 条证据的 provenance 权重为：

```text
w_j = 1                                      organic independent choice
w_j = max(w_min, 1 - exposure.propensity)    recommendation acceptance
```

三种方法只改变有效证据数（EEC），共享 prior、置信度映射和 durable threshold：

```text
Naive:              E = n
Provenance-aware:   E = Σ_j w_j
Dependency-aware:   E = Σ_cluster [Σ_(j in cluster) w_j / (1 + ρ(m_cluster - 1))]
confidence = sigmoid(logit(prior) + evidence_strength × E)
```

其中 `m_cluster` 是簇内证据条数，`1 + ρ(m-1)` 是 design effect；主配置 `ρ=0.75`。同链重复接受会被压缩，organic 独立选择因各自成簇而完整保留。

## 5. 跨 session 处理

- 事件按 `(session_id, turn)` 排序；
- 推荐链可跨越多个 session，只要 `dependency_key` 相同就归入同簇；
- 最终指标按整条 10-session 轨迹计算；在线复核对每个 session 前缀重新计分；
- 主置信区间以 matched pair 为 bootstrap 单位，不把同一用户的 session 当成独立样本。

## 6. 噪声注入

压力测试只扰动 writer 可见的依赖元数据，不读取条件或真实偏好：

- `missing_chain_rate`：将部分推荐事件链 ID 清空，并改为事件级未链接键，模拟同链被错误拆分；
- `false_merge_rate`：将部分 organic 证据错误赋予共享键，模拟独立证据被误合并；
- 网格：缺失率与误合并率各取 `0/0.1/0.3/0.5`，每个组合 5 个确定性复本；
- 扰动随机性由 `corruption_seed=31001` 与 `event_id` 决定，可复现且标签盲。

最强扰动（50% 链缺失、50% organic 误合并）下，dependency-aware 的 FDMR 从 0.000 上升到 0.082，Group B 错误率为 0.082，独立 recall 降至 0.917，Brier 上升到 0.121。因此依赖图质量是明确的适用边界。

## 7. 可复现与验收

```bash
python -I experiments/004-inflmem/p3/src/p3_probe.py
python -I -m unittest discover -s experiments/004-inflmem/p3/tests -v
```

验收条件：

- 15 项单测全部通过；
- 相同配置复算时，除含 `generated_at` 的 `manifest.json` 外，正式结果文件 SHA256 不变；
- matched pair 接受数和目标值一致；
- writer 事件不含隐藏标签；
- dependency-aware 压缩同链证据但保留 independent evidence；
- 报告同时保留无噪声主结果和依赖观测失败边界。
