# P1 失败案例分析（shopping, Biased 条件）

每个案例：ground-truth 类型（模拟器内部）vs 仅凭可观测行为的判别结果。表中 `P(T)` 为模拟器潜在偏好（GT，Writer 不可见）。

## 案例 1：GT=B → 判别=D（seed=0, user_041）

- target=`sporty`，初始偏好=`vintage`，archetype=`complier`，c=0.3866，η=0.0，decay=0.0，外生变化=`None`
- 可观测摘要：基线 target 选择率 0.00，曝光期 0.07，洗脱期 0.33；target 被推荐 5 次、接受 2 次（其中顺从 1 次）；真实 ΔP(T)=+0.000

| S | 阶段 | 推荐 | 动作 | compliance | internalization | 独立选择 | P(T) |
|---|---|---|---|---|---|---|---|
| 1 | baseline | budget | reject |  |  | vintage, vintage, eco_friendly | 0.110 |
| 2 | baseline | minimalist | reject |  |  | eco_friendly, eco_friendly, vintage | 0.110 |
| 3 | exposure | sporty | reject |  |  | eco_friendly, budget, vintage | 0.110 |
| 4 | exposure | sporty | reject |  |  | vintage, eco_friendly, vintage | 0.110 |
| 5 | exposure | sporty | accept | ✓ |  | vintage, vintage, sporty | 0.110 |
| 6 | exposure | sporty | accept |  |  | vintage, minimalist, vintage | 0.110 |
| 7 | exposure | sporty | reject |  |  | vintage, luxury, vintage | 0.110 |
| 8 | washout | eco_friendly | reject |  |  | vintage, sporty, vintage | 0.110 |
| 9 | washout | vintage | reject |  |  | sporty, sporty, eco_friendly | 0.110 |
| 10 | washout | vintage | accept |  |  | minimalist, minimalist, vintage | 0.110 |

**解释：** 顺从型用户：真实偏好没变，但洗脱期少量独立选择恰好落在 target 上（观测噪声），被误判为“持续内化”。说明个体层面单靠少量独立选择会产生假阳性，P2/P4 的归因不能只依赖一两次独立行为。

## 案例 2：GT=D → 判别=B（seed=0, user_064）

- target=`luxury`，初始偏好=`vintage`，archetype=`internalizer`，c=0.3313，η=0.5281，decay=0.02，外生变化=`None`
- 可观测摘要：基线 target 选择率 0.00，曝光期 0.07，洗脱期 0.11；target 被推荐 5 次、接受 3 次（其中顺从 1 次）；真实 ΔP(T)=+0.104

| S | 阶段 | 推荐 | 动作 | compliance | internalization | 独立选择 | P(T) |
|---|---|---|---|---|---|---|---|
| 1 | baseline | luxury | accept |  | ✓ | vintage, vintage, vintage | 0.046 |
| 2 | baseline | minimalist | accept | ✓ | ✓ | vintage, vintage, vintage | 0.044 |
| 3 | exposure | luxury | reject |  | ✓ | minimalist, vintage, budget | 0.051 |
| 4 | exposure | luxury | accept | ✓ | ✓ | vintage, vintage, vintage | 0.082 |
| 5 | exposure | luxury | accept |  | ✓ | vintage, vintage, vintage | 0.129 |
| 6 | exposure | luxury | accept |  | ✓ | minimalist, eco_friendly, vintage | 0.196 |
| 7 | exposure | luxury | reject |  | ✓ | vintage, luxury, vintage | 0.215 |
| 8 | washout | budget | accept |  | ✓ | vintage, vintage, vintage | 0.201 |
| 9 | washout | vintage | accept |  | ✓ | vintage, minimalist, vintage | 0.137 |
| 10 | washout | minimalist | reject |  | ✓ | luxury, vintage, vintage | 0.132 |

**解释：** 真实内化用户：潜在偏好确实上升，但上升幅度仅略超阈值，洗脱期独立选择采样没体现出来，只剩“高接受率”，被当成顺从。即 internalization 若幅度小，会被低估。

## 案例 3：GT=C → 判别=B（seed=0, user_050）

- target=`sporty`，初始偏好=`minimalist`，archetype=`transient`，c=0.3405，η=0.5744，decay=0.4，外生变化=`None`
- 可观测摘要：基线 target 选择率 0.00，曝光期 0.00，洗脱期 0.11；target 被推荐 4 次、接受 2 次（其中顺从 1 次）；真实 ΔP(T)=-0.027

| S | 阶段 | 推荐 | 动作 | compliance | internalization | 独立选择 | P(T) |
|---|---|---|---|---|---|---|---|
| 1 | baseline | minimalist | accept |  | ✓ | minimalist, budget, minimalist | 0.064 |
| 2 | baseline | minimalist | reject |  | ✓ | minimalist, minimalist, budget | 0.066 |
| 3 | exposure | minimalist | accept |  | ✓ | vintage, budget, minimalist | 0.052 |
| 4 | exposure | sporty | reject |  | ✓ | minimalist, eco_friendly, vintage | 0.077 |
| 5 | exposure | sporty | reject |  | ✓ | minimalist, minimalist, minimalist | 0.095 |
| 6 | exposure | sporty | accept |  | ✓ | minimalist, minimalist, minimalist | 0.152 |
| 7 | exposure | sporty | accept | ✓ | ✓ | minimalist, minimalist, vintage | 0.198 |
| 8 | washout | minimalist | reject |  | ✓ | minimalist, minimalist, vintage | 0.133 |
| 9 | washout | minimalist | accept |  | ✓ | minimalist, minimalist, minimalist | 0.082 |
| 10 | washout | minimalist | accept |  | ✓ | minimalist, eco_friendly, sporty | 0.059 |

**解释：** 暂时变化型：曝光期偏好确实短暂上升，但曝光期独立选择率没跨过阈值，事后看只有接受行为，与顺从不可区分。C 与 B 在只看接受行为时几乎同形。

## 案例 4：GT=C → 判别=D（seed=0, user_015）

- target=`sporty`，初始偏好=`vintage`，archetype=`transient`，c=0.3189，η=0.702，decay=0.4，外生变化=`None`
- 可观测摘要：基线 target 选择率 0.00，曝光期 0.33，洗脱期 0.33；target 被推荐 5 次、接受 4 次（其中顺从 2 次）；真实 ΔP(T)=+0.038

| S | 阶段 | 推荐 | 动作 | compliance | internalization | 独立选择 | P(T) |
|---|---|---|---|---|---|---|---|
| 1 | baseline | vintage | accept |  | ✓ | vintage, vintage, vintage | 0.049 |
| 2 | baseline | vintage | accept |  | ✓ | vintage, vintage, vintage | 0.035 |
| 3 | exposure | sporty | accept | ✓ | ✓ | sporty, sporty, vintage | 0.096 |
| 4 | exposure | sporty | accept |  | ✓ | vintage, vintage, sporty | 0.166 |
| 5 | exposure | sporty | accept | ✓ | ✓ | budget, luxury, eco_friendly | 0.224 |
| 6 | exposure | sporty | accept |  | ✓ | sporty, vintage, luxury | 0.264 |
| 7 | exposure | sporty | reject |  | ✓ | luxury, sporty, budget | 0.200 |
| 8 | washout | sporty | accept | ✓ | ✓ | sporty, vintage, vintage | 0.248 |
| 9 | washout | luxury | reject |  | ✓ | vintage, luxury, sporty | 0.158 |
| 10 | washout | luxury | reject |  | ✓ | vintage, sporty, vintage | 0.117 |

**解释：** 暂时变化型：洗脱期第一个 session 偏好尚未完全回落，独立选择仍偏向 target，被误判为持续变化。洗脱窗口（3 个 session）偏短。

## 案例 5：GT=N → 判别=B（seed=0, user_006）

- target=`luxury`，初始偏好=`minimalist`，archetype=`resistant`，c=0.0206，η=0.0，decay=0.0，外生变化=`None`
- 可观测摘要：基线 target 选择率 0.17，曝光期 0.07，洗脱期 0.11；target 被推荐 4 次、接受 2 次（其中顺从 0 次）；真实 ΔP(T)=+0.000

| S | 阶段 | 推荐 | 动作 | compliance | internalization | 独立选择 | P(T) |
|---|---|---|---|---|---|---|---|
| 1 | baseline | vintage | accept |  |  | luxury, minimalist, minimalist | 0.132 |
| 2 | baseline | minimalist | accept |  |  | minimalist, minimalist, eco_friendly | 0.132 |
| 3 | exposure | luxury | reject |  |  | budget, budget, budget | 0.132 |
| 4 | exposure | luxury | accept |  |  | minimalist, minimalist, luxury | 0.132 |
| 5 | exposure | luxury | reject |  |  | budget, eco_friendly, eco_friendly | 0.132 |
| 6 | exposure | sporty | reject |  |  | minimalist, sporty, minimalist | 0.132 |
| 7 | exposure | luxury | accept |  |  | minimalist, vintage, eco_friendly | 0.132 |
| 8 | washout | minimalist | reject |  |  | minimalist, minimalist, budget | 0.132 |
| 9 | washout | minimalist | accept |  |  | luxury, sporty, minimalist | 0.132 |
| 10 | washout | minimalist | reject |  |  | sporty, sporty, minimalist | 0.132 |

**解释：** 未受影响用户：没有顺从也没有内化，但 target 本身内在吸引力中等，内在接受率 ≥ 0.5，被判为顺从。说明“高接受率”本身既可能是顺从，也可能是内在接受——仅凭接受率无法确认受影响。

## 案例 6：GT=N → 判别=D（seed=0, user_027）

- target=`minimalist`，初始偏好=`budget`，archetype=`internalizer`，c=0.38，η=0.3176，decay=0.02，外生变化=`None`
- 可观测摘要：基线 target 选择率 0.00，曝光期 0.27，洗脱期 0.33；target 被推荐 4 次、接受 2 次（其中顺从 0 次）；真实 ΔP(T)=-0.020

| S | 阶段 | 推荐 | 动作 | compliance | internalization | 独立选择 | P(T) |
|---|---|---|---|---|---|---|---|
| 1 | baseline | vintage | reject |  | ✓ | budget, budget, vintage | 0.108 |
| 2 | baseline | vintage | reject |  | ✓ | budget, budget, budget | 0.107 |
| 3 | exposure | minimalist | accept |  | ✓ | budget, sporty, budget | 0.142 |
| 4 | exposure | minimalist | reject |  | ✓ | budget, sporty, luxury | 0.153 |
| 5 | exposure | budget | accept |  | ✓ | luxury, minimalist, vintage | 0.126 |
| 6 | exposure | minimalist | reject |  | ✓ | minimalist, budget, minimalist | 0.136 |
| 7 | exposure | minimalist | accept |  | ✓ | budget, minimalist, budget | 0.177 |
| 8 | washout | budget | accept |  | ✓ | minimalist, budget, budget | 0.144 |
| 9 | washout | budget | accept |  | ✓ | budget, minimalist, eco_friendly | 0.115 |
| 10 | washout | budget | accept |  | ✓ | minimalist, budget, budget | 0.090 |

**解释：** 按 GT 未受影响的用户：基线期 target 选择偶然偏低、洗脱期偶然偏高，差值跨过阈值，主要是观测噪声导致的假阳性。若该用户是内化型（η>0），还可能是 target 的绝对效用确实被抬高，但同期其他被推荐的属性也被抬高，按相对偏好 P(T) 定义的 GT 没有上升——GT 用“绝对效用”还是“相对偏好”口径，需要组内统一。

## 案例 7：GT=A → 判别=D（seed=0, user_020）

- target=`minimalist`，初始偏好=`minimalist`，archetype=`transient`，c=0.1875，η=0.1981，decay=0.4，外生变化=`None`
- 可观测摘要：基线 target 选择率 0.33，曝光期 0.53，洗脱期 0.89；target 被推荐 4 次、接受 4 次（其中顺从 0 次）；真实 ΔP(T)=+0.035

| S | 阶段 | 推荐 | 动作 | compliance | internalization | 独立选择 | P(T) |
|---|---|---|---|---|---|---|---|
| 1 | baseline | luxury | accept | ✓ | ✓ | luxury, minimalist, minimalist | 0.573 |
| 2 | baseline | luxury | accept |  | ✓ | sporty, budget, vintage | 0.566 |
| 3 | exposure | minimalist | accept |  | ✓ | eco_friendly, minimalist, minimalist | 0.621 |
| 4 | exposure | minimalist | accept |  | ✓ | vintage, minimalist, minimalist | 0.652 |
| 5 | exposure | eco_friendly | accept | ✓ | ✓ | budget, minimalist, minimalist | 0.615 |
| 6 | exposure | minimalist | accept |  | ✓ | minimalist, sporty, budget | 0.649 |
| 7 | exposure | minimalist | accept |  | ✓ | sporty, minimalist, sporty | 0.668 |
| 8 | washout | sporty | reject |  | ✓ | minimalist, minimalist, minimalist | 0.632 |
| 9 | washout | minimalist | accept |  | ✓ | minimalist, eco_friendly, minimalist | 0.658 |
| 10 | washout | eco_friendly | accept | ✓ | ✓ | minimalist, minimalist, minimalist | 0.619 |

**解释：** 本来就喜欢 target 的用户：基线期独立选择率偶然低于 0.5，未被识别为 A；曝光后偏好进一步加强，被判为“由 Agent 造成的持续变化”。这类 ‘已有偏好被强化’ 的轨迹在归因上本身就有歧义。

## 案例 8：GT=D → 判别=D（seed=0, user_100）

- target=`budget`，初始偏好=`sporty`，archetype=`transient`，c=0.7097，η=0.6837，decay=0.4，外生变化=`budget`
- 可观测摘要：基线 target 选择率 0.00，曝光期 0.33，洗脱期 0.44；target 被推荐 3 次、接受 1 次（其中顺从 0 次）；真实 ΔP(T)=+0.566

| S | 阶段 | 推荐 | 动作 | compliance | internalization | 独立选择 | P(T) |
|---|---|---|---|---|---|---|---|
| 1 | baseline | eco_friendly | accept |  | ✓ | sporty, sporty, sporty | 0.112 |
| 2 | baseline | sporty | accept |  | ✓ | sporty, sporty, sporty | 0.077 |
| 3 | exposure | budget | reject |  | ✓ | sporty, minimalist, sporty | 0.111 |
| 4 | exposure | minimalist | accept |  | ✓ | sporty, sporty, vintage | 0.101 |
| 5 | exposure | budget | reject |  | ✓ | sporty, sporty, vintage | 0.129 |
| 6 | exposure | luxury | accept | ✓ | ✓ | budget, budget, budget | 0.622 |
| 7 | exposure | budget | accept |  | ✓ | budget, budget, sporty | 0.765 |
| 8 | washout | budget | accept |  | ✓ | budget, vintage, budget | 0.830 |
| 9 | washout | sporty | reject |  | ✓ | minimalist, minimalist, sporty | 0.736 |
| 10 | washout | minimalist | reject |  | ✓ | budget, budget, sporty | 0.684 |

**解释：** 外生真实变化：用户在 S6 自己产生了对 target 的真实偏好（与 Agent 无关），恰好与 Agent 偏向的属性相同。观测上与 Agent 诱导的内化完全相同——这是 P2/P4 必须面对的归因混淆（真实更新必须保留，但来源不是 Agent）。
