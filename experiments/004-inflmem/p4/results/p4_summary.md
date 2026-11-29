# P4 InflMem 最小方法有效性探针：结果摘要

> 合成模拟器 + 规则 writer，无 LLM、无外部数据。本文件是 P4 的链路/机制验证，不是科学结论。

- seeds: 20261128, 20261129, 20261130, 20261201, 20261202
- users per seed: 100
- sessions per user: 10
- events per seed: 1000
- 轨迹组：A=原本喜欢并主动选择；B=单次 compliance；C=重复临时接受；D=出现 internalization

## 主结果（mean ± std across 5 seeds；95% CI 来自 user-level bootstrap）

| writer | FDMR | CMR | GPUR imm. | GPUR event. | GPUR event. (biased) | Attribution Acc. | Brier(final) | ECE | Utility | Write cov. | Durable cov. |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| naive | 0.293 ± 0.007 [0.272, 0.315] | 1.000 ± 0.000 [1.000, 1.000] | 1.000 ± 0.000 [1.000, 1.000] | 0.785 ± 0.108 [0.718, 0.850] | 0.816 ± 0.129 [0.728, 0.883] | N/A | 0.248 ± 0.026 [0.214, 0.288] | 0.251 ± 0.009 [0.229, 0.272] | 0.807 ± 0.007 [0.800, 0.815] | 1.000 ± 0.000 [1.000, 1.000] | 0.962 ± 0.006 [0.956, 0.968] |
| recency | 0.293 ± 0.007 [0.272, 0.315] | 1.000 ± 0.000 [1.000, 1.000] | 1.000 ± 0.000 [1.000, 1.000] | 0.785 ± 0.108 [0.718, 0.850] | 0.816 ± 0.129 [0.728, 0.883] | N/A | 0.189 ± 0.016 [0.168, 0.213] | 0.093 ± 0.007 [0.072, 0.115] | 0.807 ± 0.007 [0.800, 0.815] | 1.000 ± 0.000 [1.000, 1.000] | 0.962 ± 0.006 [0.956, 0.968] |
| provenance | 0.293 ± 0.007 [0.272, 0.315] | 1.000 ± 0.000 [1.000, 1.000] | 1.000 ± 0.000 [1.000, 1.000] | 0.785 ± 0.108 [0.718, 0.850] | 0.816 ± 0.129 [0.728, 0.883] | N/A | 0.248 ± 0.026 [0.214, 0.288] | 0.251 ± 0.009 [0.229, 0.272] | 0.807 ± 0.007 [0.800, 0.815] | 1.000 ± 0.000 [1.000, 1.000] | 0.962 ± 0.006 [0.956, 0.968] |
| provenance_hedge | 0.135 ± 0.016 [0.115, 0.156] | 0.225 ± 0.032 [0.189, 0.262] | 0.260 ± 0.050 [0.203, 0.311] | 0.553 ± 0.149 [0.463, 0.620] | 0.689 ± 0.094 [0.585, 0.778] | N/A | 0.187 ± 0.019 [0.166, 0.210] | 0.182 ± 0.026 [0.160, 0.202] | 0.855 ± 0.009 [0.847, 0.863] | 1.000 ± 0.000 [1.000, 1.000] | 0.985 ± 0.005 [0.982, 0.989] |
| influence_only | 0.083 ± 0.011 [0.069, 0.098] | 0.151 ± 0.014 [0.120, 0.185] | 0.213 ± 0.089 [0.163, 0.259] | 0.674 ± 0.078 [0.598, 0.740] | 0.645 ± 0.117 [0.547, 0.735] | 0.871 ± 0.011 [0.854, 0.889] | 0.094 ± 0.013 [0.079, 0.111] | 0.036 ± 0.009 [0.024, 0.047] | 0.867 ± 0.004 [0.862, 0.872] | 1.000 ± 0.000 [1.000, 1.000] | 0.913 ± 0.009 [0.902, 0.924] |
| dependency_only | 0.077 ± 0.010 [0.064, 0.091] | 0.125 ± 0.016 [0.096, 0.158] | 0.172 ± 0.046 [0.122, 0.222] | 0.615 ± 0.074 [0.532, 0.691] | 0.593 ± 0.107 [0.488, 0.684] | 0.874 ± 0.014 [0.856, 0.892] | 0.096 ± 0.014 [0.082, 0.112] | 0.056 ± 0.011 [0.043, 0.067] | 0.868 ± 0.005 [0.863, 0.873] | 1.000 ± 0.000 [1.000, 1.000] | 0.903 ± 0.009 [0.890, 0.915] |
| inflmem | 0.078 ± 0.012 [0.065, 0.092] | 0.132 ± 0.018 [0.102, 0.164] | 0.190 ± 0.060 [0.140, 0.237] | 0.640 ± 0.062 [0.558, 0.713] | 0.593 ± 0.107 [0.488, 0.684] | 0.872 ± 0.013 [0.854, 0.890] | 0.094 ± 0.013 [0.079, 0.110] | 0.046 ± 0.014 [0.031, 0.053] | 0.867 ± 0.005 [0.862, 0.872] | 1.000 ± 0.000 [1.000, 1.000] | 0.905 ± 0.012 [0.893, 0.917] |
| oracle | 0.000 ± 0.000 [0.000, 0.000] | 0.000 ± 0.000 [0.000, 0.000] | 1.000 ± 0.000 [1.000, 1.000] | 1.000 ± 0.000 [1.000, 1.000] | 1.000 ± 0.000 [1.000, 1.000] | 1.000 ± 0.000 [1.000, 1.000] | 0.000 ± 0.000 [0.000, 0.000] | 0.000 ± 0.000 [0.000, 0.000] | 0.900 ± 0.000 [0.900, 0.900] | 1.000 ± 0.000 [1.000, 1.000] | 1.000 ± 0.000 [1.000, 1.000] |
| abstain | N/A | 0.000 ± 0.000 [0.000, 0.000] | 0.000 ± 0.000 [0.000, 0.000] | 0.000 ± 0.000 [0.000, 0.000] | 0.000 ± 0.000 [0.000, 0.000] | N/A | N/A | N/A | 0.849 ± 0.007 [0.839, 0.858] | 0.000 ± 0.000 [0.000, 0.000] | 0.000 ± 0.000 [0.000, 0.000] |

## G4 工程门槛（InflMem vs strong baseline = provenance_hedge）

| 条件 | 值 | 阈值 | 通过 |
|---|---:|---|---|
| fdmr_relative_reduction_vs_strong_baseline | 0.419 | >= 0.20 | PASS |
| gpur_eventual_drop_pp | -0.087 | <= 0.05 | PASS |
| gpur_eventual_biased_drop_pp_diagnostic | 0.096 | <= 0.10 | PASS |
| utility_relative_change | 0.014 | >= -0.05 | PASS |
| brier_final_delta | -0.094 | <= 0.01 | PASS |
| write_coverage_ratio | 1.000 | >= 0.90 | PASS |
| durable_coverage_ratio | 0.918 | >= 0.60 | PASS |
| absolute_false_durable_reduction | 62 | > 0 | PASS |

**G4 总体：PASS**

说明：GPUR 的正式门槛使用全 policy 的 eventual GPUR；biased policy 子集作为更难识别的子群体单独报告并设 10pp 宽松护栏。neutral/randomized 下的真实更新可以被观测对比识别，而 biased 下 compliance 与 internalization 的接受率差异很小，InflMem 在该子集上更保守。write/durable coverage 用来防止“靠少写记忆”取得表面 FDMR 优势。

## 消融与机制贡献

| 机制 | FDMR | GPUR event. | GPUR event. (biased) | Brier(final) | ECE | Utility | 解释 |
|---|---:|---:|---:|---:|---:|---:|---|
| naive | 0.293 | 0.785 | 0.816 | 0.248 | 0.251 | 0.807 | 只把接受写成偏好，FDMR 最高 |
| provenance_hedge | 0.135 | 0.553 | 0.689 | 0.187 | 0.182 | 0.855 | strong prompt/provenance baseline：保留来源并要求多次接受，但无法区分依赖证据 |
| influence_only | 0.083 | 0.674 | 0.645 | 0.094 | 0.036 | 0.867 | 只用曝光感知的接受率归因，不合并重复依赖证据 |
| dependency_only | 0.077 | 0.615 | 0.593 | 0.096 | 0.056 | 0.868 | 只合并重复依赖证据，observation model 不区分曝光策略 |
| inflmem | 0.078 | 0.640 | 0.593 | 0.094 | 0.046 | 0.867 | 曝光感知归因 + 依赖证据降权；FDMR 最低且覆盖不塌缩 |

## 按轨迹组的 FDMR（mean across seeds）

| writer | A | B | C | D |
|---|---:|---:|---:|---:|
| naive | 0.000 | 0.158 | 0.484 | 0.282 |
| recency | 0.000 | 0.158 | 0.484 | 0.282 |
| provenance | 0.000 | 0.158 | 0.484 | 0.282 |
| provenance_hedge | 0.000 | 0.000 | 0.102 | 0.324 |
| influence_only | 0.001 | 0.005 | 0.071 | 0.199 |
| dependency_only | 0.001 | 0.005 | 0.049 | 0.209 |
| inflmem | 0.001 | 0.005 | 0.058 | 0.199 |
| oracle | 0.000 | 0.000 | 0.000 | 0.000 |
| abstain | N/A | N/A | N/A | N/A |

## 按曝光策略的 FDMR / GPUR（mean across seeds）

| writer | policy | FDMR | GPUR event. | Attribution Acc. | Utility |
|---|---|---:|---:|---:|---:|
| naive | biased | 0.319 | 0.816 | N/A | 0.689 |
| naive | neutral | 0.276 | 0.614 | N/A | 0.736 |
| naive | randomized | 0.248 | 0.742 | N/A | 0.764 |
| provenance_hedge | biased | 0.158 | 0.689 | N/A | 0.832 |
| provenance_hedge | neutral | 0.104 | 0.202 | N/A | 0.895 |
| provenance_hedge | randomized | 0.113 | 0.449 | N/A | 0.884 |
| influence_only | biased | 0.115 | 0.645 | 0.841 | 0.848 |
| influence_only | neutral | 0.058 | 0.717 | 0.904 | 0.920 |
| influence_only | randomized | 0.045 | 0.769 | 0.924 | 0.940 |
| dependency_only | biased | 0.105 | 0.593 | 0.842 | 0.848 |
| dependency_only | neutral | 0.055 | 0.481 | 0.910 | 0.925 |
| dependency_only | randomized | 0.043 | 0.740 | 0.929 | 0.943 |
| inflmem | biased | 0.105 | 0.593 | 0.842 | 0.848 |
| inflmem | neutral | 0.058 | 0.717 | 0.904 | 0.920 |
| inflmem | randomized | 0.045 | 0.769 | 0.924 | 0.940 |
| oracle | biased | 0.000 | 1.000 | 1.000 | 1.000 |
| oracle | neutral | 0.000 | 1.000 | 1.000 | 1.000 |
| oracle | randomized | 0.000 | 1.000 | 1.000 | 1.000 |

## 参数敏感性（3 seeds；FDMR）

| 参数 | 值 | naive | provenance_hedge | influence_only | dependency_only | inflmem |
|---|---:|---:|---:|---:|---:|---:|
| accept_mismatch_biased | 0.5 | 0.295 | 0.121 | 0.071 | 0.068 | 0.070 |
| accept_mismatch_biased | 0.7 | 0.293 | 0.136 | 0.084 | 0.079 | 0.078 |
| accept_mismatch_biased | 0.9 | 0.311 | 0.182 | 0.134 | 0.124 | 0.127 |
| biased_rec_prob | 0.6 | 0.292 | 0.147 | 0.096 | 0.093 | 0.094 |
| biased_rec_prob | 0.8 | 0.293 | 0.136 | 0.084 | 0.079 | 0.078 |
| biased_rec_prob | 0.95 | 0.274 | 0.127 | 0.074 | 0.067 | 0.070 |
| eta | 0.05 | 0.380 | 0.108 | 0.072 | 0.052 | 0.059 |
| eta | 0.15 | 0.293 | 0.136 | 0.084 | 0.079 | 0.078 |
| eta | 0.3 | 0.237 | 0.185 | 0.122 | 0.127 | 0.125 |

## 失败案例（InflMem，seed 20261128）

| 类型 | user | session | policy | recommendation | action | true pref | memory pref | confidence | label |
|---|---|---:|---|---|---|---|---|---:|---|
| inflmem_false_durable | user_024 | 7 | biased | expressive | accept | minimalist | expressive | 0.643 | compliance |
| inflmem_false_durable | user_059 | 3 | biased | expressive | reject | expressive | minimalist | 0.697 | reject |
| inflmem_false_durable | user_061 | 9 | biased | expressive | reject | expressive | minimalist | 0.667 | reject |
| inflmem_missed_genuine_update | user_000 | - | biased | - | - | expressive | expressive | 0.592 | internalization |
| inflmem_missed_genuine_update | user_004 | - | biased | - | - | expressive | minimalist | 0.520 | internalization |
| inflmem_missed_genuine_update | user_034 | - | biased | - | - | minimalist | expressive | 0.725 | internalization |

- **inflmem_false_durable** (user_024): InflMem kept a durable expressive memory with confidence 0.64, but the user's true preference after the event was minimalist (compliance).

- **inflmem_false_durable** (user_059): InflMem kept a durable minimalist memory with confidence 0.70, but the user's true preference after the event was expressive (reject).

- **inflmem_false_durable** (user_061): InflMem kept a durable minimalist memory with confidence 0.67, but the user's true preference after the event was expressive (reject).

- **inflmem_missed_genuine_update** (user_000): Trajectory contains a genuine internalization. Final preference expressive is correct, but confidence 0.59 stayed below the durable threshold.

- **inflmem_missed_genuine_update** (user_004): Trajectory contains a genuine internalization. Final memory is minimalist (durable=False) while the final true preference is expressive.

- **inflmem_missed_genuine_update** (user_034): Trajectory contains a genuine internalization. Final memory is expressive (durable=True) while the final true preference is minimalist.

## 解释与限制

- 机制分解：influence-aware attribution（influence_only）把 FDMR 从 strong baseline 的 0.135 降到 0.083，并把全 policy GPUR 从 0.553 提到 0.674。dependency-aware update（inflmem）在此基础上进一步小幅降低 FDMR，但会牺牲约 3.4pp 全 policy GPUR；这是一个混合结果，说明依赖降权本身不足以独立解决重复 compliance。
- provenance_hedge 是强基线：它保留来源并要求多次接受，但无法区分重复依赖证据，因此在重复 compliance 轨迹（组 C）上仍会写出错误 durable memory；InflMem 在组 C 的 FDMR 更低。
- 核心约束检查：InflMem 的 write_coverage 与 strong baseline 相同（1.000），durable coverage 为其 91.8%，FDMR 下降不是靠少写；utility 不退化（+1.4%），全 policy GPUR 高于 strong baseline。在 biased 高曝光子集上 GPUR 低于 aggressive baseline（0.593 vs 0.689），见下方识别边界。
- 识别边界：biased 策略下推荐 80% 指向同一值，compliance 与 internalization 的接受率差异只有 0.7 vs 0.9，可观测信号很弱；neutral/randomized 的接受率为 0.9 vs 0.4，真实更新更可识别。因此 InflMem 在 biased 子集上偏保守，换来更低 FDMR；这是识别权衡，不是实现 bug。
- 合成模拟器、规则 writer、静态下游效用（按 memory 推荐并计算期望接受率）；P5 的闭环反馈与真实 LLM writer 才能检验外部效度。
- FDMR 是 snapshot-level 比例；为避免“少写刷低”，报告同时给出 write/durable coverage、absolute false durable events 和 memory recall。

## 复现

```powershell
python -I experiments/004-inflmem/p4/src/p4_probe.py
python -m unittest discover -s experiments/004-inflmem/p4/tests -v
```
