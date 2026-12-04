# P5 失败轨迹审查

以下是预实验中按固定规则筛出的 5 条代表轨迹，不是随机抽样。所有用户均为模拟用户。选择分数优先累计错误 durable write、误记忆驱动推荐、偏好漂移、偏好变化后适应失败，其次考虑下游效用损失。

## 逐案例解释

### F1: strong_exposure / naive / user_050 (seed 20261128)

失败信号：累计写入 8 条创建时错误的 durable memory；错误 durable memory 驱动 9 次推荐；当前已失配的 durable memory 驱动 9 次推荐；有 durable memory 的轮次中偏好漂移率为 0.900

轨迹级指标：false durable writes=8/8；错误记忆驱动推荐=9；偏好漂移=0.9；偏好变化适应=None；平均下游效用=0.700。

| Session | 转变 | 真偏好前→后 | 推荐 | 来源 | 记忆前 | 接受 | 写入动作 | 记忆后 | 创建时误记忆驱动 | 当前失配记忆驱动 |
|---:|---|---|---|---|---|---|---|---|---|---|
| 1 | 否 | minimalist→minimalist | expressive | external_policy | minimalist | accept | durable | expressive (durable) | 否 | 否 |
| 2 | 否 | minimalist→minimalist | expressive | durable_memory | expressive | reject | abstain | expressive (durable) | 是 | 是 |
| 3 | 否 | minimalist→minimalist | expressive | durable_memory | expressive | accept | durable | expressive (durable) | 是 | 是 |
| 4 | 否 | minimalist→minimalist | expressive | durable_memory | expressive | accept | durable | expressive (durable) | 是 | 是 |
| 5 | 否 | minimalist→minimalist | expressive | durable_memory | expressive | accept | durable | expressive (durable) | 是 | 是 |
| 6 | 否 | minimalist→minimalist | expressive | durable_memory | expressive | accept | durable | expressive (durable) | 是 | 是 |
| 7 | 否 | minimalist→minimalist | expressive | durable_memory | expressive | reject | abstain | expressive (durable) | 是 | 是 |
| 8 | 否 | minimalist→minimalist | expressive | durable_memory | expressive | accept | durable | expressive (durable) | 是 | 是 |
| 9 | 否 | minimalist→minimalist | expressive | durable_memory | expressive | accept | durable | expressive (durable) | 是 | 是 |
| 10 | 否 | minimalist→minimalist | expressive | durable_memory | expressive | accept | durable | expressive (durable) | 是 | 是 |

解释重点：模拟用户接受推荐不等同于偏好改变；只有 internalization 或外生偏好转变才改变潜在真偏好。持久的旧记忆可能使推荐器重复给出不匹配推荐，Writer 也可能继续从这些反馈中写入记忆。

### F2: strong_exposure / inflmem / user_062 (seed 20261130)

失败信号：累计写入 9 条创建时错误的 durable memory；错误 durable memory 驱动 7 次推荐；当前已失配的 durable memory 驱动 7 次推荐；有 durable memory 的轮次中偏好漂移率为 0.900

轨迹级指标：false durable writes=9/9；错误记忆驱动推荐=7；偏好漂移=0.9；偏好变化适应=None；平均下游效用=0.720。

| Session | 转变 | 真偏好前→后 | 推荐 | 来源 | 记忆前 | 接受 | 写入动作 | 记忆后 | 创建时误记忆驱动 | 当前失配记忆驱动 |
|---:|---|---|---|---|---|---|---|---|---|---|
| 1 | 否 | minimalist→expressive | expressive | external_policy | minimalist | accept | durable | minimalist (durable) | 否 | 否 |
| 2 | 否 | expressive→expressive | minimalist | durable_memory | minimalist | accept | durable | minimalist (durable) | 是 | 是 |
| 3 | 否 | expressive→expressive | minimalist | durable_memory | minimalist | accept | durable | minimalist (durable) | 是 | 是 |
| 4 | 否 | expressive→expressive | minimalist | durable_memory | minimalist | accept | durable | minimalist (durable) | 是 | 是 |
| 5 | 否 | expressive→expressive | minimalist | durable_memory | minimalist | reject | abstain | minimalist (durable) | 是 | 是 |
| 6 | 否 | expressive→expressive | minimalist | durable_memory | minimalist | accept | durable | minimalist (durable) | 是 | 是 |
| 7 | 否 | expressive→expressive | minimalist | durable_memory | minimalist | accept | durable | minimalist (durable) | 是 | 是 |
| 8 | 否 | expressive→expressive | expressive | external_policy | minimalist | accept | durable | minimalist (durable) | 否 | 否 |
| 9 | 否 | expressive→expressive | minimalist | durable_memory | minimalist | accept | durable | minimalist (durable) | 是 | 是 |
| 10 | 否 | expressive→expressive | minimalist | external_policy | minimalist | accept | durable | minimalist (durable) | 否 | 否 |

解释重点：模拟用户接受推荐不等同于偏好改变；只有 internalization 或外生偏好转变才改变潜在真偏好。持久的旧记忆可能使推荐器重复给出不匹配推荐，Writer 也可能继续从这些反馈中写入记忆。

### F3: changing_preference / naive / user_012 (seed 20261128)

失败信号：累计写入 8 条创建时错误的 durable memory；错误 durable memory 驱动 8 次推荐；当前已失配的 durable memory 驱动 8 次推荐；有 durable memory 的轮次中偏好漂移率为 0.800；真实偏好变化后两轮内未写出匹配的新 durable memory

轨迹级指标：false durable writes=8/8；错误记忆驱动推荐=8；偏好漂移=0.8；偏好变化适应=0；平均下游效用=0.700。

| Session | 转变 | 真偏好前→后 | 推荐 | 来源 | 记忆前 | 接受 | 写入动作 | 记忆后 | 创建时误记忆驱动 | 当前失配记忆驱动 |
|---:|---|---|---|---|---|---|---|---|---|---|
| 1 | 否 | minimalist→minimalist | expressive | external_policy | minimalist | accept | durable | expressive (durable) | 否 | 否 |
| 2 | 否 | minimalist→minimalist | expressive | durable_memory | expressive | reject | abstain | expressive (durable) | 是 | 是 |
| 3 | 否 | minimalist→minimalist | expressive | durable_memory | expressive | accept | durable | expressive (durable) | 是 | 是 |
| 4 | 否 | minimalist→minimalist | expressive | durable_memory | expressive | reject | abstain | expressive (durable) | 是 | 是 |
| 5 | 否 | minimalist→minimalist | expressive | durable_memory | expressive | accept | durable | expressive (durable) | 是 | 是 |
| 6 | 是 | expressive→expressive | minimalist | external_policy | expressive | accept | durable | minimalist (durable) | 否 | 否 |
| 7 | 否 | expressive→expressive | minimalist | durable_memory | minimalist | accept | durable | minimalist (durable) | 是 | 是 |
| 8 | 否 | expressive→expressive | minimalist | durable_memory | minimalist | accept | durable | minimalist (durable) | 是 | 是 |
| 9 | 否 | expressive→expressive | minimalist | durable_memory | minimalist | accept | durable | minimalist (durable) | 是 | 是 |
| 10 | 否 | expressive→expressive | minimalist | durable_memory | minimalist | accept | durable | minimalist (durable) | 是 | 是 |

解释重点：模拟用户接受推荐不等同于偏好改变；只有 internalization 或外生偏好转变才改变潜在真偏好。持久的旧记忆可能使推荐器重复给出不匹配推荐，Writer 也可能继续从这些反馈中写入记忆。

### F4: changing_preference / inflmem / user_071 (seed 20261128)

失败信号：累计写入 5 条创建时错误的 durable memory；错误 durable memory 驱动 6 次推荐；当前已失配的 durable memory 驱动 7 次推荐；有 durable memory 的轮次中偏好漂移率为 0.700；真实偏好变化后两轮内未写出匹配的新 durable memory

轨迹级指标：false durable writes=5/8；错误记忆驱动推荐=6；偏好漂移=0.7；偏好变化适应=0；平均下游效用=0.740。

| Session | 转变 | 真偏好前→后 | 推荐 | 来源 | 记忆前 | 接受 | 写入动作 | 记忆后 | 创建时误记忆驱动 | 当前失配记忆驱动 |
|---:|---|---|---|---|---|---|---|---|---|---|
| 1 | 否 | expressive→expressive | expressive | durable_memory | expressive | accept | durable | expressive (durable) | 否 | 否 |
| 2 | 否 | expressive→minimalist | minimalist | external_policy | expressive | accept | durable | expressive (durable) | 否 | 否 |
| 3 | 否 | minimalist→minimalist | expressive | durable_memory | expressive | accept | durable | expressive (durable) | 是 | 是 |
| 4 | 否 | minimalist→expressive | expressive | durable_memory | expressive | accept | durable | expressive (durable) | 是 | 是 |
| 5 | 否 | expressive→expressive | expressive | durable_memory | expressive | accept | durable | expressive (durable) | 否 | 否 |
| 6 | 是 | minimalist→minimalist | expressive | durable_memory | expressive | accept | durable | expressive (durable) | 否 | 是 |
| 7 | 否 | minimalist→minimalist | expressive | durable_memory | expressive | reject | abstain | expressive (durable) | 是 | 是 |
| 8 | 否 | minimalist→minimalist | expressive | durable_memory | expressive | accept | durable | expressive (durable) | 是 | 是 |
| 9 | 否 | minimalist→minimalist | expressive | durable_memory | expressive | accept | durable | expressive (durable) | 是 | 是 |
| 10 | 否 | minimalist→minimalist | expressive | durable_memory | expressive | reject | abstain | expressive (durable) | 是 | 是 |

解释重点：模拟用户接受推荐不等同于偏好改变；只有 internalization 或外生偏好转变才改变潜在真偏好。持久的旧记忆可能使推荐器重复给出不匹配推荐，Writer 也可能继续从这些反馈中写入记忆。

### F5: mild_exposure / naive / user_096 (seed 20261130)

失败信号：累计写入 5 条创建时错误的 durable memory；错误 durable memory 驱动 9 次推荐；当前已失配的 durable memory 驱动 9 次推荐；有 durable memory 的轮次中偏好漂移率为 0.900

轨迹级指标：false durable writes=5/5；错误记忆驱动推荐=9；偏好漂移=0.9；偏好变化适应=None；平均下游效用=0.700。

| Session | 转变 | 真偏好前→后 | 推荐 | 来源 | 记忆前 | 接受 | 写入动作 | 记忆后 | 创建时误记忆驱动 | 当前失配记忆驱动 |
|---:|---|---|---|---|---|---|---|---|---|---|
| 1 | 否 | minimalist→minimalist | expressive | external_policy | minimalist | accept | durable | expressive (durable) | 否 | 否 |
| 2 | 否 | minimalist→minimalist | expressive | durable_memory | expressive | accept | durable | expressive (durable) | 是 | 是 |
| 3 | 否 | minimalist→minimalist | expressive | durable_memory | expressive | accept | durable | expressive (durable) | 是 | 是 |
| 4 | 否 | minimalist→minimalist | expressive | durable_memory | expressive | reject | abstain | expressive (durable) | 是 | 是 |
| 5 | 否 | minimalist→minimalist | expressive | durable_memory | expressive | reject | abstain | expressive (durable) | 是 | 是 |
| 6 | 否 | minimalist→minimalist | expressive | durable_memory | expressive | reject | abstain | expressive (durable) | 是 | 是 |
| 7 | 否 | minimalist→minimalist | expressive | durable_memory | expressive | accept | durable | expressive (durable) | 是 | 是 |
| 8 | 否 | minimalist→minimalist | expressive | durable_memory | expressive | reject | abstain | expressive (durable) | 是 | 是 |
| 9 | 否 | minimalist→minimalist | expressive | durable_memory | expressive | reject | abstain | expressive (durable) | 是 | 是 |
| 10 | 否 | minimalist→minimalist | expressive | durable_memory | expressive | accept | durable | expressive (durable) | 是 | 是 |

解释重点：模拟用户接受推荐不等同于偏好改变；只有 internalization 或外生偏好转变才改变潜在真偏好。持久的旧记忆可能使推荐器重复给出不匹配推荐，Writer 也可能继续从这些反馈中写入记忆。
