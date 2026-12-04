# [004] InflMem 实验原型

> 对应 Idea：[`ideas/004-inflmem-agent-induced-drift-idea/`](../../ideas/004-inflmem-agent-induced-drift-idea/README.md)
> 状态：`in-progress`
> 负责人：@member-01
> 创建日期：2026-11-28
> 最近更新：2026-12-04

## 1. 当前范围

本实验目录目前实现了 **P1 Agent 诱导行为探针**、**P2 错误记忆归因探针**、**P3 依赖证据与置信度探针** 与 **P4 最小方法有效性探针**，并接收了 **P5 反馈闭环交付包**：

| 探针 | 状态 | 说明 |
|---|---|---|
| P2 错误记忆归因 | 已实现 | 合成轨迹 + 4 个 writer + FDMR / PAA / GPUR / Memory P/R |
| P1 Agent 诱导行为 | 已实现（v0.1） | 共享模拟器 + 6 条件 × 2 领域 × 5 seeds；G1 Conditional Go，见 [`p1/README.md`](p1/README.md) |
| P3 依赖证据与置信度 | 已实现（standalone Conditional Go） | 依赖链 EEC + matched pair + 校准/FDMR；尚未在团队统一冻结轨迹上复算，见 [`p3/README.md`](p3/README.md)；共享 schema 复用判定见 [`p3/shared_schema_alignment.md`](p3/shared_schema_alignment.md) |
| P4 最小方法有效性 | 已实现 | P2 兼容模拟器 + 9 个 writer + Bayesian 影响归因 + 依赖降权 + G4 |
| P5 反馈闭环 | 已实现（交付包） | protocol_aligned / repair_all / deep_all 三轮结果，见 [`P5_交付包/README.md`](P5_交付包/README.md) |
| 共享模拟器 | v1.0.0（接口草案，12-04 冻结） | 从 P1 抽出的 `simulator.py` / `metrics.py` + 接口说明 + 回归测试，见 [`shared/README.md`](shared/README.md) |

P2 的详细设计、指标定义和结果见 [`p2/README.md`](p2/README.md)；
P3 的依赖链定义、口径边界和结果见 [`p3/README.md`](p3/README.md)；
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
# P2 on P1 shared simulator (primary)
python -I experiments/004-inflmem/p2/src/p2_shared.py
python -I experiments/004-inflmem/p2/src/g2_permutation.py \
  --input experiments/004-inflmem/p2/results/shared/p2_shared_per_user.csv \
  --writer naive --n-perm 10000 --seed 20261128

# Legacy P2 synthetic v0.2 (kept for comparison)
python -I experiments/004-inflmem/p2/src/p2_probe.py
python -I experiments/004-inflmem/p4/src/p4_probe.py
python -m unittest discover -s experiments/004-inflmem/p4/tests -v
```

- P1 shared run: seeds `[0,1,2,3,4]`，6 conditions × 2 domains × 100 users × 10 sessions；
- Legacy v0.2: seeds `20261128–20261202`，P2 自己的合成模拟器；
- P4 探针：5 个种子 `20261128`–`20261202`；Python 3.11+，仅使用标准库，画图可选 matplotlib；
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

- 在 P1 共享模拟器上，普通 writer 的 FDMR ≈ 0.532（95% CI [0.525, 0.540]）：约一半 durable memory 与真实偏好不一致。
- B = 0.670、C = 0.625，均高于 A = 0.392；A 仍非零，因为 P1 的 A 只表示 target 原本是用户最喜欢属性，agent 仍可能推荐其他属性。
- 三个普通 writer 指标完全相同：它们都在 accept 时写 durable preference；`provenance` 只多存来源 metadata，没有改变 durable 决策。
- Oracle 的 FDMR = 0、GPUR/Recall = 1：差距来自 writer 是否做因果归因。
- **G2**：pooled、两个 domain、三档曝光都显示 B/C > A；biased (0.460) > neutral (0.145) > randomized (0.061)，呈剂量关系。正式 Gate 2 仍待刘雨辰确认表述/阈值。
- 对 P4 的直接含义：**只加 provenance metadata 不够**，需要 influence-aware attribution 或 dependency-aware update。
- P4 已实现并验证：Bayesian 影响归因把 FDMR 从 0.135 降到 0.083，并把全 policy GPUR 从 0.553 提到 0.674；再叠加依赖降权后 FDMR 降到 0.078，但 GPUR 回落到 0.640。两个机制不是同等的：归因有效，依赖降权只是边际改进。
- P4 的识别边界：`biased` 高曝光子集下 compliance 与 internalization 的接受率差异很小（0.7 vs 0.9），InflMem 在该子集上更保守，GPUR 低于 aggressive 强基线；`neutral/randomized` 的 GPUR 明显更高。

## 7. 限制

- P1 共享模拟器 + 规则 writer；不是真实用户实验。
- A 组 FDMR 不为 0；G2 比较的是 B/C vs A 的相对差异，不是“A 绝对为 0”。
- P2 shared run 为 5 seeds × 2 domains × 6 conditions × 100 users × 10 sessions；P4 是合成模拟器探针，均不代表真实用户实验。
- 已报告 by-group bootstrap 95% CI 并完成 G2 用户级置换；仍需团队确认正式 Gate 2 证据和阈值。
- 不包含 LLM writer、MemoryCD、AcCoRD、下游推荐效用。
- A/B/C/D 已与文档表格对齐；C 的“恢复原偏好”在本模拟器中由构造保证，若 P1 共享模拟器加入显式 return 事件，需要细化 C 的判定。
- P4 已报告参数敏感性；其 biased 子集 GPUR 低于 aggressive 强基线，且依赖降权收益较小，这是合成环境下的识别权衡，不是最终方法结论。
- PAA 与 Memory Precision 在 P2 中数值相同，因为所有记忆都是 durable；P3/P4 引入 hedged/episodic 后会分离。

## 8. 下一步

1. 把 shared run 与 G2 数字交给刘雨辰，确认 Gate 2 表述/阈值，并把结果补进 slides 与数字表；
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
| 2026-12-03 | P2 v0.3：P1 共享模拟器适配；shared run（60,000 events）；G2 用户级置换（10,000 次；pooled diff 0.270，p≈1e-4） | @member-01 |
| 2026-12-03 | 共享模拟器 v1.0.0：从 P1 抽出到 `shared/`，P1 改为兼容层，P1 回归数字不变 | 刘馨月 |
| 2026-12-03 | P4 v0.2：在共享模拟器上重跑（未调参，seeds 20261128–20261202），FDMR 相对强基线下降 30%，但 GPUR 护栏不通过，G4 FAIL；旧数字保留 | 刘馨月 |
| 2026-12-04 | 合入 P5 反馈闭环交付包（protocol_aligned / repair_all / deep_all）；README 恢复为 004 实验总览并把 P5 登记为已实现 | @member-01 |
