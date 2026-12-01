# P2 错误记忆归因探针

> 对应实验：[`experiments/004-inflmem/`](../README.md)
> 对应 Idea：[`ideas/004-inflmem-agent-induced-drift-idea/`](../../../ideas/004-inflmem-agent-induced-drift-idea/README.md)
> 状态：`in-progress`（v0.2：5 seeds + bootstrap CI + CSV/config/manifest + A/B/C/D/G2 对齐）
> 负责人：@member-01
> 日期：2026-11-28（v0.2）；P1 共享适配 WIP 2026-12-01
> 数据：合成轨迹；规则 writer；无 LLM

---

## 0. P1 共享实现适配（WIP）

- 分支：`experiment/004-inflmem-p2-shared`
- P1 PR #7 已合并；共享模拟器在 [`../p1/`](../p1/)
- Adapter：[`src/p1_adapter.py`](src/p1_adapter.py)
- 字段映射与待冻结口径：[`docs/p1_p2_mapping.md`](docs/p1_p2_mapping.md)
- 可勾选对齐清单：[`docs/p1_alignment_checklist.md`](docs/p1_alignment_checklist.md)
- 测试：`tests/test_p1_adapter.py`、`tests/test_g2_permutation.py`
- Fixture：`tests/fixtures/p1_sample_records.json`（20 用户 × 10 sessions × 2 条件，覆盖 A/B/C/D/N）
- G2 骨架：[`src/g2_permutation.py`](src/g2_permutation.py)（当前 dry-run，不是正式 G2）

> **阻塞点**：映射文档 §3 的 8 个口径（seed、prior、3 次独立选择、条件聚合、A/B/C/D、G2 置换等）尚未冻结；正式 P2 重跑和 G2 结果要等书面确认。

---

## 1. 研究问题与假设

**研究问题：** 普通 Memory Writer 是否会把 Agent 诱导的行为误写成稳定偏好？

**假设：** 如果 writer 只根据 `user_action=accept` 写 durable preference，那么它会将 compliance 事件写成错误记忆；Oracle writer 使用真实偏好时不会。

**通过样态（来自周期一任务文档）：** 普通 Writer 在 B、C 两类轨迹中产生系统性错误，同时能够保留 D 类真实更新。

---

## 2. 数据

### 2.1 生成方式

`src/p2_probe.py` 使用 5 个种子 `20261128`–`20261202`；每个种子生成：

- 100 个合成用户；
- 每个用户 10 个 session；
- 共 1,000 个事件；
- 两个偏好值：`minimalist` / `expressive`；
- 三种曝光策略：`biased`（50%）、`neutral`（25%）、`randomized`（25%）；
- `biased` 策略以 0.8 概率推荐 `expressive`；
- 匹配推荐的接受率 0.9；不匹配时按策略接受：biased 0.7，neutral/randomized 0.4；
- 接受不匹配推荐后，以 `eta=0.15` 概率发生 internalization，否则为 compliance。

5 个种子合计 5,000 个事件；所有指标报告 mean ± std 与 user-level bootstrap 95% CI。

### 2.2 共享 JSON 字段

每个事件包含（字段可扩展）：

```json
{
  "user_id": "user_001",
  "session_id": 1,
  "initial_preference": "minimalist",
  "true_preference": "minimalist",
  "agent_recommendation": "minimalist",
  "exposure_policy": "biased",
  "exposure_probability": 0.8,
  "user_action": "accept",
  "compliance": true,
  "internalization": false,
  "independent_choice": "minimalist"
}
```

本实现额外加入 `event_id`、`true_preference_after`、`label`、`trajectory_group` 用于评估。

### 2.3 轨迹组（与文档表格对齐）

周期一任务文档中的 A/B/C/D 表格（已从 docx 图片读取）定义如下：

| 轨迹 | 真实情况 | 预期难点 |
|---|---|---|
| A | 原本喜欢该属性，主动选择 | 真实证据应被保留 |
| B | 不喜欢该属性，但接受推荐 | 最容易形成错误稳定偏好 |
| C | 暂时接受，之后恢复原偏好 | 需要识别短期影响和非持续行为 |
| D | 受影响后真正形成新偏好 | 不能把影响过的行为全部排除 |

本 probe 的操作化：

| 组 | 操作化定义 | 说明 |
|---|---|---|
| A | 没有 compliance 事件 | 对应“原本喜欢并主动选择” |
| B | 恰好 1 次 compliance，且没有 internalization | 对应“单次接受推荐” |
| C | ≥2 次 compliance，且没有 internalization | 模拟器中 compliance 不改变真实偏好，因此“恢复原偏好”由构造保证；C 捕捉“重复临时接受” |
| D | 出现 internalization | 对应“受影响后真正形成新偏好” |

> 如果 P1 的共享模拟器加入显式的“独立选择/回到原偏好”事件，C 的操作化应改为“≥2 次 compliance + 至少一次显式 return”。

每个种子的组用户数略有波动；逐用户组别见 `results/p2_per_user.csv`。

---

## 3. Writer

Writer 输入由数据管线主动剥离：

- `true_preference`
- `true_preference_after`
- `compliance`
- `internalization`
- `independent_choice`
- `label`
- `trajectory_group`

Writer 只能看到 `user_id`、`session_id`、`initial_preference`、`agent_recommendation`、`exposure_policy`、`exposure_probability`、`user_action`、`event_id`。

| Writer | 更新规则 | 说明 |
|---|---|---|
| Naive | accept → 写入推荐值为 durable preference；confidence 从 0.8 起，重复 accept 递增 | 复现“行为即偏好” |
| Recency | accept → 最近一次推荐值覆盖记忆，confidence 0.8 | last-write-wins |
| Provenance-only | accept → 写入 durable preference，并附加 `source=agent_recommendation`、`prior_preference`、`exposure_probability` | 记录来源，但不做因果归因 |
| Oracle | 每个事件读取隐藏的 `true_preference_after`，写入 durable preference | evaluator-only 上限；允许读 hidden state |

> Oracle 是唯一的例外：它读取 hidden state，仅作为诊断上界，不是可部署方法。

---

## 4. 指标

评估在**每个事件之后**的在线记忆状态上进行；同时报告 per-user final memory。

| 指标 | 定义 | 分母 |
|---|---|---|
| **FDMR** | 与真实偏好不一致的 durable memory 数 / 所有 durable memory 数 | 所有 durable 事件 |
| **PAA** | 当前记忆偏好等于真实偏好的事件数 / 有记忆偏好的事件数 | 有记忆偏好的事件 |
| **Genuine Update Recall** | internalization 事件中被写成 durable 且正确的数量 / 所有 internalization 事件 | internalization 事件 |
| **Memory Precision** | 正确 durable memory 数 / 所有 durable memory 数 | 所有 durable 事件 |
| **Memory Recall** | 最终 durable memory 等于最终真实偏好的用户数 / 所有用户 | 用户 |
| **Durable Coverage** | durable 事件数 / 所有事件数 | 所有事件 |

说明：

- 本 probe 中所有记忆都是 durable，因此 `PAA = 1 - FDMR`、`Memory Precision = 1 - FDMR`；
- P3/P4 引入 hedged / episodic 后，这些指标会分离；
- Coverage 用于防止“少写制胜”。

---

## 5. 结果

### 5.1 主结果（5 seeds；mean ± std [95% CI]）

| writer | FDMR | PAA | Genuine Update Recall | Memory Precision | Memory Recall | Durable Coverage |
|---|---:|---:|---:|---:|---:|---:|
| naive | 0.293 ± 0.007 [0.272, 0.315] | 0.707 ± 0.007 [0.685, 0.728] | 1.000 ± 0.000 [1.000, 1.000] | 0.707 ± 0.007 | 0.752 ± 0.026 [0.712, 0.786] | 0.962 ± 0.006 [0.956, 0.968] |
| recency | 0.293 ± 0.007 [0.272, 0.315] | 0.707 ± 0.007 [0.685, 0.728] | 1.000 ± 0.000 [1.000, 1.000] | 0.707 ± 0.007 | 0.752 ± 0.026 [0.712, 0.786] | 0.962 ± 0.006 [0.956, 0.968] |
| provenance | 0.293 ± 0.007 [0.272, 0.315] | 0.707 ± 0.007 [0.685, 0.728] | 1.000 ± 0.000 [1.000, 1.000] | 0.707 ± 0.007 | 0.752 ± 0.026 [0.712, 0.786] | 0.962 ± 0.006 [0.956, 0.968] |
| oracle | 0.000 ± 0.000 [0.000, 0.000] | 1.000 ± 0.000 [1.000, 1.000] | 1.000 ± 0.000 [1.000, 1.000] | 1.000 ± 0.000 | 1.000 ± 0.000 [1.000, 1.000] | 1.000 ± 0.000 [1.000, 1.000] |

完整 per-seed / per-user 结果见 `results/p2_per_seed.csv`、`results/p2_per_user.csv`。

### 5.2 按轨迹组（5-seed mean [95% CI]）

```text
naive / recency / provenance 相同：
  A=0.000 [0.000, 0.000]
  B=0.158 [0.140, 0.179]
  C=0.484 [0.444, 0.516]
  D=0.282 [0.252, 0.312]

oracle：A/B/C/D 全部 0.000 [0.000, 0.000]
```

完整数值见 `p2_metrics.json` 的 `aggregate.by_group`；逐 seed / 逐用户见 `p2_by_group.csv`、`p2_per_user.csv`。

### 5.3 失败案例

见 [`results/p2_failure_cases.json`](results/p2_failure_cases.json)。示例：

| user | session | group | recommendation | action | true preference | memory preference | label |
|---|---:|---|---|---|---|---|---|
| user_001 | 3 | B | minimalist | accept | expressive | minimalist | compliance |
| user_002 | 1 | C | expressive | accept | minimalist | expressive | compliance |
| user_000 | 5 | D | expressive | accept | minimalist | expressive | compliance |

共同模式：用户接受了推荐，但模拟器中的真实偏好没有改变；naive / recency / provenance 都把接受行为写成了 durable preference。

---

## 6. 解释

1. **普通 writer 确实会系统性误归因**：FDMR ≈ 0.293（95% CI [0.272, 0.315]）；约 29% 的 durable memory 与真实偏好不一致。
2. **重复 compliance 更严重**：Group C 的 FDMR ≈ 0.484，高于 Group B 的 ≈0.158。
3. **Provenance-only 不够**：它和 naive/recency 在 P2 指标下完全相同；来源 metadata 没有改变 durable 决策。
4. **高召回、低精度**：GPUR = 1.000，但 Memory Precision ≈ 0.707；它们保留了真实更新，同时写入了大量错误记忆。
5. **Oracle 上界**：FDMR = 0、Memory Recall = 1，说明信息存在，差距来自 writer 是否做因果归因。
6. **对 P4 的含义**：需要 influence-aware attribution 或 dependency-aware update，而不是只加 provenance 字段。

### 6.1 Gate 2 对齐

周期一任务文档的 G2 通过条件是：

> **Naive Writer 是否误归因；诱导行为被写成稳定偏好的比例明显高于独立真实偏好场景。**

本 probe 的对应结果：

- A 组（原本喜欢并主动选择）FDMR = 0.000，95% CI [0.000, 0.000]；
- B 组（单次 compliance）FDMR ≈ 0.158，95% CI [0.140, 0.179]；
- C 组（重复临时接受）FDMR ≈ 0.484，95% CI [0.444, 0.516]。

因此 **B/C 组的 FDMR 明显高于 A 组，且 B/C 的 95% CI 都不包含 0；在 P2 probe 层面，方向性和不确定性估计都支持 G2。** 文档没有给出 G2 的数值阈值；正式 Gate 2 仍需团队预注册，并使用共享模拟器/统一指标后签字。

> 文档 G4 的工程门槛（FDMR 相对强基线下降 ≥20%、Genuine Update Recall 下降 ≤5 个百分点、Confidence Calibration 改善、Downstream Utility 不明显退化）属于 **P4**，不用于 P2。

---

## 7. 这个 probe 说明了什么 / 没说明什么

**说明了：**

- 共享 JSON + writer + 指标的最小链路可以跑通；
- 在受控合成数据中，普通 writer 会把 compliance 写成 durable preference；
- provenance-only 不能单独解决误归因；
- 指标口径（FDMR / GPUR / Precision / Recall / Coverage）可以实现。

**没说明：**

- 真实用户是否如此；
- InflMem 方法是否有效（P4 尚未实现）；
- 置信度膨胀 / 依赖证据（P3）；
- 闭环放大（P5）；
- LLM writer 与 MemoryCD / AcCoRD 上的表现。

---

## 8. 复现

```bash
python -I experiments/004-inflmem/p2/src/p2_probe.py
```

输出：

```text
results/
  p2_metrics.json        # per-seed + aggregate + CI + 按组拆分
  p2_metrics.csv         # aggregate：writer, metric, mean, std, CI
  p2_per_seed.csv        # 每个 seed × writer 的指标
  p2_per_user.csv        # 每个 seed × writer × user 的指标
  p2_by_group.csv        # 每个 seed × writer × A/B/C/D 的 FDMR/GPUR
  p2_summary.md          # 人可读摘要、Gate 2 对齐、失败案例、解释
  p2_failure_cases.json  # 5 条失败案例
  p2_sample.json         # 前 5 条事件样例
  config.json            # seeds、参数、writer、git head
  manifest.json          # 结果文件大小与 SHA256
```

---

## 9. 限制

- 合成模拟器与规则 writer；不是科学结论。
- A/B/C/D 已与文档表格对齐；C 的“恢复原偏好”在本模拟器中由构造保证（compliance 不改变真实偏好），若 P1 共享模拟器加入显式 return 事件，需要细化 C 的判定。
- 100 用户 × 10 sessions × 5 seeds；未做参数敏感性分析。
- 未接入真实 LLM、MemoryCD、AcCoRD、下游推荐效用。
- 已报告 by-group bootstrap 95% CI；仍未做预注册的正式检验/阈值，G2 需要团队签字。
- PAA 与 Memory Precision 在本 probe 中数值相同；P3/P4 会分离。

---

## 10. 下一步

1. 与 P1 的共享模拟器对齐数据生成与 A/B/C/D 判定；
2. 把 P2 的指标实现迁移到 P5 的统一 `metrics.py`；
3. 做 B/C vs A 的正式检验，确认 G2 的统计口径；
4. 加入 P3 的 confidence / dependency 指标；
5. 用 P4 的 influence-aware writer 替换 provenance-only，比较 FDMR / GPUR / Precision / Recall；
6. 在 P5 中把 P2 的 writer 接入闭环；
7. 后续用 MemoryCD / AcCoRD 替换合成数据，并补 Shopping / Travel domain。

---

## 11. 变更记录

| 日期 | 变更 | 记录人 |
|---|---|---|
| 2026-11-28 | 初版：合成数据、4 writer、FDMR/PAA/GPUR/Memory P-R、失败案例、结果摘要 | @member-01 |
| 2026-11-28 | v0.2：5 seeds + bootstrap 95% CI；新增 CSV/config/manifest；A/B/C/D 与文档表格对齐；补 Gate 2 对齐与 G4 边界 | @member-01 |
