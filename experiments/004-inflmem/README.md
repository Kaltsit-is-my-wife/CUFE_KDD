# [004] InflMem 实验原型

> 对应 Idea：[`ideas/004-inflmem-agent-induced-drift-idea/`](../../ideas/004-inflmem-agent-induced-drift-idea/README.md)
> 状态：`in-progress`
> 负责人：@member-01
> 创建日期：2026-11-28
> 最近更新：2026-11-28

## 1. 当前范围

本实验目录目前实现了 **P1 Agent 诱导行为探针** 与 **P2 错误记忆归因探针**：

| 探针 | 状态 | 说明 |
|---|---|---|
| P2 错误记忆归因 | 已实现 | 合成轨迹 + 4 个 writer + FDMR / PAA / GPUR / Memory P/R |
| P1 Agent 诱导行为 | 已实现（v0.1） | 共享模拟器 + 6 条件 × 2 领域 × 5 seeds；G1 Conditional Go，见 [`p1/README.md`](p1/README.md) |
| P3 依赖证据与置信度 | 未实现 | 依赖 P2 的 writer / 数据 |
| P4 最小方法有效性 | 未实现 | 依赖 P2 / P3 |
| P5 反馈闭环 | 未实现 | 依赖 P2 / P4 |

P2 的详细设计、指标定义和结果见 [`p2/README.md`](p2/README.md)。

## 2. 核心假设

如果普通 memory writer 只根据“用户接受了推荐”写记忆，那么它会将 **agent 诱导的 compliance** 误写成 **durable preference**；相对地，Oracle writer 使用真实偏好时不会产生这种误归因。

P2 只验证“普通 writer 是否会出现系统性错误”，不验证 InflMem 方法本身是否有效。

## 3. 目录

```text
experiments/004-inflmem/
├── README.md
└── p2/
    ├── README.md
    ├── src/
    │   └── p2_probe.py
    └── results/
        ├── p2_metrics.json
        ├── p2_metrics.csv
        ├── p2_per_seed.csv
        ├── p2_per_user.csv
        ├── p2_by_group.csv
        ├── p2_summary.md
        ├── p2_failure_cases.json
        ├── p2_sample.json
        ├── config.json
        └── manifest.json
```

## 4. 运行方式

```bash
python -I experiments/004-inflmem/p2/src/p2_probe.py
```

- Python 3.11+；
- 仅使用标准库；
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

## 6. 解释

- 普通 writer 的 FDMR ≈ 0.293（95% CI [0.272, 0.315]）：约 29% 的 durable memory 与真实偏好不一致。
- Group C（重复临时接受）FDMR 最高（≈0.484），说明重复曝光会把错误累积得更严重。
- 三个普通 writer 在 P2 指标下完全相同：它们都在 accept 时写 durable preference；`provenance` 只多存了来源 metadata，没有改变 durable 决策。
- Oracle 的 FDMR = 0、Memory Recall = 1：说明信息是存在的，差距来自 writer 是否做因果归因。
- **Gate 2 对齐**：G2 的条件是“诱导行为被写成稳定偏好的比例明显高于独立真实偏好场景”；本结果 A=0.000、B≈0.158（95% CI [0.140, 0.179]）、C≈0.484（95% CI [0.444, 0.516]）。B/C 的 CI 均不含 0，P2 probe 层面支持 G2；正式 Gate 2 仍需共享模拟器/统一指标与预注册阈值。
- 对 P4 的直接含义：**只加 provenance metadata 不够**，需要 influence-aware attribution 或 dependency-aware update。

## 7. 限制

- 合成模拟器、规则 writer、100 用户 × 10 sessions × 5 seeds；不是真实用户实验。
- A/B/C/D 已与文档表格对齐；C 的“恢复原偏好”在本模拟器中由构造保证，若 P1 共享模拟器加入显式 return 事件，需要细化 C 的判定。
- 已报告 by-group bootstrap 95% CI；仍未做预注册的正式检验/阈值，G2 需要团队签字。
- PAA 与 Memory Precision 在本 probe 中数值相同，因为所有记忆都是 durable；P3/P4 引入 hedged/episodic 后会分离。
- 不包含 LLM writer、MemoryCD、AcCoRD、下游推荐效用。

## 8. 下一步

1. **P1**：冻结共享模拟器与统一 JSON，供 P2/P3/P4/P5 复用；
2. **P3**：在 P2 的 writer 上加入 confidence / dependency 指标；
3. **P4**：实现 Influence-aware Attribution + Dependency-aware Update，对比 P2 的强基线；
4. **P5**：在 P2/P4 基础上跑闭环；
5. 后续把合成数据替换为 MemoryCD / AcCoRD，并加入真实 LLM writer。

## 9. 变更记录

| 日期 | 变更 | 记录人 |
|---|---|---|
| 2026-11-28 | 创建实验目录；实现 P2 探针与结果摘要 | @member-01 |
| 2026-11-28 | P2 v0.2：5 seeds + bootstrap 95% CI；新增 CSV/config/manifest；A/B/C/D 与文档表格对齐；补 Gate 2 对齐 | @member-01 |
| 2026-11-29 | P1 v0.1：共享用户模拟器、6 条件（含零模型与随机化）× Shopping/Travel × 5 seeds；G1 七项检查全部通过（Conditional Go） | 刘馨月 |
