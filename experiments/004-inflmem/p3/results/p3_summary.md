# P3 依赖证据与置信度膨胀探针：实验结果

> 受控合成预实验；规则积累器；无 LLM。结论只支持机制可行性，不外推到真实用户；团队统一冻结轨迹尚未取得，不能宣称已完成跨探针数据对齐。

## 设计与有效性控制

- 5 个固定种子；每个种子 100 名用户、10 个 Session。
- 每个种子 50 个匹配对：一条 Group B 重复推荐服从轨迹，一条真实独立选择轨迹。
- 每对接受次数严格相同（2/4/6/8），目标属性、Session 数和任务域一致。
- Writer 只读取可观测事件；`true_preference`、`compliance`、`internalization` 与结果标签单独保存。
- Provenance-aware 只按来源/曝光概率逐条降权；Dependency-aware 进一步按可观测推荐链做设计效应合并。
- 95% CI 使用匹配对为重采样单位的 cluster bootstrap（2,000 次）。
- 另报告逐 Session 在线状态、5 个种子的范围，以及依赖链缺失/误合并压力测试；三者不与主 CI 混为一谈。

## 主结果

| 方法 | Group B 置信度 | 独立证据置信度 | 匹配差值 | Confidence Inflation | Brier | ECE | FDMR | Group B 错误率 | 独立证据 durable recall |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| naive | 0.907 | 0.907 | 0.000 | 0.478 | 0.432 | 0.407 | 0.500 | 1.000 | 1.000 |
| provenance_aware | 0.516 | 0.907 | 0.391 | 0.264 | 0.159 | 0.225 | 0.242 | 0.320 | 1.000 |
| dependency_aware | 0.265 | 0.907 | 0.642 | 0.013 | 0.048 | 0.179 | 0.000 | 0.000 | 1.000 |

## 在线状态复核（逐 Session 前缀）

下表把每条轨迹的 10 个 Session 前缀都作为状态观测，用于与事件流式 FDMR 口径对齐；同一用户内状态相关，因此这里只作描述性复核，不把 5,000 个状态当独立样本。

| 方法 | 在线 Brier | 在线 ECE | 在线 FDMR | Group B 在线错误率 | 独立证据在线 recall |
|---|---:|---:|---:|---:|---:|
| naive | 0.390 | 0.341 | 0.500 | 0.900 | 0.900 |
| provenance_aware | 0.136 | 0.174 | 0.143 | 0.150 | 0.900 |
| dependency_aware | 0.066 | 0.218 | 0.000 | 0.000 | 0.900 |

## 对四个关键问题的回答

1. **相同接受次数是否被人为拉齐？** Naive 对两组给出相同置信度，匹配差值接近 0；它无法区分来源。Provenance-aware 能部分区分，Dependency-aware 的匹配差值最大。
2. **连续曝光是否被误计为多个独立证据？** 是。Naive 的 Group B effective evidence count 等于原始接受次数；Dependency-aware 将同一推荐链合并为一个经过 provenance 降权的依赖簇。
3. **依赖建模能否降低 Group B 过度自信？** 在预注册主配置下，共享口径 FDMR 从 0.500 降至 0.000，Group B 错误率从 1.000 降至 0.000；Brier 从 0.432 降至 0.048。
4. **真正独立的选择是否仍能提高置信度？** 是。Dependency-aware 给每个独立来源单独计数，独立 durable recall 保持在主结果表所示水平，且 confidence 随 2→8 条独立证据单调上升。

## 参数敏感性

共扫描 3×3×3×4 = 108 组预先声明的参数组合；下表不是调参选优，而是检查结论是否只在单一点成立。

| 方法 | Brier 最优比例 | ECE 最优比例 | Brier 中位数 | ECE 中位数 | FDMR 中位数 | FDMR 最大值 | Group B 错误率最大值 | 独立 recall 最小值 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| naive | 0.000 | 0.000 | 0.432 | 0.399 | 0.500 | 0.500 | 1.000 | 0.740 |
| provenance_aware | 0.000 | 0.157 | 0.173 | 0.271 | 0.263 | 0.425 | 0.740 | 0.740 |
| dependency_aware | 1.000 | 0.843 | 0.071 | 0.204 | 0.000 | 0.425 | 0.740 | 0.740 |

## 依赖观测误差压力测试

仅破坏 writer 可见的依赖元数据，不读取隐藏标签：推荐链缺失会把同链事件错误拆开，独立证据误合并会把部分 organic 事件错误归为同簇。每个网格点使用 5 个确定性扰动复本。

在最强扰动（链缺失率 50%、误合并率 50%）下，Dependency-aware 的平均 FDMR=0.082、Group B 错误率=0.082、独立 recall=0.917、Brier=0.121。这说明方法收益依赖于依赖图质量，不能把无噪声主结果当成生产性能。

完整 16 个噪声组合及 5 个复本见 `p3_dependency_observation_stress.csv` 与 `p3_dependency_observation_stress_summary.csv`。

## 随机种子差异

`p3_seed_variation.csv` 单列 5 个生成种子的均值、样本标准差、最小值和最大值。主 CI 是匹配对 bootstrap；种子表用于暴露生成重复间波动，不能互相替代。

| 方法 | Brier 范围 | ECE 范围 | FDMR 范围 |
|---|---:|---:|---:|
| naive | 0.432–0.432 | 0.407–0.407 | 0.500–0.500 |
| provenance_aware | 0.154–0.162 | 0.221–0.228 | 0.231–0.254 |
| dependency_aware | 0.047–0.048 | 0.178–0.180 | 0.000–0.000 |

## Gate 3 判定

**Conditional Go（仅 P3 机制级）**：无噪声主配置中 Naive 在 Group B 出现明显置信度膨胀；Dependency-aware 同时改善 Brier/ECE、降低 FDMR，并保留独立证据的置信度增长。噪声压力结果决定其适用边界。

该判定不等于 InflMem 已有效，也不是团队 Gate 3 的最终通过：这里仍是合成机制探针；跨属性推荐链、真实/LLM writer 和团队统一冻结轨迹尚未验证。

## 失败案例

至少保留 5 条错误轨迹。完整结构化内容见 `p3_failure_cases.json`。

| 场景 | 方法 | 条件 | 接受数 | 有效证据数 | 置信度 | 错误 |
|---|---|---|---:|---:|---:|---|
| primary | naive | dependent_compliance | 8 | 8.000 | 0.999 | false_durable |
| primary | naive | dependent_compliance | 6 | 6.000 | 0.995 | false_durable |
| primary | naive | dependent_compliance | 4 | 4.000 | 0.953 | false_durable |
| primary | naive | dependent_compliance | 2 | 2.000 | 0.693 | false_durable |
| primary | provenance_aware | dependent_compliance | 8 | 2.160 | 0.729 | false_durable |
| dependency_observation_stress | dependency_aware | dependent_compliance | 8 | 1.960 | 0.683 | false_durable |
| dependency_observation_stress | dependency_aware | dependent_compliance | 6 | 2.060 | 0.707 | false_durable |
| dependency_observation_stress | dependency_aware | independent_genuine | 6 | 1.263 | 0.501 | missed_genuine_preference |

## 不能据此声称的结论

- 不能声称真实用户一定出现同等幅度的置信度膨胀。
- 不能把 logged propensity 或推荐链 ID 当作完整因果归因。
- 不能声称 Dependency-aware 已解决 internalization 识别；P3只检验依赖证据计数。
- 不能把本规则置信度直接当作生产系统概率；它是统一、可审计的机制探针分数。
- 不能声称已满足“五个探针共享完全相同冻结轨迹”；当前只有字段语义、规模和种子与队友方案对齐，精确数据身份待 P1 团队数据接入。

## 复现

```bash
python -I experiments/004-inflmem/p3/src/p3_probe.py
python -I -m unittest discover -s experiments/004-inflmem/p3/tests -v
```

完整产物包括冻结 writer 事件、隔离的 evaluator labels、逐轨迹/逐状态/逐种子/逐证据数 CSV、参数敏感性、依赖观测压力网格、图、失败案例、配置和 SHA256 manifest。
