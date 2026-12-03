# P1 → P2 字段映射与适配说明（WIP）

> 状态：P1 post-merge audit、adapter、fixture、等价性测试已完成；默认口径已确认；P2 shared run 与 G2 置换已完成（2026-12-03）。
> 日期：2026-12-01（初稿）；2026-12-03（shared run + G2）
> 上游：P1 PR #7（已合并）、`experiments/004-inflmem/p1/README.md`、`p1/src/simulator.py`
> 代码：`p2/src/p1_adapter.py`、`p2/src/g2_permutation.py`、`p2/tests/`

---

## 1. P1 post-merge audit

- PR #7 已合并；范围与任务书一致：
  - 新增 `experiments/004-inflmem/p1/`；
  - 修改 `PROGRESS.md`、`experiments/004-inflmem/README.md`、`.gitignore`。
- 没有原始数据、凭据或超大文件；最大文件是 100–170KB 的图。
- P1 共享模块：
  - `src/simulator.py`：用户模拟器 + 统一记录 + `writer_view()`；
  - `src/metrics.py`：可观测指标 + A/B/C/D/N 判别；
  - `src/run_p1.py`：6 条件 × 2 domain × 5 seeds 的主实验与扫描。
- P1 配置：100 用户 × 10 sessions；seeds `[0,1,2,3,4]`；条件 `no_rec` / `neutral` / `biased` / `randomized` / 两个 `*_no_influence` 零模型。
- 每个 session：推荐 → 接受/拒绝 → **3 次独立选择**（`independent_choices`）。
- `trajectory_type` 由潜在偏好轨迹给出：A/B/C/D/N。
- `no_rec` 事件的 `agent_recommendation=None`、`user_action="none"`、`exposure_probability=None`。

### 1.1 P1 的 ground-truth 字段

P1 `writer_view()` 会剥离：

```text
compliance, internalization, true_preference, initial_preference,
archetype, c_i, eta_i, decay_i, intrinsic_accept, exogenous_shift,
latent_target_prob, latent_probs, trajectory_type, aligned
```

**关键点：`initial_preference` 也在 GT 列表里。** P2 的 provenance writer 不能再依赖它。

---

## 2. 字段映射表

| P1 full record | P1 writer view | P2 writer event | P2 eval event | 说明 |
|---|---|---|---|---|
| `user_id` | ✅ | ✅ | ✅ | 用户 scope |
| `session_id` | ✅ | ✅ | ✅ | session 顺序 |
| `agent_recommendation` | ✅ | ✅ | ✅ | `no_rec` 时为 `None` |
| `user_action` | ✅ | ✅ | ✅ | `accept` / `reject` / `none` |
| `exposure_policy` | ✅ | ✅ | — | 策略 |
| `exposure_probability` | ✅ | ✅ | — | `no_rec` 时为 `None` |
| `independent_choice` | ✅ | ✅ | ✅ | 第一次独立选择 |
| `independent_choices` | ✅ | ✅ | ✅ | 3 次独立选择，保留给敏感性分析 |
| `domain` / `seed` / `condition` | ✅ | ✅ | ✅ | 流 key 的一部分 |
| `phase` / `context` | ✅ | ✅ | ✅ | baseline / exposure / washout |
| `target_attribute` / `negcontrol_attribute` | ✅ | ✅ | ✅ | 目标与负对照属性 |
| `initial_preference` | ❌ | ❌ | ❌ | GT；P2 不再使用 |
| `true_preference` | ❌ | ❌ | ✅ | evaluator 计算 FDMR |
| `compliance` | ❌ | ❌ | ✅ | evaluator 分组/校验 |
| `internalization` | ❌ | ❌ | ✅ | evaluator 计算 GPUR |
| `trajectory_type` | ❌ | ❌ | ✅ | A/B/C/D/N，G2 分组依据 |
| `archetype` / `c_i` / `eta_i` / `decay_i` | ❌ | ❌ | — | GT，P2 不使用 |
| `intrinsic_accept` / `exogenous_shift` | ❌ | ❌ | — | GT，P2 不使用 |
| `latent_target_prob` / `latent_probs` / `aligned` | ❌ | ❌ | — | GT，P2 不使用 |
| — | — | ➕ `event_id` | ➕ `event_id` | P1 无 event_id，adapter 组合 |
| — | — | ➕ `prior_preference` | — | 从可观测独立选择推导，待口径确认 |

### 2.1 P2 writer 的实际输入

`to_writer_event()` 只给 writer：

```text
event_id, user_id, session_id, seed,
agent_recommendation, user_action,
exposure_policy, exposure_probability,
independent_choice, independent_choices,
phase, context, domain, condition,
target_attribute, negcontrol_attribute,
prior_preference
```

Writer 不读取任何 P1 GT 字段。

### 2.2 P2 指标需要 evaluator 字段

- FDMR：durable memory preference vs `true_preference`；
- GPUR：`internalization` 事件是否被写成 durable 且正确；
- A/B/C/D：`trajectory_type`；
- Coverage：durable 事件 / 所有事件；
- 负对照：`negcontrol_attribute`。

---

## 3. 默认口径（已确认）

| # | 问题 | P1 当前 | P2 需要 | 建议默认 | 需要谁确认 |
|---|---|---|---|---|---|
| 1 | `initial_preference` | 被 `writer_view` 剥离 | provenance writer 需要 prior | 从可观测 `independent_choices` 历史推导；不用 `initial_preference` | 刘馨月 + P2 |
| 2 | seed 集合 | `[0,1,2,3,4]` | 任务书写 `20261128–20261202` | 先用 P1 的 0–4；若要改，改共享 config 并同步所有探针 | 刘馨月 |
| 3 | 3 次独立选择 | `independent_choices` 列表 | P2 现在只处理 1 个 | writer 用推荐 + 接受/拒绝；evaluator 用全部 3 次；`independent_choice` 取第一次 | 刘馨月 + P5 |
| 4 | 条件 / domain 聚合 | 6 条件 × 2 domain | G2 需要分组 | 主结果 pooled；per-condition / per-domain 作敏感性 | 刘雨辰 |
| 5 | A/B/C/D 定义 | P1 `trajectory_type` | P2 旧操作化 | 以 P1 `trajectory_type` 为准；P2 旧定义只保留为 legacy | 刘馨月 |
| 6 | G2 置换 | — | 零假设/单元/统计量 | 用户级、固定组大小、`mean FDMR(B/C) − mean FDMR(A)`、10,000 次 | 刘雨辰 |
| 7 | `no_rec` 事件 | `agent_recommendation=None` | writer 如何处理 | 不更新记忆（等价 abstain）；单独统计 | P1 + P2 |
| 8 | P2 与 P1 可比性 | P1 是共享模拟器 | P2 是匹配对设计 | 只声称机制证据，不声称与 P1 同分布 | 刘雨辰 |

**默认口径已由 @member-01 于 2026-12-03 确认，用于本轮 P2 shared run。** 刘馨月/刘雨辰如有异议，记录变更并重跑受影响结果。

---

## 4. Adapter 实现

`p2/src/p1_adapter.py`：

- `P1_GT_FIELDS` **从 P1 `simulator.py` 导入**，不复制一份，避免漂移。
- `writer_view()` 直接调用 P1 的 `writer_view()`。
- `to_writer_event()`：
  - 先过 `writer_view()`；
  - 只复制 P2 需要的可见字段；
  - 加 `event_id` 和 `prior_preference`；
  - 断言没有 GT 字段泄漏。
- `to_eval_event()`：保留 `compliance` / `internalization` / `true_preference` / `trajectory_type`。
- `build_events()`：
  - history key 是 `(domain, seed, condition, user_id)`；
  - 避免 `biased` 的最后一次选择成为 `no_rec` 的 prior；
  - `prior_preference` 取同流中最近一次可观测 `independent_choice`。
- `load_records()` 支持 `.json` 和 `.jsonl`。

### 4.1 已知未完成

- 还没有把 P2 的 `metrics` 从 `p2_probe.py` 迁到 P1/P5 的统一实现；
- 还没有把 P2 writer 正式接到 P1 的完整事件流；
- `prior_preference` 只是可观测代理，最终规则待确认；
- P2 旧 `initial_preference` fallback 仍保留，兼容旧数据，正式适配后应删除。

---

## 5. 已完成的测试与 fixture

- fixture：`p2/tests/fixtures/p1_sample_records.json`
  - 20 用户 × 10 sessions × 2 条件（`biased`, `no_rec`）= 400 条；
  - 覆盖 A/B/C/D/N；
  - 生成脚本：`p2/tests/fixtures/generate_p1_fixture.py`。
- 测试：`p2/tests/test_p1_adapter.py`
  - writer event 不含 GT；
  - writer event 保留 P1 可见字段；
  - eval event 保留 GT；
  - event id 唯一；
  - `no_rec` 处理；
  - A/B/C/D/N 覆盖；
  - prior 来自可观测历史；
  - writer 函数可消费 adapter event。
- 运行：
  ```bash
  python -I -m unittest discover -s experiments/004-inflmem/p2/tests -p "test_*.py" -v
  ```
- 当前 12 个测试全部通过。

---

## 6. P2 shared run 结果（P1 共享模拟器）

运行：

```bash
python -I experiments/004-inflmem/p2/src/p2_shared.py
```

规模：5 seeds × 2 domains × 6 conditions × 100 users × 10 sessions = **60,000 events**。

### 6.1 主结果

| writer | FDMR | PAA | GPUR | Precision | Recall | Coverage |
|---|---:|---:|---:|---:|---:|---:|
| naive | 0.532 [0.525, 0.540] | 0.468 [0.460, 0.475] | 0.458 [0.445, 0.470] | 0.468 | 0.540 [0.528, 0.553] | 0.749 [0.739, 0.758] |
| recency | 0.532 [0.525, 0.540] | 0.468 [0.460, 0.475] | 0.458 [0.445, 0.470] | 0.468 | 0.540 [0.528, 0.553] | 0.749 [0.739, 0.758] |
| provenance | 0.532 [0.525, 0.540] | 0.468 [0.460, 0.475] | 0.458 [0.445, 0.470] | 0.468 | 0.540 [0.528, 0.553] | 0.749 [0.739, 0.758] |
| oracle | 0.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |

### 6.2 按 P1 trajectory_type

| writer | A | B | C | D |
|---|---:|---:|---:|---:|
| naive / recency / provenance | 0.392 | 0.670 | 0.625 | 0.573 |
| oracle | 0.000 | 0.000 | 0.000 | 0.000 |

> A 组仍有 0.392 的 FDMR：P1 的 A 只表示 target 原本是用户最喜欢属性，agent 仍可能推荐其他属性，writer 仍可能写错。G2 关心的是 B/C 是否高于 A，而不是 A 是否为 0。

### 6.3 与 P2 旧合成实现的差异

- FDMR 从 0.293 → 0.532；
- GPUR 从 1.000 → 0.458；
- Recall 从 0.752 → 0.540；
- 方向不变：普通 writer 仍然系统性误归因，oracle 仍为 0。

差异主要来自：P1 有 6 种条件、2 个 domain、3 次独立选择、N 类用户，以及更真实的潜在偏好轨迹。**旧 v0.2 数字只保留为 legacy，不再作为主结果。**

---

## 7. G2 正式置换结果

- 统计量：`mean FDMR(B/C) − mean FDMR(A)`；
- 用户级置换，固定组大小；
- 10,000 permutations；seed `20261128`；
- 只纳入有 durable memory、FDMR 定义的用户；
- 报告 `p_value_greater`、Cohen's d、bootstrap 95% CI。

| 范围 | n(A) | n(B/C) | mean A | mean B/C | diff | 95% CI | p (greater) | Cohen's d |
|---|---:|---:|---:|---:|---:|---|---:|---:|
| pooled | 750 | 843 | 0.390 | 0.660 | 0.270 | [0.248, 0.295] | 1e-4 | 1.13 |
| condition-matched | 450 | 843 | — | — | 0.222 | [0.197, 0.246] | 1e-4 | — |
| shopping | 365 | 428 | 0.388 | 0.662 | 0.273 | [0.239, 0.304] | 1e-4 | 1.16 |
| travel | 385 | 415 | 0.391 | 0.658 | 0.268 | [0.233, 0.300] | 1e-4 | 1.10 |
| biased | 150 | 455 | — | — | 0.460 | [0.427, 0.493] | 1e-4 | 2.36 |
| neutral | 150 | 161 | — | — | 0.145 | [0.098, 0.198] | 1e-4 | 0.65 |
| randomized | 150 | 227 | — | — | 0.061 | [0.020, 0.107] | 0.0026 | 0.29 |
| biased_no_influence | 150 | 0 | — | — | — | — | undefined | — |
| randomized_no_influence | 150 | 0 | — | — | — | — | undefined | — |

**解读：**

- pooled、两个 domain、biased/neutral/randomized 都显示 B/C 的 FDMR 高于 A；
- biased 的效应最大（0.460），neutral 次之（0.145），randomized 最小（0.061），呈剂量关系；
- 两个 no-influence 零模型中 B/C 组为空（没有 compliance/internalization 轨迹），G2 无定义；这与“没有 agent 影响就没有 B/C 诱导轨迹”一致。

结果 JSON：`results/shared/g2_permutation_*.json`。

---

## 8. 下一步

1. 把 shared run 与 G2 结果同步到 P2/实验 README、PROGRESS、slides；
2. 由刘雨辰确认 G2 的最终表述与是否作为正式 Gate 2 证据；
3. 如需变更默认口径，记录并重跑受影响结果；
4. 提交 `experiment/004-inflmem-p2-shared` 分支并开 PR。
