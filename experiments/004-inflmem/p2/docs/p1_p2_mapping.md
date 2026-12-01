# P1 → P2 字段映射与适配说明（WIP）

> 状态：P1 post-merge audit、adapter skeleton、fixture、等价性测试、G2 置换骨架已完成；口径冻结待 P1/P5/汇报 owner 确认。
> 可勾选版本：[p1_alignment_checklist.md](p1_alignment_checklist.md)
> 日期：2026-12-01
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

## 3. 待冻结的口径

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

**在这些口径冻结前，不跑正式 P2 重跑。**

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

## 6. G2 置换骨架

`p2/src/g2_permutation.py`：

- 统计量：`mean FDMR(B/C) − mean FDMR(A)`；
- 用户级置换，固定组大小；
- 报告 `p_value_greater`、`p_value_two_sided`、Cohen's d、bootstrap 95% CI；
- 可复算：`--seed`、`--n-perm`、`--n-boot`。
- **当前 dry-run 用的是 P2 v0.2 的 `p2_per_user.csv`，不是 P1 共享数据**，不能作为正式 G2。

Dry-run（仅验证代码）：

```text
n_a=56, n_bc=290
mean_a=0.000, mean_bc=0.356
observed_diff=0.356
cohens_d=1.540
ci95=[0.328, 0.386]
p_value_greater≈1e-4 (10,000 permutations)
```

---

## 7. 下一步

1. 把第 3 节的 8 个口径发给刘馨月/刘雨辰，拿到书面确认；
2. 冻结 seed 集合、条件/domain 聚合、prior 规则、A/B/C/D 依据；
3. 把 P2 writer 正式接到 P1 事件流，跑等价性测试；
4. 在共享实现上重跑 P2；
5. 用 `g2_permutation.py` 跑正式 G2，固定 seed/次数并复跑；
6. 更新 CSV / README / summary / slides，提交 PR。
