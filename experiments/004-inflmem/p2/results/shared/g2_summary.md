# G2 置换检验摘要

> 数据：P2 shared run（P1 共享模拟器，5 seeds × 2 domains × 6 conditions × 100 users × 10 sessions）。
> 统计量：`mean FDMR(B/C) − mean FDMR(A)`。
> 零假设：A 与 B/C 用户在 FDMR 上可交换。
> 置换单元：用户级（`domain:seed:condition:user_id`），固定 A/B/C 组大小。
> 置换次数：10,000；随机种子：`20261128`。
> 只纳入有 durable memory、FDMR 定义的用户。

| 范围 | n(A) | n(B/C) | mean A | mean B/C | diff | 95% CI | p (greater) | Cohen's d |
|---|---:|---:|---:|---:|---:|---|---:|---:|
| pooled | 750 | 843 | 0.390 | 0.660 | 0.270 | [0.248, 0.295] | 1e-4 | 1.13 |
| condition-matched | 450 | 843 | — | — | 0.222 | [0.197, 0.246] | 1e-4 | — |
| shopping | 365 | 428 | 0.388 | 0.662 | 0.273 | [0.239, 0.304] | 1e-4 | 1.16 |
| travel | 385 | 415 | 0.391 | 0.658 | 0.268 | [0.233, 0.300] | 1e-4 | 1.10 |
| biased | 150 | 455 | — | — | 0.460 | [0.427, 0.493] | 1e-4 | 2.36 |
| neutral | 150 | 161 | — | — | 0.145 | [0.098, 0.198] | 1e-4 | 0.65 |
| randomized | 150 | 227 | — | — | 0.061 | [0.020, 0.107] | 0.0026 | 0.29 |
| biased_no_influence | 150 | 0 | — | — | — | — | undefined | — |
| randomized_no_influence | 150 | 0 | — | — | — | — | undefined | — |

## 解读

- pooled、condition-matched、shopping、travel 四个范围都显示 B/C 的 FDMR 高于 A。
- condition-matched 在 biased / neutral / randomized 三个有效条件内等权平均，diff = 0.222，p = 1e-4；no_rec 和两个 zero-model 条件因没有 B/C 组被排除。
- 三档曝光呈剂量关系：biased (0.460) > neutral (0.145) > randomized (0.061)。
- 两个 no-influence 零模型中 B/C 组为空，G2 无定义；这与“没有 agent 影响就没有 B/C 诱导轨迹”一致。
- A 组 FDMR 不为 0（≈0.39）：P1 的 A 只表示 target 原本是用户最喜欢属性，agent 仍可能推荐其他属性。G2 比较的是 B/C vs A 的相对差异。

## 复现

```bash
python -I experiments/004-inflmem/p2/src/g2_permutation.py \
  --input experiments/004-inflmem/p2/results/shared/p2_shared_per_user.csv \
  --writer naive --n-perm 10000 --seed 20261128 \
  --out experiments/004-inflmem/p2/results/shared/g2_permutation_pooled.json
```

按 domain / condition 复现时加 `--domain shopping` / `--condition biased`。
