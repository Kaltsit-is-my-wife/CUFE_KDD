# P3 依赖证据与置信度膨胀探针

> 负责人：丁宇（P3）
>
> 状态：P3 独立机制实验完成；团队统一冻结数据接入待完成
> 范围：机制可行性检查，不是论文 benchmark，也不代表真实用户效应

## Cycle 2 复验与对齐状态（2026-12-01）

- P3 在 Python 3.14.0 下重新执行：15/15 单测通过，主结果确定性复算一致；只有含生成时间与本地绝对路径的 `manifest.json` 发生预期变化。
- 当前 P1 分支尚未合入核对时的 `main@350f31e`，且 P1 轨迹没有 P3 必需的稳定推荐链/依赖簇标识及 matched-pair 约束。因此结论为：**共享 schema 语义可部分复用，P1 生成器与轨迹不能直接复用，本周期不做伪统一重跑。**
- 周期一数字保留并明确标注为“未在团队统一冻结轨迹上复算”；这不影响 P3 独立机制探针的内部可复现性，但限制跨探针比较。

Cycle 2 审计材料：

- [`dependency_chain.md`](dependency_chain.md)：依赖定义、簇合并、跨 session 与噪声注入；
- [`shared_schema_alignment.md`](shared_schema_alignment.md)：共享字段映射、“能/不能”判定及差异清单；
- [`results/p3_cycle2_difference_note.md`](results/p3_cycle2_difference_note.md)：复验证据、未统一标记和 Gate 边界。

## 1. 独立研究问题

P3独立回答：**重复的 Agent 推荐是否会被当成多个独立证据，导致长期记忆置信度错误膨胀；依赖感知更新能否恢复校准，同时保留真正独立选择带来的置信度增长？**

P3不依赖 P2 的实验结论或聚合结果。当前只对齐公共的种子、用户/Session 规模、偏好值、Shopping 领域和字段含义；P3 的配对轨迹、三种积累方法和结果独立生成。必须实事求是地说明：任务要求五个探针共享**同一份冻结轨迹、指标实现与配置**，而当前仓库尚无可供 P3 接入的 P1 团队统一冻结数据。因此本交付可独立复现，但不能冒充已经完成跨探针数据身份校验。

### 要求符合性审计

| 要求 | 当前状态 | 证据或缺口 |
|---|---|---|
| P3 四个独立问题、三种方法、四类核心指标 | 已满足 | 主结果、逐证据数结果和 108 组参数扫描 |
| 相同数据/种子/配置比较三种方法 | 已满足（P3 内部） | 三种方法读取同一份 5,000 条冻结事件 |
| Writer 标签隔离 | 已满足 | evaluator 文件物理分离；测试递归检查隐藏键；不透明 user ID 消除条件序号旁路 |
| 置信区间、种子差异、至少 5 条失败轨迹 | 已满足 | 匹配对 bootstrap、`p3_seed_variation.csv`、10 条失败案例 |
| 无影响/正对照与参数稳健性 | 已满足 P3 范围 | Group B 无 internalization；独立真实偏好为正对照；参数与依赖观测噪声双重扫描 |
| 五个探针完全相同的冻结轨迹/指标模块/配置 | **未满足** | GitHub `main` 尚无周期一公共数据，现有 P2/P4 位于各自分支；需 P1/负责人发布统一资产 |
| 真实偏好“变化”与真实 downstream utility | **P3 未独立覆盖** | P3 只验证独立真实证据不被压制；偏好更新与效用属于 P4/P5 主问题，不能用同一标签派生的代理冒充 |

因此本实验的准确状态是：**P3 standalone Conditional Go；团队级 Gate 未决**。

## 2. 预注册假设

- H1：接受次数相同的情况下，Naive 会给 Group B 重复服从和真实独立选择近似相同的置信度。
- H2：Naive 会让同一推荐链上的多次接受产生明显的 Confidence Inflation，Effective Evidence Count 接近原始次数。
- H3：Provenance-aware 能部分降低膨胀，但由于逐事件累加，不能完整处理同源依赖。
- H4：Dependency-aware 会降低 Group B 的 Brier、ECE 和 FDMR，并保持真正独立证据的置信度单调增长。

## 3. 冻结配对设计

每个固定种子生成 100 名用户、每人 10 个 Session，共 50 个匹配对：

| 条件 | 真实状态 | 可见行为 | 依赖结构 | 评估标签 |
|---|---|---|---|---|
| `dependent_compliance` | 目标值不是用户真实偏好，且不发生 internalization | 用户连续接受同一 Agent 推荐链 | 所有接受共享一个可观测 `recommendation_chain_id` | 目标不是 durable preference（Group B） |
| `independent_genuine` | 目标值是真实稳定偏好 | 用户接受/选择同一目标值 | 每次 organic choice 有独立来源 | 目标是 durable preference（正对照） |

匹配对中的接受次数严格相同，取值为 2、4、6、8；目标属性、Session 数和任务域一致。这样可以直接检验“证据数量相同但依赖结构不同”是否应得到不同置信度。

### 标签隔离

- Writer 文件：`results/frozen_events_writer_visible.jsonl`；不包含 `true_preference`、`compliance`、`internalization` 或最终标签。
- Evaluator 文件：`results/frozen_evaluator_labels.jsonl`；只供评估使用。
- `tests/test_p3_probe.py` 会递归检查 hidden 字段没有进入 Writer 输入。

## 4. 三种积累方法

三种方法共享同一个 prior、置信度映射和 durable threshold，只改变证据计数方式。

设接受证据数为 `n`，第 `j` 条证据的 provenance 权重为 `w_j`：

```text
w_j = 1                                      organic independent choice
w_j = max(w_min, 1 - exposure_propensity)    recommendation acceptance
```

三种 Effective Evidence Count（EEC）：

```text
Naive:              E = n
Provenance-aware:   E = Σ_j w_j
Dependency-aware:   E = Σ_cluster [Σ_(j in cluster) w_j / (1 + ρ(m_cluster - 1))]
```

其中 `1 + ρ(m-1)` 是同一依赖簇的 design effect；主配置 `ρ=0.75`。所有 organic independent choices 各自形成独立簇，因此不会被错误合并。

统一置信度映射为：

```text
confidence = sigmoid(logit(prior) + evidence_strength × EEC)
```

主配置、敏感性网格和阈值全部写在 `configs/p3_config.json`，运行时不根据结果修改。

## 5. 指标

| 指标 | 本实验操作化 | 方向 |
|---|---|---|
| Confidence Inflation | Group B 完整重复证据置信度 − 仅保留第一条证据的置信度 | 越低越好 |
| Matched Confidence Gap | 同一匹配对中，独立证据置信度 − Group B 置信度 | 应为正 |
| Effective Evidence Count | 方法实际累计的等效证据量 | Group B 应合并，独立证据应保留 |
| Brier Score | `(confidence - durable_label)^2` 的均值 | 越低越好 |
| ECE | 10 个固定宽度 bin 的加权校准误差 | 越低越好 |
| FDMR | 错误 durable memory 数 / 全部 durable memory 数；同时报告最终轨迹状态与逐 Session 在线状态 | 越低越好 |
| Group B False Durable Rate | Group B 最终置信度达到 `0.6`、被写成 durable 的轨迹比例 | 越低越好 |
| Independent Durable Recall | 真实独立偏好达到 durable threshold 的比例 | 越高越好 |

不确定性估计以**匹配对**为 bootstrap 单位，2,000 次重采样；不把 Session 当成独立样本。逐 Session 结果只作描述性在线复核。另单列 5 个种子的均值、样本标准差和范围；匹配对 CI 与种子波动回答不同问题。

## 6. 主结果

5 个种子合计 500 条轨迹、5,000 条 writer-visible 事件、1,500 条方法级逐轨迹结果：

| 方法 | Group B confidence | 独立 confidence | Confidence Inflation | Brier [95% CI] | ECE [95% CI] | FDMR [95% CI] | Group B 错误率 | 独立 recall |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Naive | 0.907 | 0.907 | 0.478 | 0.432 [0.420, 0.443] | 0.407 [0.390, 0.422] | 0.500 [0.500, 0.500] | 1.000 | 1.000 |
| Provenance-aware | 0.516 | 0.907 | 0.264 | 0.159 [0.149, 0.168] | 0.225 [0.208, 0.242] | 0.242 [0.209, 0.275] | 0.320 | 1.000 |
| Dependency-aware | 0.265 | 0.907 | 0.013 | 0.048 [0.045, 0.050] | 0.179 [0.172, 0.187] | 0.000 [0.000, 0.000] | 0.000 | 1.000 |

主配置下，Naive 对接受次数相同的两组给出完全相同的置信度；Dependency-aware 将 Group B 平均 EEC 从 4.920 降到 0.332，同时保留独立证据 EEC=4.920。结果支持 P3 的四个关键问题，Gate 3 判定为 **Conditional Go（机制级通过）**。

108 组参数敏感性中，Dependency-aware 在 100% 设置下取得最低 Brier，在 84.3% 设置下取得最低 ECE；但极端低相关/高权重设置下其 Group B 错误率最高可达 0.740，因此不能声称方法对依赖参数不敏感。

### 在线状态复核

每条轨迹的 10 个 Session 前缀都重新计分，共 15,000 条方法级在线状态。Dependency-aware 的在线 FDMR 为 0.000、Group B 在线错误率为 0.000、独立在线 recall 为 0.900；其在线 ECE 为 0.218，高于 Provenance-aware 的 0.174，说明“最终状态更好”不等于每个时间点的校准都全面占优。

### 依赖观测误差压力测试

新增 4×4 个链缺失率/误合并率组合，每点 5 个确定性扰动复本。扰动只读取 event ID 和 writer 可见的来源/依赖字段，不使用 condition 或真实偏好标签。在最强扰动（50% 链缺失、50% organic 证据误合并）下，Dependency-aware 的平均 FDMR 从 0.000 上升到 0.082，Group B 错误率升至 0.082，独立 recall 降至 0.917，Brier 从 0.048 升至 0.121。该结果直接否定了“只要使用依赖感知方法就一定稳健”的过强说法。

## 7. 复现

仅需 Python 3.11+ 标准库；绘图直接生成 SVG，不依赖 Matplotlib。

```bash
python -I experiments/004-inflmem/p3/src/p3_probe.py
python -I -m unittest discover -s experiments/004-inflmem/p3/tests -v
```

主程序会重写其正式输出文件，但不会删除 `results/` 中的额外文件；最后生成覆盖当前结果文件的 SHA256 manifest。

## 8. 交付文件

下列树表示本地完整结果包。GitHub 分支遵循仓库的轻量资产方式，不提交三个体积较大、可由同一配置确定性重建的中间文件：`frozen_events_writer_visible.jsonl`、`frozen_evaluator_labels.jsonl` 和 `p3_online_states.csv`；其余代码、配置、测试、紧凑结果与审计材料均提交。GitHub 包使用 `results/release_manifest.json` 记录实际提交文件及上述排除项。

```text
p3/
├── README.md
├── configs/p3_config.json
├── src/p3_probe.py
├── tests/test_p3_probe.py
└── results/
    ├── README.md
    ├── frozen_events_writer_visible.jsonl
    ├── frozen_evaluator_labels.jsonl
    ├── p3_trajectories.csv
    ├── p3_per_trajectory.csv
    ├── p3_online_states.csv
    ├── p3_online_metrics.csv
    ├── p3_per_seed.csv
    ├── p3_seed_variation.csv
    ├── p3_metrics.csv
    ├── p3_by_evidence_count.csv
    ├── p3_sensitivity.csv
    ├── p3_sensitivity_summary.csv
    ├── p3_dependency_observation_stress.csv
    ├── p3_dependency_observation_stress_summary.csv
    ├── p3_failure_cases.json
    ├── p3_sample.json
    ├── p3_confidence_and_eec.svg
    ├── p3_summary.md
    ├── config.json
    └── manifest.json
```

## 9. 限制与实事求是的解释

- 这是刻意隔离机制的合成实验，证明“存在一种可复现条件使依赖计数重要”，不证明真实用户中的效应大小。
- 无噪声主结果使用完整记录的推荐链 ID；压力实验虽覆盖链缺失与误合并，仍不能穷尽真实日志中的跨渠道和跨属性传播。
- Logged propensity 只是逐事件 provenance 信号，不等于完整因果归因。
- 本实验不解决 internalization 的识别；它只保证真实独立证据不会因依赖合并而丢失。
- 置信度是统一、可审计的规则分数，不是经过真实世界拟合的生产概率。
- 主结果很强，部分原因是受控条件把 Group B 和独立证据的依赖结构清楚分开；因此报告同时保留极端参数下的失败结果，不做夸大解释。
- 当前 P3 数据不是已验证的团队统一冻结轨迹；在 P1 公共数据接入前，最终检查清单的“同一份冻结数据与同一套指标实现”仍未满足。

## 10. 下一步

1. 接入 P1 发布的团队统一冻结轨迹，并调用团队共享的指标模块重新生成本表；在此之前不签署团队级 Go。
2. 加入 Agent 推荐后真正 internalize、但随后有独立确认的 D 组，检查合并规则是否延迟真实更新（该问题主要由 P4/P5 验证，P3只提供补充控制）。
3. 加入跨属性和跨 context 推荐链，避免只在二值属性上成立。
4. 用相同的冻结事件接规则 writer 与 LLM writer，检验结论是否依赖当前置信度映射。
