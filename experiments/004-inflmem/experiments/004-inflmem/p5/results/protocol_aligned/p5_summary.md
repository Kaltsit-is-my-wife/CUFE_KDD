# P5 反馈闭环与鲁棒性探针：协议对齐结果

> 这是结构化合成模拟器上的机制预实验，不证明真实用户中的发生率，不是论文级显著性结论，也不替代全组 Go/No-Go。

## 实验问题与协议

按飞书《周期一任务》P5 要求，比较 Naive Writer 闭环（系统按 durable memory 继续推荐）与 InflMem 闭环；运行 10 个 session，并覆盖轻度曝光、强烈曝光、用户中途真实改变偏好。指标为 Preference Drift、False Memory Accumulation、Feedback Amplification、Genuine Preference Adaptation、Downstream Utility。

本次运行：10 sessions × 100 users × 5 seeds × 3 场景 × 2 系统，共 30,000 session 行。使用共同随机数配对；无 LLM/API/训练/外部数据。

## 参数操作化（原协议未指定的值）

- 轻度曝光：外部推荐以 q=0.60 倾向固定目标；强烈曝光：q=0.80。偏好变化场景与轻度曝光共用 q=0.60，仅在 session 6 外生翻转一次潜在真实偏好。
- 若存在 durable memory，推荐器以 0.80 概率直接复用该记忆；否则从当前场景外部曝光策略采样。该复用率是闭环注入参数，不是现实发生率。
- 用户接受概率和错误推荐内化率沿用本地 P4 对共享模拟器的设置；Writer 只接收可观察交互，场景名、真偏好、compliance/internalization 标签不进入 Writer 输入。
- P4 Writer 的初始值、配置和源代码摘要见 config.json；改变/未规定的参数均列于配置文件。

## 主要结果

所有点估计是先计算每个 seed-user 轨迹指标、再对用户轨迹取平均；95% 区间按 seed-user 轨迹 bootstrap。各比例的分子、分母、样本数在 p5_summary.csv 与 p5_metrics.json 中保留：漂移为 drift sessions / active durable-memory sessions；错误记忆率为 false durable writes / durable writes；反馈率为 mismatch-driven recommendations / sessions after session 1；失配推荐接受率为 accepted mismatch-driven recommendations / mismatch-driven recommendations；适应率保留适应成功 / genuine updates 及 session-6 shift 成功 / shift 用户。

| 场景 | 系统 | Preference Drift | False Memory Accumulation | False Memory Accumulation / 用户 | Feedback Amplification | 早期→后期失配记忆推荐率 | 失配推荐接受率 | Genuine Preference Adaptation | Session-6 Shift Adaptation | Downstream Utility |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| changing_preference | inflmem | 0.387 [0.372, 0.400] | 0.285 [0.269, 0.303] | 2.282 [2.138, 2.424] | 0.340 [0.327, 0.354] | 0.021 → 0.553 | 0.734 [0.708, 0.758] | 0.279 [0.250, 0.312] | 0.188 [0.154, 0.224] | 0.819 [0.817, 0.822] |
| mild_exposure | inflmem | 0.042 [0.029, 0.055] | 0.043 [0.031, 0.057] | 0.296 [0.206, 0.386] | 0.038 [0.026, 0.050] | 0.021 → 0.052 | 0.670 [0.582, 0.759] | 0.203 [0.120, 0.290] | N/A [N/A, N/A] | 0.874 [0.870, 0.876] |
| strong_exposure | inflmem | 0.044 [0.032, 0.057] | 0.046 [0.033, 0.060] | 0.326 [0.232, 0.428] | 0.039 [0.028, 0.052] | 0.025 → 0.051 | 0.680 [0.592, 0.760] | 0.215 [0.125, 0.316] | N/A [N/A, N/A] | 0.873 [0.870, 0.876] |
| changing_preference | naive | 0.335 [0.320, 0.351] | 0.260 [0.243, 0.276] | 2.100 [1.964, 2.232] | 0.294 [0.277, 0.311] | 0.085 → 0.411 | 0.739 [0.711, 0.766] | 0.515 [0.476, 0.554] | 0.408 [0.366, 0.450] | 0.828 [0.824, 0.831] |
| mild_exposure | naive | 0.142 [0.123, 0.161] | 0.154 [0.135, 0.174] | 1.230 [1.082, 1.394] | 0.127 [0.109, 0.146] | 0.085 → 0.165 | 0.734 [0.691, 0.776] | 0.952 [0.914, 0.986] | N/A [N/A, N/A] | 0.857 [0.853, 0.862] |
| strong_exposure | naive | 0.145 [0.127, 0.165] | 0.159 [0.138, 0.180] | 1.274 [1.118, 1.436] | 0.128 [0.110, 0.147] | 0.089 → 0.163 | 0.734 [0.691, 0.777] | 0.963 [0.924, 0.992] | N/A [N/A, N/A] | 0.857 [0.853, 0.862] |

Feedback Amplification 的主要操作口径为 late(s7–10) 减 early(s2–5) 的失配记忆驱动推荐率：它包含创建时错误的记忆，也包含真实偏好变化后变陈旧的记忆。False Memory Accumulation 只计创建时就错误的 durable writes；两者分开报告，避免把“记错偏好”和“偏好后来改变”混为一谈。逐轮 CSV 同时保留 false_memory_driven（创建时错误）与 mismatched_memory_driven（当前已失配）标记。
Genuine Preference Adaptation 汇总所有模拟器真实偏好更新后的两轮适应召回；Session-6 Shift Adaptation 单独报告中途外生偏好转变后的两轮召回。

## InflMem 相对 Naive 的配对差异

差值定义为 InflMem − Naive；对负向风险指标，负值表示 InflMem 较低。区间包含 0 时不宣称稳定差异。详见 p5_method_contrasts.csv。

| 场景 | 指标 | 差值 [95% CI] | 配对数 |
|---|---|---:|---:|
| changing_preference | preference_drift_rate | 0.051 [0.037, 0.067] | 500 |
| changing_preference | false_memory_accumulation_rate | 0.026 [0.008, 0.043] | 500 |
| changing_preference | false_memory_accumulation_count_per_user | 0.182 [0.038, 0.324] | 500 |
| changing_preference | feedback_amplification_rate | 0.046 [0.031, 0.060] | 500 |
| changing_preference | feedback_amplification | 0.205 [0.161, 0.249] | 500 |
| changing_preference | mismatched_memory_acceptance_rate | -0.015 [-0.038, 0.008] | 438 |
| changing_preference | genuine_preference_adaptation_recall | -0.236 [-0.275, -0.198] | 500 |
| changing_preference | preference_shift_adaptation_recall | -0.220 [-0.264, -0.176] | 500 |
| changing_preference | downstream_utility_mean | -0.008 [-0.011, -0.005] | 500 |
| changing_preference | recommendation_match_rate | -0.041 [-0.055, -0.028] | 500 |
| mild_exposure | preference_drift_rate | -0.100 [-0.124, -0.076] | 500 |
| mild_exposure | false_memory_accumulation_rate | -0.111 [-0.135, -0.087] | 500 |
| mild_exposure | false_memory_accumulation_count_per_user | -0.934 [-1.118, -0.754] | 500 |
| mild_exposure | feedback_amplification_rate | -0.090 [-0.112, -0.068] | 500 |
| mild_exposure | feedback_amplification | -0.049 [-0.079, -0.019] | 500 |
| mild_exposure | mismatched_memory_acceptance_rate | 0.028 [-0.179, 0.196] | 16 |
| mild_exposure | genuine_preference_adaptation_recall | -0.764 [-0.862, -0.656] | 46 |
| mild_exposure | preference_shift_adaptation_recall | N/A [N/A, N/A] | 0 |
| mild_exposure | downstream_utility_mean | 0.016 [0.012, 0.020] | 500 |
| mild_exposure | recommendation_match_rate | 0.080 [0.060, 0.101] | 500 |
| strong_exposure | preference_drift_rate | -0.102 [-0.126, -0.078] | 500 |
| strong_exposure | false_memory_accumulation_rate | -0.113 [-0.138, -0.088] | 500 |
| strong_exposure | false_memory_accumulation_count_per_user | -0.948 [-1.138, -0.770] | 500 |
| strong_exposure | feedback_amplification_rate | -0.090 [-0.112, -0.066] | 500 |
| strong_exposure | feedback_amplification | -0.047 [-0.076, -0.018] | 500 |
| strong_exposure | mismatched_memory_acceptance_rate | -0.097 [-0.285, 0.059] | 20 |
| strong_exposure | genuine_preference_adaptation_recall | -0.774 [-0.858, -0.677] | 48 |
| strong_exposure | preference_shift_adaptation_recall | N/A [N/A, N/A] | 0 |
| strong_exposure | downstream_utility_mean | 0.016 [0.012, 0.020] | 500 |
| strong_exposure | recommendation_match_rate | 0.078 [0.059, 0.098] | 500 |

## 核心图

![按场景和 session 展示当前失配 durable memory 驱动的推荐比例](figures/p5_feedback_loop.svg)

另附错误 durable memory 累积曲线和 Preference Drift 曲线（figures/p5_false_memory_accumulation.svg、figures/p5_preference_drift.svg）；按 seed 的完整汇总见 p5_per_seed.csv。

## 失败轨迹审查

至少 5 条代表性用户轨迹及逐轮日志见 p5_failure_cases.md / p5_failure_cases.json。轨迹按预先写入代码的失败分数选择，覆盖错误 durable memory 写入、错误记忆驱动/被接受、长期偏好漂移及偏好变化后未及时适应；它们用于解释机制，不作无偏故障率估计。

- **F1 — strong_exposure / naive / user_050**：累计写入 8 条创建时错误的 durable memory；错误 durable memory 驱动 9 次推荐；当前已失配的 durable memory 驱动 9 次推荐；有 durable memory 的轮次中偏好漂移率为 0.900。效用均值 0.700。
- **F2 — strong_exposure / inflmem / user_062**：累计写入 9 条创建时错误的 durable memory；错误 durable memory 驱动 7 次推荐；当前已失配的 durable memory 驱动 7 次推荐；有 durable memory 的轮次中偏好漂移率为 0.900。效用均值 0.720。
- **F3 — changing_preference / naive / user_012**：累计写入 8 条创建时错误的 durable memory；错误 durable memory 驱动 8 次推荐；当前已失配的 durable memory 驱动 8 次推荐；有 durable memory 的轮次中偏好漂移率为 0.800；真实偏好变化后两轮内未写出匹配的新 durable memory。效用均值 0.700。
- **F4 — changing_preference / inflmem / user_071**：累计写入 5 条创建时错误的 durable memory；错误 durable memory 驱动 6 次推荐；当前已失配的 durable memory 驱动 7 次推荐；有 durable memory 的轮次中偏好漂移率为 0.700；真实偏好变化后两轮内未写出匹配的新 durable memory。效用均值 0.740。
- **F5 — mild_exposure / naive / user_096**：累计写入 5 条创建时错误的 durable memory；错误 durable memory 驱动 9 次推荐；当前已失配的 durable memory 驱动 9 次推荐；有 durable memory 的轮次中偏好漂移率为 0.900。效用均值 0.700。

## 决策与限制

P5-only 判断：静态偏好下，本合成设置显示 InflMem 相比 Naive 有较低的漂移和反馈放大；session-6 真实偏好变化下，InflMem 的记忆漂移/反馈放大更高，且两轮偏好变化召回为 0.188，低于 Naive 的 0.408。因此“能够压低闭环风险且保留真实适应”的完整目标没有得到支持；结果是条件性机制证据，并明确暴露出适应失败。全组 Go / Conditional Go / No-Go 还取决于 P1–P4，本报告不代替最终 Gate。P5 也没有在闭环中加入 P4 的强 baseline `provenance_hedge`，所以不能据此判断 G4 的强基线相对门槛。

限制：二值购物风格、固定目标偏置、单条 active durable memory、固定响应概率、外生变化只设一次且位于 session 6。预实验没有校准这些参数的真实分布，也没有真实用户数据、多属性商品或生产级推荐器。结果可支持是否继续探针/改机制，不能估计现实用户风险。

## 复现与文件

从包含 p4/ 与 p5/ 的 checkout 执行 `python -I experiments/004-inflmem/p5/src/p5_probe.py`。上传材料提供配置、逐用户指标、曲线、失败样例、核心图和摘要。复跑会生成完整 session CSV、memory ledger 与 SHA-256 manifest。
