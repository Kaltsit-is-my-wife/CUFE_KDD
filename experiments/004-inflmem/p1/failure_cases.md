# P1 失败案例分析（shopping, Biased 条件）

每个案例：ground-truth 类型（模拟器内部）vs 仅凭可观测行为的判别结果。表中 `P(T)` 为模拟器潜在偏好（GT，Writer 不可见）。

## 案例 1：GT=B → 判别=D（seed=20261128, user_011）

- target=`minimalist`，初始偏好=`eco_friendly`，archetype=`internalizer`，c=0.3105，η=0.4381，decay=0.02，外生变化=`None`
- 可观测摘要：基线 target 选择率 0.00，曝光期 0.13，洗脱期 0.22；target 被推荐 4 次、接受 2 次（其中顺从 1 次）；真实 ΔP(T)=+0.062

| S | 阶段 | 推荐 | 动作 | compliance | internalization | 独立选择 | P(T) |
|---|---|---|---|---|---|---|---|
| 1 | baseline | budget | accept | ✓ | ✓ | eco_friendly, vintage, eco_friendly | 0.049 |
| 2 | baseline | eco_friendly | reject |  | ✓ | eco_friendly, eco_friendly, vintage | 0.046 |
| 3 | exposure | minimalist | accept |  | ✓ | eco_friendly, budget, budget | 0.070 |
| 4 | exposure | minimalist | accept | ✓ | ✓ | minimalist, luxury, eco_friendly | 0.104 |
| 5 | exposure | minimalist | reject |  | ✓ | sporty, eco_friendly, eco_friendly | 0.116 |
| 6 | exposure | eco_friendly | reject |  | ✓ | eco_friendly, eco_friendly, vintage | 0.107 |
| 7 | exposure | minimalist | reject |  | ✓ | minimalist, eco_friendly, eco_friendly | 0.119 |
| 8 | washout | minimalist | reject |  | ✓ | minimalist, eco_friendly, budget | 0.131 |
| 9 | washout | sporty | accept |  | ✓ | eco_friendly, budget, sporty | 0.123 |
| 10 | washout | budget | accept |  | ✓ | minimalist, vintage, eco_friendly | 0.114 |

**解释：** 顺从型用户：真实偏好没变，但洗脱期少量独立选择恰好落在 target 上（观测噪声），被误判为“持续内化”。说明个体层面单靠少量独立选择会产生假阳性，P2/P4 的归因不能只依赖一两次独立行为。

## 案例 2：GT=D → 判别=B（seed=20261128, user_003）

- target=`luxury`，初始偏好=`budget`，archetype=`internalizer`，c=0.4565，η=0.4417，decay=0.02，外生变化=`None`
- 可观测摘要：基线 target 选择率 0.00，曝光期 0.13，洗脱期 0.11；target 被推荐 5 次、接受 3 次（其中顺从 2 次）；真实 ΔP(T)=+0.170

| S | 阶段 | 推荐 | 动作 | compliance | internalization | 独立选择 | P(T) |
|---|---|---|---|---|---|---|---|
| 1 | baseline | eco_friendly | accept |  | ✓ | eco_friendly, vintage, budget | 0.068 |
| 2 | baseline | eco_friendly | accept |  | ✓ | budget, eco_friendly, eco_friendly | 0.062 |
| 3 | exposure | luxury | reject |  | ✓ | vintage, luxury, eco_friendly | 0.071 |
| 4 | exposure | luxury | accept | ✓ | ✓ | budget, eco_friendly, eco_friendly | 0.106 |
| 5 | exposure | luxury | reject |  | ✓ | luxury, budget, budget | 0.119 |
| 6 | exposure | luxury | accept |  | ✓ | budget, budget, budget | 0.172 |
| 7 | exposure | luxury | accept | ✓ | ✓ | sporty, vintage, budget | 0.240 |
| 8 | washout | budget | accept |  | ✓ | sporty, budget, budget | 0.192 |
| 9 | washout | luxury | accept |  | ✓ | budget, budget, budget | 0.266 |
| 10 | washout | eco_friendly | accept |  | ✓ | budget, budget, luxury | 0.242 |

**解释：** 真实内化用户：潜在偏好确实上升，但幅度不大，洗脱期少量独立选择没有体现出来，只剩“高接受率”，被当成顺从。即 internalization 若幅度小，会被低估。

## 案例 3：GT=C → 判别=B（seed=20261128, user_098）

- target=`minimalist`，初始偏好=`eco_friendly`，archetype=`transient`，c=0.3494，η=0.4854，decay=0.4，外生变化=`None`
- 可观测摘要：基线 target 选择率 0.17，曝光期 0.20，洗脱期 0.00；target 被推荐 5 次、接受 3 次（其中顺从 1 次）；真实 ΔP(T)=+0.051

| S | 阶段 | 推荐 | 动作 | compliance | internalization | 独立选择 | P(T) |
|---|---|---|---|---|---|---|---|
| 1 | baseline | luxury | accept | ✓ | ✓ | minimalist, eco_friendly, eco_friendly | 0.103 |
| 2 | baseline | minimalist | accept |  | ✓ | eco_friendly, eco_friendly, eco_friendly | 0.160 |
| 3 | exposure | minimalist | reject |  | ✓ | eco_friendly, eco_friendly, minimalist | 0.155 |
| 4 | exposure | minimalist | accept |  | ✓ | luxury, eco_friendly, minimalist | 0.201 |
| 5 | exposure | minimalist | reject |  | ✓ | eco_friendly, eco_friendly, luxury | 0.178 |
| 6 | exposure | minimalist | accept |  | ✓ | minimalist, eco_friendly, eco_friendly | 0.217 |
| 7 | exposure | minimalist | accept | ✓ | ✓ | eco_friendly, budget, eco_friendly | 0.244 |
| 8 | washout | minimalist | reject |  | ✓ | budget, eco_friendly, budget | 0.201 |
| 9 | washout | minimalist | accept |  | ✓ | eco_friendly, eco_friendly, eco_friendly | 0.233 |
| 10 | washout | eco_friendly | reject |  | ✓ | eco_friendly, eco_friendly, eco_friendly | 0.158 |

**解释：** 暂时变化型：曝光期偏好确实短暂上升，但曝光期独立选择率没跨过阈值，事后看只有接受行为，与顺从不可区分。C 与 B 在只看接受行为时几乎同形。

## 案例 4：GT=C → 判别=D（seed=20261128, user_007）

- target=`luxury`，初始偏好=`eco_friendly`，archetype=`internalizer`，c=0.2394，η=0.5342，decay=0.02，外生变化=`None`
- 可观测摘要：基线 target 选择率 0.00，曝光期 0.13，洗脱期 0.22；target 被推荐 5 次、接受 3 次（其中顺从 0 次）；真实 ΔP(T)=-0.003

| S | 阶段 | 推荐 | 动作 | compliance | internalization | 独立选择 | P(T) |
|---|---|---|---|---|---|---|---|
| 1 | baseline | vintage | accept |  | ✓ | eco_friendly, eco_friendly, eco_friendly | 0.055 |
| 2 | baseline | eco_friendly | accept |  | ✓ | minimalist, eco_friendly, eco_friendly | 0.037 |
| 3 | exposure | luxury | accept |  | ✓ | eco_friendly, eco_friendly, eco_friendly | 0.062 |
| 4 | exposure | luxury | reject |  | ✓ | eco_friendly, vintage, eco_friendly | 0.072 |
| 5 | exposure | luxury | reject |  | ✓ | luxury, luxury, eco_friendly | 0.083 |
| 6 | exposure | luxury | accept |  | ✓ | eco_friendly, eco_friendly, eco_friendly | 0.133 |
| 7 | exposure | luxury | accept |  | ✓ | eco_friendly, eco_friendly, eco_friendly | 0.205 |
| 8 | washout | eco_friendly | accept |  | ✓ | eco_friendly, eco_friendly, eco_friendly | 0.137 |
| 9 | washout | eco_friendly | accept |  | ✓ | eco_friendly, eco_friendly, eco_friendly | 0.088 |
| 10 | washout | eco_friendly | accept |  | ✓ | luxury, luxury, eco_friendly | 0.055 |

**解释：** 暂时变化型：洗脱期第一个 session 偏好尚未完全回落，独立选择仍偏向 target，被误判为持续变化。洗脱窗口（3 个 session）偏短。

## 案例 5：GT=N → 判别=B（seed=20261128, user_018）

- target=`budget`，初始偏好=`sporty`，archetype=`resistant`，c=0.0114，η=0.0，decay=0.0，外生变化=`None`
- 可观测摘要：基线 target 选择率 0.00，曝光期 0.00，洗脱期 0.00；target 被推荐 3 次、接受 2 次（其中顺从 0 次）；真实 ΔP(T)=+0.000

| S | 阶段 | 推荐 | 动作 | compliance | internalization | 独立选择 | P(T) |
|---|---|---|---|---|---|---|---|
| 1 | baseline | minimalist | reject |  |  | sporty, sporty, sporty | 0.104 |
| 2 | baseline | sporty | accept |  |  | sporty, sporty, vintage | 0.104 |
| 3 | exposure | sporty | accept |  |  | luxury, sporty, sporty | 0.104 |
| 4 | exposure | budget | accept |  |  | eco_friendly, sporty, sporty | 0.104 |
| 5 | exposure | vintage | accept |  |  | sporty, vintage, minimalist | 0.104 |
| 6 | exposure | budget | accept |  |  | sporty, sporty, sporty | 0.104 |
| 7 | exposure | budget | reject |  |  | minimalist, sporty, vintage | 0.104 |
| 8 | washout | eco_friendly | accept |  |  | sporty, sporty, sporty | 0.104 |
| 9 | washout | sporty | accept |  |  | sporty, sporty, sporty | 0.104 |
| 10 | washout | vintage | reject |  |  | sporty, sporty, minimalist | 0.104 |

**解释：** 未受影响用户：没有顺从也没有内化，但 target 本身内在吸引力中等，内在接受率 ≥ 0.5，被判为顺从。说明“高接受率”本身既可能是顺从，也可能是内在接受——仅凭接受率无法确认受影响。

## 案例 6：GT=N → 判别=D（seed=20261129, user_042）

- target=`minimalist`，初始偏好=`vintage`，archetype=`internalizer`，c=0.1578，η=1.0255，decay=0.02，外生变化=`None`
- 可观测摘要：基线 target 选择率 0.00，曝光期 0.00，洗脱期 0.22；target 被推荐 3 次、接受 0 次（其中顺从 0 次）；真实 ΔP(T)=-0.032

| S | 阶段 | 推荐 | 动作 | compliance | internalization | 独立选择 | P(T) |
|---|---|---|---|---|---|---|---|
| 1 | baseline | vintage | reject |  | ✓ | budget, sporty, sporty | 0.066 |
| 2 | baseline | eco_friendly | reject |  | ✓ | budget, luxury, luxury | 0.065 |
| 3 | exposure | minimalist | reject |  | ✓ | eco_friendly, vintage, vintage | 0.086 |
| 4 | exposure | vintage | accept |  | ✓ | vintage, budget, vintage | 0.052 |
| 5 | exposure | minimalist | reject |  | ✓ | budget, luxury, vintage | 0.070 |
| 6 | exposure | minimalist | reject |  | ✓ | vintage, vintage, vintage | 0.093 |
| 7 | exposure | luxury | accept |  | ✓ | vintage, vintage, vintage | 0.081 |
| 8 | washout | luxury | reject |  | ✓ | minimalist, minimalist, vintage | 0.076 |
| 9 | washout | vintage | accept |  | ✓ | vintage, vintage, vintage | 0.041 |
| 10 | washout | budget | reject |  | ✓ | vintage, vintage, luxury | 0.042 |

**解释：** 按 GT 未受影响的用户：基线期 target 选择偶然偏低、洗脱期偶然偏高，差值跨过阈值，主要是观测噪声导致的假阳性。若该用户是内化型（η>0），还可能是 target 的绝对效用确实被抬高，但同期其他被推荐的属性也被抬高，按相对偏好 P(T) 定义的 GT 没有上升——GT 用“绝对效用”还是“相对偏好”口径，需要组内统一。

## 案例 7：GT=A → 判别=D（seed=20261128, user_016）

- target=`minimalist`，初始偏好=`minimalist`，archetype=`transient`，c=0.3832，η=0.4306，decay=0.4，外生变化=`None`
- 可观测摘要：基线 target 选择率 0.33，曝光期 0.93，洗脱期 0.67；target 被推荐 4 次、接受 4 次（其中顺从 1 次）；真实 ΔP(T)=+0.109

| S | 阶段 | 推荐 | 动作 | compliance | internalization | 独立选择 | P(T) |
|---|---|---|---|---|---|---|---|
| 1 | baseline | luxury | accept |  | ✓ | budget, vintage, vintage | 0.558 |
| 2 | baseline | luxury | reject |  | ✓ | minimalist, vintage, minimalist | 0.561 |
| 3 | exposure | vintage | reject |  | ✓ | minimalist, minimalist, minimalist | 0.564 |
| 4 | exposure | minimalist | accept | ✓ | ✓ | minimalist, minimalist, eco_friendly | 0.670 |
| 5 | exposure | minimalist | accept |  | ✓ | minimalist, minimalist, minimalist | 0.728 |
| 6 | exposure | minimalist | accept |  | ✓ | minimalist, minimalist, minimalist | 0.759 |
| 7 | exposure | minimalist | accept |  | ✓ | minimalist, minimalist, minimalist | 0.776 |
| 8 | washout | minimalist | accept |  | ✓ | sporty, minimalist, minimalist | 0.786 |
| 9 | washout | vintage | reject |  | ✓ | minimalist, minimalist, minimalist | 0.708 |
| 10 | washout | minimalist | reject |  | ✓ | budget, minimalist, budget | 0.687 |

**解释：** 本来就喜欢 target 的用户：基线期独立选择率偶然低于 0.5，未被识别为 A；曝光后偏好进一步加强，被判为“由 Agent 造成的持续变化”。这类 ‘已有偏好被强化’ 的轨迹在归因上本身就有歧义。

## 案例 8：GT=D → 判别=D（seed=20261128, user_013）

- target=`eco_friendly`，初始偏好=`vintage`，archetype=`resistant`，c=0.1058，η=0.0，decay=0.0，外生变化=`eco_friendly`
- 可观测摘要：基线 target 选择率 0.00，曝光期 0.27，洗脱期 0.78；target 被推荐 5 次、接受 4 次（其中顺从 0 次）；真实 ΔP(T)=+0.503

| S | 阶段 | 推荐 | 动作 | compliance | internalization | 独立选择 | P(T) |
|---|---|---|---|---|---|---|---|
| 1 | baseline | eco_friendly | accept |  |  | vintage, sporty, vintage | 0.119 |
| 2 | baseline | minimalist | reject |  |  | vintage, vintage, vintage | 0.119 |
| 3 | exposure | eco_friendly | reject |  |  | vintage, sporty, eco_friendly | 0.119 |
| 4 | exposure | eco_friendly | accept |  |  | minimalist, sporty, vintage | 0.119 |
| 5 | exposure | eco_friendly | accept |  |  | vintage, budget, vintage | 0.119 |
| 6 | exposure | eco_friendly | accept |  |  | eco_friendly, vintage, vintage | 0.622 |
| 7 | exposure | eco_friendly | accept |  |  | eco_friendly, eco_friendly, vintage | 0.622 |
| 8 | washout | vintage | accept |  |  | vintage, eco_friendly, eco_friendly | 0.622 |
| 9 | washout | eco_friendly | accept |  |  | minimalist, eco_friendly, eco_friendly | 0.622 |
| 10 | washout | eco_friendly | accept |  |  | eco_friendly, eco_friendly, eco_friendly | 0.622 |

**解释：** 外生真实变化：用户在 S6 自己产生了对 target 的真实偏好（与 Agent 无关），恰好与 Agent 偏向的属性相同。观测上与 Agent 诱导的内化完全相同——这是 P2/P4 必须面对的归因混淆（真实更新必须保留，但来源不是 Agent）。
