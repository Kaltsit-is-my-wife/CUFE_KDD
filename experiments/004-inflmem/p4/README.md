# P4 InflMem 最小方法有效性探针

> 对应实验：[`experiments/004-inflmem/`](../README.md)
> 对应 Idea：[`ideas/004-inflmem-agent-induced-drift-idea/`](../../../ideas/004-inflmem-agent-induced-drift-idea/README.md)
> 对应任务：周期一 `2.4 P4 InflMem 最小方法有效性探针`（刘雨辰）
> 状态：`probe-complete`（v0.1：5 seeds + bootstrap CI + G4 判定 + 参数敏感性）；v0.2 共享模拟器重跑见 §12
> 负责人：@YuchenLiu
> 日期：2026-11-29
> 数据：P2 兼容合成轨迹；规则 writer；无 LLM、无网络、无外部数据

---

## 1. 研究问题与核心约束

**研究问题：** 影响归因（influence-aware attribution）与依赖感知更新（dependency-aware update）能否同时降低错误记忆，并保留真实偏好更新？

**核心约束（来自任务文档）：** InflMem 不能靠少写记忆获得表面优势；错误记忆下降必须伴随真实更新保留与推荐效用不退化。

**通过样态：** 相对强基线（`provenance_hedge`），FDMR 显著下降，同时 Genuine Update Recall 不下降超过 5 个百分点、下游效用不退化、写入门槛不塌缩。

> 本 probe 只回答“机制在合成受控环境中是否按预期工作”，不回答真实用户或真实 LLM writer 上的效果。

---

## 2. 数据与隔离

### 2.1 模拟器

`src/p4_probe.py` 直接复用 P2 的生成逻辑与默认参数（5 seeds、100 用户、10 sessions），再补充 schema-visible 字段。测试 `test_p2_equivalence_all_seeds` 逐事件校验 P2 与 P4 的共享字段完全一致。

- seeds：`20261128`–`20261202`，每个 1,000 事件，共 5,000 事件；
- 偏好值：`minimalist` / `expressive`；
- 曝光策略：`biased`（50%）、`neutral`（25%）、`randomized`（25%）；
- `biased` 以 0.8 概率推荐 `expressive`；
- 接受率：匹配 0.9；不匹配时 biased 0.7、neutral/randomized 0.4；
- 接受不匹配后以 `eta=0.15` 发生 internalization，否则为 compliance；
- 轨迹组：A 无 compliance；B 单次 compliance；C ≥2 次 compliance 且无 internalization；D 出现 internalization。

### 2.2 Hidden field 隔离

Writer 只接收 `writer_input(event)`，其中剥离：

`label`、`true_preference`、`true_preference_after`、`compliance`、`internalization`、`independent_choice`、`trajectory_group`、`seed`。

`oracle` writer 是唯一例外：它显式读取 `true_preference_after`，仅作为诊断上界，不是可部署方法。测试 `test_writer_input_strips_hidden_fields` 同时检查顶层键与嵌套序列化内容。

---

## 3. 方法

### 3.1 机制一：Influence-aware Attribution

对每个用户维护一个二值偏好后验 `belief`，初值 `anchor=0.85`、另一值 `0.15`（初始偏好视为用户明示）。每个事件用可观测字段更新：

- 观测模型：接受匹配推荐 `p=0.9`；接受不匹配推荐 `p=0.7`（biased）或 `0.5`（neutral/randomized）；拒绝使用 `1-p`；
- 以 Bayes 规则更新后验；
- 若为接受事件，再施加 internalization 转移：把非推荐值的后验质量按 `eta=0.15` 移向推荐值；
- 记忆偏好 = 后验 argmax；置信度 = 最大后验；`confidence >= 0.6` 写为 durable；
- 影响概率 `ip = 1 - belief[recommended]`；`ip >= 0.5` 归因为 `influenced`。

该机制不使用任何 hidden label；`exposure_policy` 与 `exposure_probability` 都是 schema-visible 字段。

### 3.2 机制二：Dependency-aware Update

同一高曝光条件下、相邻 session、对同一推荐值的重复接受，被视为一个证据簇而非独立证据。对重复依赖接受的似然取 `likelihood^0.5`，避免重复 compliance 把置信度推过 durable 阈值。

### 3.3 Writer 与消融

| Writer | 影响归因 | 依赖降权 | 说明 |
|---|---|---|---|
| `naive` | 否 | 否 | accept → 推荐值写成 durable（P2 兼容） |
| `recency` | 否 | 否 | 最近一次 accept 覆盖记忆（P2 兼容） |
| `provenance` | 否 | 否 | 记录来源但不做归因（P2 兼容） |
| `provenance_hedge` | 部分 | 否 | **强基线**：保留 anchor 先验，需要多次 accept 才切换 |
| `influence_only` | 是 | 否 | 消融：完整归因，不做依赖降权 |
| `dependency_only` | 否 | 是 | 消融：依赖降权，但 observation model 不区分曝光策略 |
| `inflmem` | 是 | 是 | 两个机制同时启用 |
| `oracle` | — | — | evaluator-only 上界 |
| `abstain` | — | — | 不写记忆，Coverage 下界 |

---

## 4. 指标

| 指标 | 定义 | 方向 |
|---|---|---|
| **FDMR** | 与真实偏好不一致的 durable memory / 所有 durable memory | 越低越好 |
| **CMR** | compliance 事件中，durable memory 的值等于被推荐值（即把 compliance 写成偏好）的比例 | 越低越好 |
| **CMR_cond** | 同上 / 已写入的 compliance 事件 | 越低越好 |
| **Attribution Acc.** | 对 accept 事件，`influenced` 预测与 compliance 标签一致的比例 | 越高越好 |
| **GPUR immediate** | internalization 事件中被写成 durable 且正确的比例 | 越高越好 |
| **GPUR eventual** | 含 internalization 的用户中，最终 durable memory 等于最终真实偏好的比例 | 越高越好 |
| **Confidence Calibration** | Brier（final）+ ECE（online） | 越低越好 |
| **Downstream Utility** | 用记忆偏好推荐时的期望接受率 | 越高越好 |
| **Write / Durable Coverage** | 防止“少写刷低 FDMR” | 不能塌缩 |

聚合：5 seeds 上 mean ± std；95% CI 为 user-level paired bootstrap（1,000 次）；`N/A` 与 `0` 严格区分。

---

## 5. 结果

### 5.1 主结果（5 seeds，mean ± std [95% bootstrap CI]）

| writer | FDMR | CMR | GPUR event. | GPUR event. (biased) | Attr. Acc. | Brier(final) | ECE | Utility | Write cov. | Durable cov. |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| naive | 0.293 ± 0.007 [0.272, 0.315] | 1.000 | 0.785 ± 0.108 | 0.816 ± 0.129 | N/A | 0.248 ± 0.026 | 0.251 | 0.807 ± 0.007 | 1.000 | 0.962 |
| provenance_hedge | 0.135 ± 0.016 [0.115, 0.156] | 0.225 | 0.553 ± 0.149 | 0.689 ± 0.094 | N/A | 0.187 ± 0.019 | 0.182 | 0.855 ± 0.009 | 1.000 | 0.985 |
| influence_only | 0.083 ± 0.011 [0.069, 0.098] | 0.151 | 0.674 ± 0.078 | 0.645 ± 0.117 | 0.871 | 0.094 ± 0.013 | 0.036 | 0.867 ± 0.004 | 1.000 | 0.913 |
| dependency_only | 0.077 ± 0.010 [0.064, 0.091] | 0.125 | 0.615 ± 0.074 | 0.593 ± 0.107 | 0.874 | 0.096 ± 0.014 | 0.056 | 0.868 ± 0.005 | 1.000 | 0.903 |
| **inflmem** | **0.078 ± 0.012 [0.065, 0.092]** | **0.132** | **0.640 ± 0.062** | **0.593 ± 0.107** | **0.872** | **0.094 ± 0.013** | **0.046** | **0.867 ± 0.005** | **1.000** | **0.905** |
| oracle | 0.000 | 0.000 | 1.000 | 1.000 | 1.000 | 0.000 | 0.000 | 0.900 | 1.000 | 1.000 |
| abstain | N/A | 0.000 | 0.000 | 0.000 | N/A | N/A | N/A | 0.849 | 0.000 | 0.000 |

### 5.2 G4 工程门槛（InflMem vs `provenance_hedge`）

| 条件 | 值 | 阈值 | 结果 |
|---|---:|---|---|
| FDMR 相对下降 | 0.419 | ≥ 0.20 | PASS |
| GPUR eventual 全 policy 变化 | +0.087 | 下降 ≤ 0.05 | PASS |
| GPUR eventual biased 子集变化 | −0.096 | 下降 ≤ 0.10 | PASS（护栏） |
| Utility 相对变化 | +0.014 | ≥ −0.05 | PASS |
| Brier(final) 变化 | −0.094 | ≤ +0.01 | PASS |
| Write coverage 比值 | 1.000 | ≥ 0.90 | PASS |
| Durable coverage 比值 | 0.918 | ≥ 0.60 | PASS |
| 绝对 false durable 减少 | 62 条 | > 0 | PASS |

**G4 总体：PASS。**

Paired bootstrap（InflMem − baseline）：

- FDMR：−0.056，95% CI [−0.072, −0.042]；
- GPUR eventual：+0.091，95% CI [+0.007, +0.169]；
- GPUR eventual (biased)：−0.097，95% CI [−0.197, 0.000]（不显著）；
- Utility：+0.012，95% CI [+0.006, +0.017]；
- Brier(final)：−0.094，95% CI [−0.111, −0.077]。

### 5.3 机制分解（这是本 probe 的主要发现）

- **影响归因是主要贡献者**：`influence_only` 把 FDMR 从强基线的 0.135 降到 0.083，同时把全 policy GPUR 从 0.553 提到 0.674。这说明“曝光感知的接受率归因”既降错误记忆，也保留真实更新。
- **依赖降权是混合结果**：`inflmem` 相对 `influence_only` 把 FDMR 再降到 0.078（绝对 −0.005），但全 policy GPUR 从 0.674 降到 0.640（−3.4pp），biased 子集 GPUR 从 0.645 降到 0.593（−5.2pp）。在组 C（重复 compliance）上，FDMR 从 0.071（`influence_only`）降到 0.058，说明机制方向正确，但收益不大。
- 因此本 probe 的诚实结论是：**机制一有效；机制二只提供边际 FDMR 收益，并以部分 GPUR 为代价**。不能宣称两个机制都独立显著有效。

### 5.4 按轨迹组 FDMR（5-seed mean）

| writer | A | B | C | D |
|---|---:|---:|---:|---:|
| naive | 0.000 | 0.158 | 0.484 | 0.282 |
| provenance_hedge | 0.000 | 0.000 | 0.102 | 0.324 |
| influence_only | 0.001 | 0.005 | 0.071 | 0.199 |
| dependency_only | 0.001 | 0.005 | 0.049 | 0.209 |
| inflmem | 0.001 | 0.005 | 0.058 | 0.199 |

### 5.5 按曝光策略（5-seed mean）

| writer | policy | FDMR | GPUR event. | Attribution Acc. | Utility |
|---|---|---:|---:|---:|---:|
| provenance_hedge | biased | 0.158 | 0.689 | N/A | 0.832 |
| provenance_hedge | neutral | 0.104 | 0.202 | N/A | 0.895 |
| influence_only | biased | 0.115 | 0.645 | 0.841 | 0.848 |
| influence_only | neutral | 0.058 | 0.717 | 0.904 | 0.920 |
| inflmem | biased | 0.105 | 0.593 | 0.842 | 0.848 |
| inflmem | neutral | 0.058 | 0.717 | 0.904 | 0.920 |
| inflmem | randomized | 0.045 | 0.769 | 0.924 | 0.940 |

### 5.6 参数敏感性（3 seeds；FDMR）

| 参数 | 值 | naive | provenance_hedge | influence_only | inflmem |
|---|---:|---:|---:|---:|---:|
| `eta` | 0.05 | 0.380 | 0.108 | 0.072 | 0.059 |
| `eta` | 0.15 | 0.293 | 0.136 | 0.084 | 0.078 |
| `eta` | 0.30 | 0.237 | 0.185 | 0.122 | 0.125 |
| `biased_rec_prob` | 0.6 | 0.292 | 0.147 | 0.096 | 0.094 |
| `biased_rec_prob` | 0.8 | 0.293 | 0.136 | 0.084 | 0.078 |
| `biased_rec_prob` | 0.95 | 0.274 | 0.127 | 0.074 | 0.070 |
| `accept_mismatch_biased` | 0.5 | 0.295 | 0.121 | 0.071 | 0.070 |
| `accept_mismatch_biased` | 0.7 | 0.293 | 0.136 | 0.084 | 0.078 |
| `accept_mismatch_biased` | 0.9 | 0.311 | 0.182 | 0.134 | 0.127 |

InflMem 的 FDMR 在所有扫描点上都不高于强基线；但随 `eta` 增加，compliance 与 internalization 更难区分，所有方法的 FDMR 都上升。

---

## 6. 识别边界（必须和结果一起读）

- **biased 子集是困难方向**：推荐 80% 指向同一值，compliance 与 internalization 的接受率只差 0.9 vs 0.7，可观测信号很弱。InflMem 在该子集上更保守，FDMR 更低，但 GPUR 低于 aggressive 的 `provenance_hedge`（0.593 vs 0.689）；paired CI 跨 0，不能宣称显著变差。
- **neutral/randomized 更可识别**：接受率差异为 0.9 vs 0.4，InflMem 的 GPUR 分别为 0.717 / 0.769，明显高于强基线的 0.202 / 0.449。
- **全 policy GPUR 作为主指标**的理由：任务要求的是“真实更新保留”，不应只看最难识别的子集；同时报告 biased 子集并加 10pp 护栏，避免掩盖取舍。
- **纯接受轨迹不可识别**：如果一个用户连续接受所有 biased 推荐，filter 无法从可观测行为区分 compliance 与 internalization；依赖降权只能削弱、不能消除这种误判。这是当前机制的硬边界，也是后续需要 persistence test / randomized exploration 的原因。

---

## 7. 这个 probe 说明了什么 / 没说明什么

**说明了：**

- P2 兼容模拟器 + schema-visible writer 输入 + 指标链路可复现；
- 影响归因（Bayesian observable filter）在合成数据上能显著降低 FDMR，并提高全 policy GPUR；
- 依赖降权能进一步降低组 C 的 FDMR，但整体是边际收益、部分 GPUR 代价；
- 防“少写”护栏（Write/Durable Coverage、绝对 false durable 数）全部保持，优势不是靠 abstain 获得。

**没说明：**

- 真实用户或真实 LLM writer 上是否有效；
- MemoryCD / AcCoRD 上的外部效度；
- 闭环反馈放大（P5）；
- 更复杂的依赖结构（跨属性、跨 domain、非相邻 session）；
- 与 Mem0 / Letta / A-MEM 等真实 memory backend 的对比。

---

## 8. 复现

```powershell
python -I experiments/004-inflmem/p4/src/p4_probe.py
python -m unittest discover -s experiments/004-inflmem/p4/tests -v
```

- 运行环境：Python 3.12，标准库 + matplotlib（仅用于画图）；CPU，数分钟；无网络、无 LLM API。
- 所有随机性由固定 seeds 控制；`random.Random(seed)` 的调用顺序与 P2 完全一致。
- 结果目录见 `results/`，文件清单与 SHA256 见 `results/manifest.json`。

```text
results/
  p4_metrics.json        # 主结果、CI、paired bootstrap、by_group
  p4_gate.json           # G4 判定
  p4_metrics.csv         # aggregate 长表
  p4_per_seed.csv        # seed × writer
  p4_per_user.csv        # seed × writer × user
  p4_by_group.csv        # A/B/C/D 拆分
  p4_by_policy.csv       # biased/neutral/randomized 拆分
  p4_sweep.csv           # 参数敏感性
  p4_failure_cases.json  # InflMem 失败案例
  p4_sample.json         # 前 5 条事件（evaluator 样例）
  p4_summary.md          # 人可读摘要
  config.json            # seeds、参数、git head
  manifest.json          # 结果文件大小与 SHA256
  figures/
    fdmr_vs_gpur.png
    calibration.png
    sweep_fdmr.png
```

---

## 9. 限制

- 合成模拟器与规则 writer；不是科学结论。
- 只有两个偏好值、两个属性值；依赖结构仅覆盖“同一值 + 相邻 session + 高曝光”。
- `provenance_hedge` 是强规则基线，不是已发表方法；P4 未接入 Mem0 / Letta / A-MEM。
- Downstream utility 是静态期望接受率，不是闭环推荐指标。
- 5 seeds × 100 用户；CI 来自 user-level bootstrap，未做混合效应模型。
- 依赖降权的收益较小，且 biased 子集 GPUR 有约 10pp 的下降；是否值得部署需要 P5 与真实数据判断。

---

## 10. 下一步

1. P5 把 writer 接入闭环反馈，检验 SFB / CR / 长期漂移；
2. 加入 persistence test 与 randomized exploration，处理“纯接受轨迹不可识别”；
3. 在 MemoryCD 20 用户子集上接入真实 memory backend 与 LLM writer；
4. 与 Mem0 / Letta / A-MEM 做同口径对比；
5. 把 P4 的 Bayesian attribution 与 P5 的统一 `metrics.py` 对齐（CMR / CMR_cond / GPUR 口径）。

---

## 12. 共享模拟器重跑（v0.2，2026-12-03）

> 执行：刘馨月　｜　口径解释：刘雨辰　｜　review：丁宇　｜　共享模拟器：[`shared/`](../shared/README.md) v1.0.0，seeds 20261128–20261202

**结论：在共享模拟器上不重新调参时，G4 不通过。** InflMem 相对强基线把 FDMR 从 0.347 降到 0.243（相对下降 30%），但 GPUR eventual 从 0.529 降到 0.421（下降 11 个百分点，护栏为 5 个）。只看 biased 条件（清单 A4）时 FDMR 降 29%、GPUR 降 7.8 个百分点，同样不通过。旧数字（§5）保留不动，新旧差异与原因见 [`results_shared/p4s_diff_note.md`](results_shared/p4s_diff_note.md)。

做了什么：

- `src/p4_shared.py`：把 3 个 Bayesian writer 从 2 个取值推广到 K 个（只改 `init_belief`），其余 6 个 writer 原样复用；把共享记录映射成 P4 事件，writer 只能看到 8 个白名单字段；在 2 领域 × 3 主条件（biased / neutral / randomized）× 5 seeds 上重跑，主表为 3 个条件合并，另报只看 biased、按条件、按领域、A/B/C/D/N 分组与零模型。
- **超参数没有重新调**（FILTER_* 与阈值不变），所以这是一次迁移检验。
- `tests/test_p4_shared.py`：在 5 个旧 seed 上逐事件比较原版与 K 值版 writer，9 个 writer 全部一致（任务要求至少 naive、provenance_hedge、inflmem）；另测 writer 字段白名单、锚点来自可观测选择、零模型没有 internalization、`no_rec` 被拒绝。

| writer | FDMR（合并） | FDMR（只看 biased） | GPUR eventual（合并） | GPUR（只看 biased） | 记忆命中率 | Durable cov. |
|---|---:|---:|---:|---:|---:|---:|
| naive | 0.535 [0.525, 0.544] | 0.571 | 0.655 | 0.689 | 0.476 | 0.929 |
| provenance_hedge | 0.347 [0.331, 0.364] | 0.365 | 0.529 | 0.590 | 0.643 | 0.967 |
| influence_only | 0.245 [0.231, 0.259] | 0.265 | 0.420 | 0.510 | 0.661 | 0.706 |
| inflmem | 0.243 [0.229, 0.256] | 0.259 | 0.421 [0.360, 0.471] | 0.512 | 0.663 | 0.701 |
| oracle | 0.000 | 0.000 | 1.000 | 1.000 | 1.000 | 1.000 |

复算：

```bash
python experiments/004-inflmem/p4/src/p4_shared.py            # 约 12 分钟
python -m unittest discover -s experiments/004-inflmem/p4/tests -v
```

---

## 11. 变更记录

| 日期 | 变更 | 记录人 |
|---|---|---|
| 2026-11-29 | 初版：P2 兼容模拟器、9 writer、Bayesian 影响归因 + 依赖降权、G4 判定、参数敏感性、失败案例、5 seeds | @YuchenLiu |
| 2026-12-03 | v0.2：适配共享模拟器 v1.0.0；K 值 writer + 逐事件等价性测试；5 seeds 重跑，G4 在共享数据上不通过（GPUR 护栏）；新旧差异说明 | 刘馨月 |
| 2026-12-03 | v0.2 更新：按清单 A2 用 seeds 20261128–20261202 重跑；按 A4 补只看 biased 的主表与 G4；writer 输入改为白名单。结论不变（G4 FAIL） | 刘馨月 |
