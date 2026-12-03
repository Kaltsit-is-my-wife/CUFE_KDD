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
# P2 on P1 shared simulator (primary)
python -I experiments/004-inflmem/p2/src/p2_shared.py
python -I experiments/004-inflmem/p2/src/g2_permutation.py \
  --input experiments/004-inflmem/p2/results/shared/p2_shared_per_user.csv \
  --writer naive --n-perm 10000 --seed 20261128

# Legacy P2 synthetic v0.2 (kept for comparison)
python -I experiments/004-inflmem/p2/src/p2_probe.py
```

- P1 shared run: seeds `[0,1,2,3,4]`，6 conditions × 2 domains × 100 users × 10 sessions；
- Legacy v0.2: seeds `20261128–20261202`，P2 自己的合成模拟器；
- 规则 writer；不调用 LLM；不依赖 MemoryCD / AcCoRD。

## 5. 当前结果（P2 shared run，2026-12-03）

规模：5 seeds × 2 domains × 6 conditions × 100 users × 10 sessions = **60,000 events**。

主结果（95% bootstrap CI）：

| writer | FDMR | PAA | GPUR | Precision | Recall | Coverage |
|---|---:|---:|---:|---:|---:|---:|
| naive | 0.532 [0.525, 0.540] | 0.468 [0.460, 0.475] | 0.458 [0.445, 0.470] | 0.468 | 0.540 [0.528, 0.553] | 0.749 [0.739, 0.758] |
| recency | 0.532 [0.525, 0.540] | 0.468 [0.460, 0.475] | 0.458 [0.445, 0.470] | 0.468 | 0.540 [0.528, 0.553] | 0.749 [0.739, 0.758] |
| provenance | 0.532 [0.525, 0.540] | 0.468 [0.460, 0.475] | 0.458 [0.445, 0.470] | 0.468 | 0.540 [0.528, 0.553] | 0.749 [0.739, 0.758] |
| oracle | 0.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |

按 P1 `trajectory_type` 的 FDMR：

| writer | A | B | C | D |
|---|---:|---:|---:|---:|
| naive / recency / provenance | 0.392 | 0.670 | 0.625 | 0.573 |
| oracle | 0.000 | 0.000 | 0.000 | 0.000 |

G2 置换（用户级，10,000 次，seed 20261128）：

| 范围 | n(A) | n(B/C) | diff | 95% CI | p (greater) | Cohen's d |
|---|---:|---:|---:|---|---:|---:|
| pooled | 750 | 843 | 0.270 | [0.248, 0.295] | 1e-4 | 1.13 |
| condition-matched | 450 | 843 | 0.222 | [0.197, 0.246] | 1e-4 | — |
| biased | 150 | 455 | 0.460 | [0.427, 0.493] | 1e-4 | 2.36 |
| neutral | 150 | 161 | 0.145 | [0.098, 0.198] | 1e-4 | 0.65 |
| randomized | 150 | 227 | 0.061 | [0.020, 0.107] | 0.0026 | 0.29 |

> 两个 `*_no_influence` 零模型中 B/C 组为空（n(B/C)=0），G2 无定义。完整结果见 `p2/results/shared/`。Legacy P2 v0.2（FDMR 0.293）保留在 `p2/README.md` §5，仅作对照，不再作为主结果。

## 6. 解释

- 在 P1 共享模拟器上，普通 writer 的 FDMR ≈ 0.532（95% CI [0.525, 0.540]）：约一半 durable memory 与真实偏好不一致。
- B = 0.670、C = 0.625，均高于 A = 0.392；A 仍非零，因为 P1 的 A 只表示 target 原本是用户最喜欢属性，agent 仍可能推荐其他属性。
- 三个普通 writer 指标完全相同：它们都在 accept 时写 durable preference；`provenance` 只多存来源 metadata，没有改变 durable 决策。
- Oracle 的 FDMR = 0、GPUR/Recall = 1：差距来自 writer 是否做因果归因。
- **G2**：pooled、两个 domain、三档曝光都显示 B/C > A；biased (0.460) > neutral (0.145) > randomized (0.061)，呈剂量关系。正式 Gate 2 仍待刘雨辰确认表述/阈值。
- 对 P4 的直接含义：**只加 provenance metadata 不够**，需要 influence-aware attribution 或 dependency-aware update。

## 7. 限制

- P1 共享模拟器 + 规则 writer；不是真实用户实验。
- A 组 FDMR 不为 0；G2 比较的是 B/C vs A 的相对差异，不是“A 绝对为 0”。
- 5 seeds × 2 domains × 6 conditions × 100 users × 10 sessions；未做参数敏感性分析。
- G2 已做用户级置换，但仍需刘雨辰确认正式 Gate 2 证据和阈值。
- 不包含 LLM writer、MemoryCD、AcCoRD、下游推荐效用。
- PAA 与 Memory Precision 在本 probe 中数值相同（所有记忆都是 durable）；P3/P4 会分离。

## 8. 下一步

1. 把 shared run 与 G2 数字交给刘雨辰，确认 Gate 2 表述/阈值；
2. 把 G2 结果补进 slides 与数字表；
3. **P3**：在 P2 的 writer 上加入 confidence / dependency 指标；
4. **P4**：实现 Influence-aware Attribution + Dependency-aware Update，对比 P2 的强基线；
5. **P5**：在 P2/P4 基础上跑闭环；
6. 后续把合成数据替换为 MemoryCD / AcCoRD，并加入真实 LLM writer；
7. 提交 `experiment/004-inflmem-p2-shared` 并开 PR。

## 9. 变更记录

| 日期 | 变更 | 记录人 |
|---|---|---|
| 2026-11-28 | 创建实验目录；实现 P2 探针与结果摘要 | @member-01 |
| 2026-11-28 | P2 v0.2：5 seeds + bootstrap 95% CI；新增 CSV/config/manifest；A/B/C/D 与文档表格对齐；补 Gate 2 对齐 | @member-01 |
| 2026-12-03 | P2 v0.3：P1 共享模拟器适配；shared run（60,000 events）；G2 用户级置换（10,000 次；pooled diff 0.270，p≈1e-4） | @member-01 |
| 2026-11-29 | P1 v0.1：共享用户模拟器、6 条件（含零模型与随机化）× Shopping/Travel × 5 seeds；G1 七项检查全部通过（Conditional Go） | 刘馨月 |
