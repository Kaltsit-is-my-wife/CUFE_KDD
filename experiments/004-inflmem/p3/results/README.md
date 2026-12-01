# P3 结果交付索引

本目录是 P3“依赖证据与置信度膨胀探针”的可复算结果包。建议按以下顺序审阅：

1. `p3_summary.md`：实验设计、主结果、在线复核、敏感性、压力测试、种子差异、失败案例和 Gate 判定。
2. `p3_metrics.csv`：三种方法的最终状态指标及匹配对 bootstrap 95% CI。
3. `p3_by_evidence_count.csv`：证据数为 2/4/6/8 时的置信度和 Effective Evidence Count。
4. `p3_dependency_observation_stress_summary.csv`：依赖链缺失与独立证据误合并的 16 个压力条件。
5. `p3_failure_cases.json`：主配置和依赖观测噪声下共 10 条失败轨迹。
6. `manifest.json`（本地完整包）或 `release_manifest.json`（GitHub 轻量包）：结果文件大小、SHA256、脚本和配置哈希。

> GitHub 轻量包不提交三个体积较大、可由固定配置确定性重建的中间文件：`frozen_events_writer_visible.jsonl`、`frozen_evaluator_labels.jsonl` 和 `p3_online_states.csv`。本地完整包保留它们；运行主程序即可重建。

## 核心结论

| 方法 | Group B 置信度 | Brier | ECE | FDMR | 独立证据 recall |
|---|---:|---:|---:|---:|---:|
| Naive | 0.907 | 0.432 | 0.407 | 0.500 | 1.000 |
| Provenance-aware | 0.516 | 0.159 | 0.225 | 0.242 | 1.000 |
| Dependency-aware | 0.265 | 0.048 | 0.179 | 0.000 | 1.000 |

无噪声受控条件支持 P3 的机制假设；50% 链缺失与 50% 误合并时，Dependency-aware 的平均 FDMR 上升到 0.082，独立 recall 降到 0.917。因此判定为 **P3 standalone Conditional Go**，不是团队级最终 Go。

## 文件分组

### 冻结输入与标签

- `frozen_events_writer_visible.jsonl`（仅本地完整包）：5,000 条 writer 可见事件，不含 evaluator 隐藏标签。
- `frozen_evaluator_labels.jsonl`（仅本地完整包）：5,000 条物理隔离的评估标签。
- `p3_trajectories.csv`：500 条轨迹的 evaluator 级元数据。
- `config.json`：本次运行使用的配置副本。

### 主结果与不确定性

- `p3_per_trajectory.csv`：1,500 条方法×轨迹结果。
- `p3_metrics.csv`：主指标及 2,000 次匹配对 bootstrap CI。
- `p3_per_seed.csv`、`p3_seed_variation.csv`：五个种子的逐种子结果和波动范围。
- `p3_by_evidence_count.csv`：按接受证据数分层的结果。

### 补充稳健性检查

- `p3_online_states.csv`（仅本地完整包）、`p3_online_metrics.csv`：15,000 条逐 Session 方法状态及描述性在线指标。
- `p3_sensitivity.csv`、`p3_sensitivity_summary.csv`：108 组置信度参数组合。
- `p3_dependency_observation_stress.csv`、`p3_dependency_observation_stress_summary.csv`：16 个依赖观测噪声组合，每点 5 个复本。

### 审阅辅助文件

- `p3_confidence_and_eec.svg`：置信度与 EEC 随证据数变化的图。
- `p3_sample.json`：小型结构化样例。
- `p3_failure_cases.json`：10 条可审计失败案例。
- `manifest.json`：本地完整包的完整性校验清单。
- `release_manifest.json`：GitHub 轻量包的完整性校验清单与排除项说明。

## 使用边界

- 本结果只证明受控合成条件下的机制可行性，不代表真实用户因果效应。
- P3 没有把 propensity weighting 当成充分因果归因。
- P3 没有独立验证真实偏好变化和真实 downstream utility。
- 当前数据尚未与 P1–P5 的团队统一冻结轨迹完成精确身份对齐。
