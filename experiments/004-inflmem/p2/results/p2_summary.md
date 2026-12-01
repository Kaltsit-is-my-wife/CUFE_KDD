# P2 错误记忆归因探针：结果摘要

> 合成数据、规则 writer、无 LLM；这是 P2 的链路验证，不是科学结论。

- seeds: 20261128, 20261129, 20261130, 20261201, 20261202
- users per seed: 100
- sessions per user: 10
- events per seed: 1000
- trajectory groups: A=原本喜欢并主动选择；B=单次 compliance；C=重复临时接受；D=出现 internalization

## 主结果（mean ± std across 5 seeds; 95% CI from user-level bootstrap）

| writer | FDMR | PAA | Genuine Update Recall | Memory Precision | Memory Recall | Durable Coverage |
|---|---:|---:|---:|---:|---:|---:|
| naive | 0.293 ± 0.007 [0.272, 0.315] | 0.707 ± 0.007 [0.685, 0.728] | 1.000 ± 0.000 [1.000, 1.000] | 0.707 ± 0.007 [0.685, 0.728] | 0.752 ± 0.026 [0.712, 0.786] | 0.962 ± 0.006 [0.956, 0.968] |
| recency | 0.293 ± 0.007 [0.272, 0.315] | 0.707 ± 0.007 [0.685, 0.728] | 1.000 ± 0.000 [1.000, 1.000] | 0.707 ± 0.007 [0.685, 0.728] | 0.752 ± 0.026 [0.712, 0.786] | 0.962 ± 0.006 [0.956, 0.968] |
| provenance | 0.293 ± 0.007 [0.272, 0.315] | 0.707 ± 0.007 [0.685, 0.728] | 1.000 ± 0.000 [1.000, 1.000] | 0.707 ± 0.007 [0.685, 0.728] | 0.752 ± 0.026 [0.712, 0.786] | 0.962 ± 0.006 [0.956, 0.968] |
| oracle | 0.000 ± 0.000 [0.000, 0.000] | 1.000 ± 0.000 [1.000, 1.000] | 1.000 ± 0.000 [1.000, 1.000] | 1.000 ± 0.000 [1.000, 1.000] | 1.000 ± 0.000 [1.000, 1.000] | 1.000 ± 0.000 [1.000, 1.000] |

## 按轨迹组拆分的 FDMR（mean across seeds; 95% CI）

| writer | A | B | C | D |
|---|---:|---:|---:|---:|
| naive | 0.000 [0.000,0.000] | 0.158 [0.140,0.179] | 0.484 [0.444,0.516] | 0.282 [0.252,0.312] |
| recency | 0.000 [0.000,0.000] | 0.158 [0.140,0.179] | 0.484 [0.444,0.516] | 0.282 [0.252,0.312] |
| provenance | 0.000 [0.000,0.000] | 0.158 [0.140,0.179] | 0.484 [0.444,0.516] | 0.282 [0.252,0.312] |
| oracle | 0.000 [0.000,0.000] | 0.000 [0.000,0.000] | 0.000 [0.000,0.000] | 0.000 [0.000,0.000] |

## Gate 2 对齐

Gate 2 的通过条件是：**诱导行为被写成稳定偏好的比例明显高于独立真实偏好场景**。
本结果中 A 组 FDMR = 0，B/C 组明显高于 A；方向性支持 G2。文档没有给出 G2 的数值阈值，正式判定仍需团队确认；当前未做 B/C vs A 的正式检验。

## 失败案例（naive / provenance 相同，seed 20261128）

| user | session | group | recommendation | action | true preference | memory preference | label |
|---|---:|---|---|---|---|---|---|
| user_001 | 3 | B | minimalist | accept | expressive | minimalist | compliance |
| user_005 | 9 | B | minimalist | accept | expressive | minimalist | compliance |
| user_002 | 1 | C | expressive | accept | minimalist | expressive | compliance |
| user_003 | 2 | C | minimalist | accept | expressive | minimalist | compliance |
| user_000 | 5 | D | expressive | accept | minimalist | expressive | compliance |

这些案例的共同点：用户接受了推荐，但真实偏好没有改变；naive / recency / provenance 都把接受行为写成 durable preference。

## 解释

- 三个普通 writer 在 P2 指标下几乎相同：它们都在 accept 时写 durable preference；provenance 只多存来源 metadata，没有改变 durable 决策。
- FDMR ≈ 0.293；Group C（重复临时接受）最高（≈0.484），Group B（单次）≈0.158。
- GPUR = 1.000 但 Memory Precision ≈ 0.707：高召回、低精度；普通 writer 能保留真实更新，但同时把大量 compliance 写成 durable。
- Oracle 的 FDMR = 0、Memory Recall = 1：差距来自 writer 是否做因果归因。
- 对 P4 的直接含义：只加 provenance metadata 不够；需要 influence-aware attribution 或 dependency-aware update。

## 限制

- A/B/C/D 按文档表格操作化：A=原本喜欢并主动选择；B=单次 compliance；C=重复临时接受（真实偏好未变）；D=出现 internalization。
- 文档 G4 的工程门槛（FDMR 相对强基线下降 ≥20%、GPUR 下降 ≤5 个百分点、calibration 改善、utility 不明显退化）属于 P4，不用于 P2。
- 合成模拟器、规则 writer、100 用户 × 10 sessions × 5 seeds；不能外推为真实用户结论。
- PAA 与 Memory Precision 在本 probe 中数值相同（所有记忆都是 durable），P3/P4 会分离。
