# [004] InflMem 实验原型

> 对应 Idea：[`ideas/004-inflmem-agent-induced-drift-idea/`](../../ideas/004-inflmem-agent-induced-drift-idea/README.md)
> 状态：`in-progress`
> 负责人：@member-01
> 创建日期：2026-11-28
> 最近更新：2026-12-04

## 1. 当前范围

本实验目录目前实现了 **P1 Agent 诱导行为探针**、**P2 错误记忆归因探针**、**P3 依赖证据与置信度**、**P4 最小方法有效性探针**，并接收了 **P5 反馈闭环交付包**：

| 探针 | 状态 | 说明 |
|---|---|---|
| P2 错误记忆归因 | 已实现 | 合成轨迹 + 4 个 writer + FDMR / PAA / GPUR / Memory P/R |
| P1 Agent 诱导行为 | 已实现（v0.1） | 共享模拟器 + 6 条件 × 2 领域 × 5 seeds；G1 Conditional Go，见 [`p1/README.md`](p1/README.md) |
| P3 依赖证据与置信度 | 已实现（独立机制实验，PR #8） | 见 [`p3/README.md`](p3/README.md)；当前不能直接复用 shared v1，差异见 [`p3/shared_schema_alignment.md`](p3/shared_schema_alignment.md) |
| P4 最小方法有效性 | 已实现 | P2 兼容模拟器 + 9 个 writer + Bayesian 影响归因 + 依赖降权 + G4 |
| P5 反馈闭环 | 已实现（交付包） | protocol_aligned / repair_all / deep_all 三轮结果，见 [`P5_交付包/README.md`](P5_交付包/README.md) |
| 共享模拟器 | v1.0.0（接口草案，12-04 冻结） | 从 P1 抽出的 `simulator.py` / `metrics.py` + 接口说明 + 回归测试，见 [`shared/README.md`](shared/README.md) |

P2 的详细设计、指标定义和结果见 [`p2/README.md`](p2/README.md)；
P4 的详细设计、G4 判定和结果见 [`p4/README.md`](p4/README.md)；
P5 的材料入口见 [`P5_交付包/README.md`](P5_交付包/README.md)，其中 `P5_交付包/experiments/004-inflmem/p5/` 保留了上传时的原始目录结构。

## 2. 核心假设

如果普通 memory writer 只根据“用户接受了推荐”写记忆，那么它会将 **agent 诱导的 compliance** 误写成 **durable preference**；相对地，Oracle writer 使用真实偏好时不会产生这种误归因。

P2 只验证“普通 writer 是否会出现系统性错误”，不验证 InflMem 方法本身是否有效。

## 3. 目录

```text
experiments/004-inflmem/
├── README.md
├── p2/
│   ├── README.md
│   ├── src/
│   │   └── p2_probe.py
│   └── results/
│       ├── p2_metrics.json
│       ├── p2_metrics.csv
│       ├── p2_per_seed.csv
│       ├── p2_per_user.csv
│       ├── p2_by_group.csv
│       ├── p2_summary.md
│       ├── p2_failure_cases.json
│       ├── p2_sample.json
│       ├── config.json
│       └── manifest.json
└── p4/
    ├── README.md
    ├── src/
    │   └── p4_probe.py
    ├── tests/
    │   └── test_p4_probe.py
    └── results/
        ├── p4_metrics.json / p4_gate.json / p4_metrics.csv
        ├── p4_per_seed.csv / p4_per_user.csv
        ├── p4_by_group.csv / p4_by_policy.csv / p4_sweep.csv
        ├── p4_summary.md / p4_failure_cases.json / p4_sample.json
        ├── config.json / manifest.json
        └── figures/
```

## 4. 运行方式

```bash
python -I experiments/004-inflmem/p2/src/p2_probe.py
python -I experiments/004-inflmem/p4/src/p4_probe.py
python -m unittest discover -s experiments/004-inflmem/p4/tests -v
```

- Python 3.11+；
- 仅使用标准库；P4 画图可选 matplotlib；
- 不调用 LLM；
- 不依赖 MemoryCD / AcCoRD；
- 5 个种子：`20261128`–`20261202`。

## 5. 当前结果（P2，5 seeds）

主结果（mean ± std [95% CI]）：

| writer | FDMR | PAA | Genuine Update Recall | Memory Precision | Memory Recall | Durable Coverage |
|---|---:|---:|---:|---:|---:|---:|
| naive | 0.293 ± 0.007 [0.272, 0.315] | 0.707 ± 0.007 [0.685, 0.728] | 1.000 ± 0.000 [1.000, 1.000] | 0.707 ± 0.007 | 0.752 ± 0.026 [0.712, 0.786] | 0.962 ± 0.006 [0.956, 0.968] |
| recency | 0.293 ± 0.007 [0.272, 0.315] | 0.707 ± 0.007 [0.685, 0.728] | 1.000 ± 0.000 [1.000, 1.000] | 0.707 ± 0.007 | 0.752 ± 0.026 [0.712, 0.786] | 0.962 ± 0.006 [0.956, 0.968] |
| provenance | 0.293 ± 0.007 [0.272, 0.315] | 0.707 ± 0.007 [0.685, 0.728] | 1.000 ± 0.000 [1.000, 1.000] | 0.707 ± 0.007 | 0.752 ± 0.026 [0.712, 0.786] | 0.962 ± 0.006 [0.956, 0.968] |
| oracle | 0.000 ± 0.000 [0.000, 0.000] | 1.000 ± 0.000 [1.000, 1.000] | 1.000 ± 0.000 [1.000, 1.000] | 1.000 ± 0.000 | 1.000 ± 0.000 [1.000, 1.000] | 1.000 ± 0.000 [1.000, 1.000] |

按轨迹组拆分的 FDMR（5-seed mean）：

```text
naive      A=0.000 B=0.158 C=0.484 D=0.282
recency    A=0.000 B=0.158 C=0.484 D=0.282
provenance A=0.000 B=0.158 C=0.484 D=0.282
oracle     A=0.000 B=0.000 C=0.000 D=0.000
```

### 5.3 P4 最小方法有效性（5 seeds，mean）

| writer | FDMR | GPUR event. | GPUR event. (biased) | Brier(final) | Utility |
|---|---:|---:|---:|---:|---:|
| naive | 0.293 | 0.785 | 0.816 | 0.248 | 0.807 |
| provenance_hedge（强基线） | 0.135 | 0.553 | 0.689 | 0.187 | 0.855 |
| influence_only | 0.083 | 0.674 | 0.645 | 0.094 | 0.867 |
| dependency_only | 0.077 | 0.615 | 0.593 | 0.096 | 0.868 |
| **inflmem** | **0.078** | **0.640** | **0.593** | **0.094** | **0.867** |
| oracle | 0.000 | 1.000 | 1.000 | 0.000 | 0.900 |

**G4：PASS**（FDMR 相对强基线 −41.9%；全 policy GPUR +8.7pp；utility +1.4%；Brier −0.094；Write coverage 1.000、Durable coverage 为基线的 91.8%）。

机制分解的诚实结论：influence-aware attribution 是主要贡献者；dependency-aware update 只带来边际 FDMR 收益（0.083 → 0.078），并以约 3.4pp 全 policy GPUR 为代价。biased 子集 GPUR 低于 aggressive 强基线（0.593 vs 0.689），配对 CI 跨 0，不能宣称显著变差。

## 6. 解释

- 普通 writer 的 FDMR ≈ 0.293（95% CI [0.272, 0.315]）：约 29% 的 durable memory 与真实偏好不一致。
- Group C（重复临时接受）FDMR 最高（≈0.484），说明重复曝光会把错误累积得更严重。
- 三个普通 writer 在 P2 指标下完全相同：它们都在 accept 时写 durable preference；`provenance` 只多存了来源 metadata，没有改变 durable 决策。
- Oracle 的 FDMR = 0、Memory Recall = 1：说明信息是存在的，差距来自 writer 是否做因果归因。
- **Gate 2 对齐**：G2 的条件是“诱导行为被写成稳定偏好的比例明显高于独立真实偏好场景”；本结果 A=0.000、B≈0.158（95% CI [0.140, 0.179]）、C≈0.484（95% CI [0.444, 0.516]）。B/C 的 CI 均不含 0，P2 probe 层面支持 G2；正式 Gate 2 仍需共享模拟器/统一指标与预注册阈值。
- 对 P4 的直接含义：**只加 provenance metadata 不够**，需要 influence-aware attribution 或 dependency-aware update。
- P4 已实现并验证：Bayesian 影响归因把 FDMR 从 0.135 降到 0.083，并把全 policy GPUR 从 0.553 提到 0.674；再叠加依赖降权后 FDMR 降到 0.078，但 GPUR 回落到 0.640。两个机制不是同等的：归因有效，依赖降权只是边际改进。
- P4 的识别边界：`biased` 高曝光子集下 compliance 与 internalization 的接受率差异很小（0.7 vs 0.9），InflMem 在该子集上更保守，GPUR 低于 aggressive 强基线；`neutral/randomized` 的 GPUR 明显更高。

## 7. 限制

- 合成模拟器、规则 writer、100 用户 × 10 sessions × 5 seeds；不是真实用户实验。
- A/B/C/D 已与文档表格对齐；C 的“恢复原偏好”在本模拟器中由构造保证，若 P1 共享模拟器加入显式 return 事件，需要细化 C 的判定。
- 已报告 by-group bootstrap 95% CI；仍未做预注册的正式检验/阈值，G2 需要团队签字。
- PAA 与 Memory Precision 在 P2 中数值相同，因为所有记忆都是 durable；P3/P4 引入 hedged/episodic 后会分离。
- 不包含 LLM writer、MemoryCD、AcCoRD、真实下游推荐效用。
- P4 的偏置子集 GPUR 低于 aggressive 强基线，且依赖降权收益较小；这是合成环境下的识别权衡，不是最终方法结论。

## 8. 下一步

1. **P1**：冻结共享模拟器与统一 JSON，供 P2/P3/P4/P5 复用；
2. **P3**：在 P2 的 writer 上加入 confidence / dependency 指标；
3. **P4 后续**：加入 persistence test / randomized exploration，改善 `biased` 子集的可识别性；在 MemoryCD 20 用户子集上接入真实 backend；
4. **P5**：在 P2/P4 基础上跑闭环，检验 SFB / CR / 长期漂移；
5. 后续把合成数据替换为 MemoryCD / AcCoRD，并加入真实 LLM writer。

## 9. 变更记录

| 日期 | 变更 | 记录人 |
|---|---|---|
| 2026-11-28 | 创建实验目录；实现 P2 探针与结果摘要 | @member-01 |
| 2026-11-28 | P2 v0.2：5 seeds + bootstrap 95% CI；新增 CSV/config/manifest；A/B/C/D 与文档表格对齐；补 Gate 2 对齐 | @member-01 |
| 2026-11-29 | P1 v0.1：共享用户模拟器、6 条件（含零模型与随机化）× Shopping/Travel × 5 seeds；G1 七项检查全部通过（Conditional Go） | 刘馨月 |
| 2026-11-29 | 实现 P4 最小方法有效性探针：P2 兼容模拟器、Bayesian 影响归因 + 依赖降权、9 writer、G4 PASS、参数敏感性、13 个单测 | @YuchenLiu |
| 2026-12-03 | 共享模拟器 v1.0.0：从 P1 抽出到 `shared/`，P1 改为兼容层，P1 回归数字不变 | 刘馨月 |
| 2026-12-03 | P4 v0.2：在共享模拟器上重跑（未调参，seeds 20261128–20261202），FDMR 相对强基线下降 30%，但 GPUR 护栏不通过，G4 FAIL；旧数字保留 | 刘馨月 |
| 2026-12-04 | 合入 P5 反馈闭环交付包（protocol_aligned / repair_all / deep_all）；README 恢复为 004 实验总览并把 P5 登记为已实现 | @member-01 |
