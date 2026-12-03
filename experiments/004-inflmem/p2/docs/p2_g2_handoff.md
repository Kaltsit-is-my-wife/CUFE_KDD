# P2 + G2 交接说明

> 交接给：刘雨辰（Gate 2 / 汇报）  
> 抄送：刘馨月（P1）、P3–P5  
> 日期：2026-12-03  
> 分支：`experiment/004-inflmem-p2-shared`  
> 状态：P2 shared run + G2 置换已完成；等待刘雨辰确认 Gate 2 表述/阈值

---

## 1. 一句话结论

在 P1 共享模拟器上，普通 memory writer 的 FDMR = **0.532**（oracle = 0）；G2 的 B/C vs A 差异为 **pooled 0.270、condition-matched 0.222**，两者 p ≈ 1e-4，且 **biased > neutral > randomized**。

**方向性/统计上都支持 G2；正式 Gate 2 仍待刘雨辰确认表述与阈值。**

---

## 2. 已冻结的口径

- P1 seeds `[0,1,2,3,4]`；
- prior preference 从同流中最近的**可观测 `independent_choice`** 推导，不使用 `initial_preference`；
- writer 只看推荐 + 接受/拒绝；evaluator 用 3 次独立选择；
- 主结果 pooled across 6 conditions × 2 domains；per-condition/domain 作敏感性；
- A/B/C/D 用 P1 `trajectory_type`；
- `no_rec` 不更新记忆；
- G2 用户级置换，固定组大小，10,000 次，seed `20261128`。

详细映射见 [`p1_p2_mapping.md`](p1_p2_mapping.md)。

---

## 3. P2 shared run

规模：5 seeds × 2 domains × 6 conditions × 100 users × 10 sessions = **60,000 events**。

| writer | FDMR | PAA | GPUR | Precision | Recall | Coverage |
|---|---:|---:|---:|---:|---:|---:|
| naive | 0.532 [0.525, 0.540] | 0.468 | 0.458 | 0.468 | 0.540 | 0.749 |
| recency | 0.532 [0.525, 0.540] | 0.468 | 0.458 | 0.468 | 0.540 | 0.749 |
| provenance | 0.532 [0.525, 0.540] | 0.468 | 0.458 | 0.468 | 0.540 | 0.749 |
| oracle | 0.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |

按 P1 `trajectory_type` 的 FDMR：

| writer | A | B | C | D |
|---|---:|---:|---:|---:|
| naive / recency / provenance | 0.392 | 0.670 | 0.625 | 0.573 |
| oracle | 0.000 | 0.000 | 0.000 | 0.000 |

> A 组不是 0：P1 的 A 只表示 target 原本是用户最喜欢属性，agent 仍可能推荐其他属性。G2 比较的是 B/C vs A 的相对差异。

---

## 4. G2 置换

| 范围 | n(A) | n(B/C) | diff | 95% CI | p (greater) | Cohen's d |
|---|---:|---:|---:|---|---:|---:|
| pooled | 750 | 843 | 0.270 | [0.248, 0.295] | 1e-4 | 1.13 |
| condition-matched | 450 | 843 | 0.222 | [0.197, 0.246] | 1e-4 | — |
| shopping | 365 | 428 | 0.273 | [0.239, 0.304] | 1e-4 | 1.16 |
| travel | 385 | 415 | 0.268 | [0.233, 0.300] | 1e-4 | 1.10 |
| biased | 150 | 455 | 0.460 | [0.427, 0.493] | 1e-4 | 2.36 |
| neutral | 150 | 161 | 0.145 | [0.098, 0.198] | 1e-4 | 0.65 |
| randomized | 150 | 227 | 0.061 | [0.020, 0.107] | 0.0026 | 0.29 |

两个 `*_no_influence` 零模型中 B/C 组为空（n(B/C)=0），G2 无定义；这与“没有 agent 影响就没有 B/C 诱导轨迹”一致。

condition-matched 是在 biased / neutral / randomized 三个有效条件内等权平均，回应清单 A6 的条件匹配敏感性要求。

---

## 5. 文件与复现

| 内容 | 路径 |
|---|---|
| P2 shared runner | [`src/p2_shared.py`](../src/p2_shared.py) |
| P1 → P2 adapter | [`src/p1_adapter.py`](../src/p1_adapter.py) |
| G2 置换 | [`src/g2_permutation.py`](../src/g2_permutation.py) |
| P2 汇总 | [`results/shared/p2_shared_summary.md`](../results/shared/p2_shared_summary.md) |
| P2 指标 | [`results/shared/p2_shared_metrics.json`](../results/shared/p2_shared_metrics.json) |
| 逐用户 | [`results/shared/p2_shared_per_user.csv`](../results/shared/p2_shared_per_user.csv) |
| G2 汇总 | [`results/shared/g2_summary.md`](../results/shared/g2_summary.md) |
| G2 JSON | `results/shared/g2_permutation_*.json` |

复现：

```bash
python -I experiments/004-inflmem/p2/src/p2_shared.py

python -I experiments/004-inflmem/p2/src/g2_permutation.py \
  --input experiments/004-inflmem/p2/results/shared/p2_shared_per_user.csv \
  --writer naive --n-perm 10000 --seed 20261128

python -I experiments/004-inflmem/p2/src/g2_permutation.py \
  --input experiments/004-inflmem/p2/results/shared/p2_shared_per_user.csv \
  --writer naive --stratify-by condition --n-perm 10000 --seed 20261128
```

测试：

```bash
python -I -m unittest discover -s experiments/004-inflmem/p2/tests -p "test_*.py"
```

当前 13 个测试通过；`p2_shared_metrics.json` 连续两次运行 SHA256 一致。

---

## 6. Official vs legacy

- **Official**：P1 shared run（§3）与 G2（§4）；
- **Legacy**：P2 自己合成模拟器的 v0.2（FDMR 0.293、GPUR 1.000），保留在 [`README.md`](../README.md) §5，只作对照，不再作为主结果。

---

## 7. 需要刘雨辰确认

1. Gate 2 的正式表述：用 pooled 还是 condition-matched 作为主口径？
2. G2 的“明显高于”阈值/措辞，是否可以写“显著”（p≈1e-4）？
3. 两个 zero-model 的“undefined”如何写进负对照：是“无 B/C 轨迹”还是“G2 不适用”？
4. P2 与 P1 的可比性声明：是否按“共享事件流上的 writer 机制证据，不声称同分布”来写？
5. 是否需要把 P2/G2 数字加入数字表 v1 和 slides 备份页？

---

## 8. 限制

- P1 共享模拟器 + 规则 writer；不是真实用户实验。
- A 组 FDMR ≠ 0；G2 是 B/C vs A 的相对差异。
- 未接 LLM、MemoryCD、AcCoRD、下游推荐效用。
- P2 指标仍在 P2 侧，未迁到 P5 的统一 `metrics.py`。
- 5 seeds × 2 domains × 6 conditions；未做参数敏感性分析。

---

## 9. 交接检查清单

- [x] P2 shared run 可复算
- [x] G2 pooled / condition-matched / per-domain / per-condition 结果
- [x] zero-model 负对照说明
- [x] adapter / G2 测试
- [x] README / mapping / PROGRESS 更新
- [ ] 刘雨辰确认 Gate 2 表述与阈值
- [ ] 数字入 slides / 数字表 v1
- [ ] P3 / P4 / P5 继续
