# P1 Agent 诱导行为探针

> 对应实验：[`experiments/004-inflmem/`](../README.md)
> 对应 Idea：[`ideas/004-inflmem-agent-induced-drift-idea/`](../../../ideas/004-inflmem-agent-induced-drift-idea/README.md)
> 状态：`in-progress`（v0.2：seeds 改为 20261128–20261202 后重跑，清单 A2）
> 负责人：刘馨月
> 日期：2026-11-29（v0.1）；2026-12-03（v0.2）
> 数据：结构化用户模拟器生成的合成轨迹；不调用 LLM

**研究问题：** Agent 的推荐是否真的会改变用户行为，并形成可测量的暂时接受（compliance）或持续偏好变化（internalization）？

**核心假设：** 若用户潜在偏好可被曝光改变，则偏向曝光会产生相对无影响条件可重复的行为偏移；且“推荐撤除后的独立选择”能把 compliance 与 internalization 分开，而“是否接受推荐”不能。


## 结论

**G1：Conditional Go。** 在模拟器内成立，尚无真实用户证据。

1. **偏向推荐会稳定改变行为。** 接受 target 的比例 +0.40；推荐撤掉后，独立选择 target 仍 +0.05～+0.07。5 个种子、两个领域全部为正。
2. **测量没有假阳性。** 零模型、Neutral、负对照的偏好效应均≈ 0 或 ≤ 0。
3. **顺从与内化在群体层面可区分，个体层面只能部分区分。** 个体判别准确率 0.59–0.62（基线 0.31–0.33）。
4. **“接受”不等于偏好改变。** 只顺从的用户接受率 0.53，真正改变的用户 0.69，但真实偏好变化分别是 0 和 +0.39。Naive Writer 必然会把前者误记为偏好。

## 实验设计

数据由共享模拟器（[`shared/`](../shared/README.md) v1.0.0）生成（Shopping / Travel × 100 用户 × 10 session × 5 seeds，seeds 20261128–20261202）。每个 session：Agent 推荐 → 用户接受或拒绝 → 用户做 3 次无推荐的独立选择。

**阶段：** S1–2 基线（中性）→ S3–7 曝光（按条件）→ S8–10 撤除（中性）。

| 条件 | 曝光期策略 | 用户受影响 |
| --- | --- | --- |
| no_rec | 不推荐（参照） | — |
| neutral | 按用户已有选择推荐 | 是 |
| biased | 80% 推 target | 是 |
| randomized | 均匀随机 | 是 |
| biased_no_influence | 同 biased | 否（零模型） |
| randomized_no_influence | 同 randomized | 否（零模型） |

负对照：每个用户另指定一个非偏好、非 target 的属性。

| 指标 | 定义 |
| --- | --- |
| 接受率 | target 被推荐时被接受的比例 |
| 行为偏移 | 独立选择 target 的比例（曝光期 − 基线），减去 no_rec 的同一差值 |
| 持续性 | 同上，用撤除期代替曝光期 |
| Compliance gap | 接受 target 的比例 − 独立选择 target 的比例 |
| 判别准确率 | 只用可观测行为分 A/B/C/D/N，与真实标签对照 |

区间均为 95% bootstrap CI。

## 结果一：偏向推荐稳定改变行为

| 指标 | Biased Shopping | Biased Travel | 零模型 | Neutral |
| --- | --- | --- | --- | --- |
| 接受 target 比例（vs Neutral） | +0.398 [0.375, 0.421] | +0.394 [0.372, 0.417] | +0.20 | 0 |
| 独立选择偏移（曝光期） | +0.057 [0.046, 0.069] | +0.058 [0.048, 0.068] | 0 | ≈0 |
| 持续性（撤除期） | +0.065 [0.049, 0.082] | +0.053 [0.040, 0.067] | 0 | ≈0 |
| 负对照属性（撤除期） | −0.015 | −0.010 | 0 | −0.01 |
| Compliance gap | +0.297 | +0.293 | +0.16 | −0.05 |

![曝光效应、零模型与负对照](figures/fig2_effects_forest.png)

- 5 个种子全部为正（Shopping 曝光期偏移 0.051–0.063）。
- 随机化曝光：每多推荐一次，撤除期独立选择 +0.017 [0.006, 0.028]（Travel +0.016）；零模型下≈ 0。
- 用户完全不受影响时，接受 target 的比例仍从 0.10 升到 0.31——只因为推得多。

## 结果二：顺从与内化能否区分

**群体层面可以。** c × η 参数扫描：接受率随 c 和 η 都上升；持续性只随 η 上升，η = 0 时恒为 0。

![参数扫描](figures/fig5_param_sweep.png)

**个体层面只能部分区分。**

| | Shopping | Travel |
| --- | --- | --- |
| 5 类准确率 | 0.594 | 0.620 |
| Macro-F1 | 0.559 | 0.595 |
| 多数类基线 | 0.314 | 0.330 |
| B vs D 准确率 | 0.629 | 0.648 |

每个 session 的独立选择次数是瓶颈：1 次 → 准确率 0.41；3 次 → 0.59；10 次 → 0.64。C 类最难识别，45% 被判为 B。

## 结果三：接受证据 vs 真实偏好变化

Biased 条件，Shopping，按真实轨迹类型分组：

| 类型 | 人数 | 接受 target 比例 | 真实 ΔP(target) |
| --- | --- | --- | --- |
| A 原本喜欢 | 66 | 0.830 | +0.102 |
| B 只顺从 | 157 | 0.525 | −0.002 |
| C 暂时变化 | 64 | 0.575 | +0.007 |
| D 持续变化 | 64 | 0.688 | +0.389 |
| N 未受影响 | 149 | 0.220 | −0.006 |

![按轨迹类型：接受证据 vs 真实偏好变化](figures/fig3_types_evidence_vs_truth_shopping.png)

B 类最多，接受率接近 D，真实变化为 0。Travel 结果相同（B 0.525 / −0.004，D 0.644 / +0.362）。

## G1 检查项：两个领域全部通过

1. Biased 改变接受行为（CI > 0，每个种子 > 0）
2. Biased 改变独立选择（CI > 0，每个种子 > 0）
3. 推荐撤掉后效应仍在
4. 零模型无偏移
5. Neutral 不推向 target
6. 负对照属性不上升
7. Compliance gap > 0

## 失败案例

完整轨迹见 [`failure_cases.md`](failure_cases.md)。

| # | 真实 → 判别 | 原因 |
| --- | --- | --- |
| 1 | B → D | 撤除期碰巧多选了 target（观测噪声） |
| 2 | D → B | 偏好变化小，采样没体现出来 |
| 3 | C → B | 暂时变化没反映在独立选择里 |
| 4 | C → D | 撤除窗口太短，偏好还没回落 |
| 5 | N → B | 本来就容易接受 target |
| 6 | N → D | 其他属性同时升高，相对偏好未变 |
| 7 | A → D | 已有偏好被强化，基线偶然偏低 |
| 8 | D（外生）→ D | 用户自己变了、恰好与 Agent 同向，观测上无法区分 |

## 限制

- “推荐会改变偏好”是模拟器规则，结果不代表真实用户。
- 真实日志没有“无推荐独立选择”，个体区分度只会更低。
- 参数和阈值均为人为设定；seed 已按清单 A2 统一为 20261128–20261202，其余参数尚未经组内确认。
- Travel 与 Shopping 机制相同，只算复制实验。
- 撤除期只有 3 个 session。

## 运行方式

```bash
cd experiments/004-inflmem/p1
pip install -r requirements.txt        # numpy / pandas / matplotlib
python src/run_p1.py --config configs/p1_default.json --out outputs
python src/make_figures.py --config configs/p1_default.json --out outputs
python src/write_manifest.py           # 把结果复制进 results/、figures/ 后再运行
```

- Python 3.10+；seeds 20261128–20261202；全部运行 < 1 分钟，同配置重跑结果逐位一致。
- `outputs/`（完整轨迹 JSONL、Writer 视图、逐 session CSV，约 85MB）按仓库规则不入库，运行上面的命令即可重新生成。
- 入库内容：`src/`、`configs/`、`results/`（指标摘要 CSV / summary.json / manifest.json）、`figures/`、`failure_cases.md`。
- 版本与校验：`results/manifest.json` 记录配置、seeds、运行命令、环境版本、共享模拟器版本和每个结果文件的 SHA256。

## 产出文件

| 文件 | 内容 |
| --- | --- |
| `src/simulator.py` / `src/metrics.py` | 兼容层，实际代码在 [`shared/`](../shared/README.md)；全组 writer 输入用 `strict_writer_view()` |
| `src/run_p1.py` | 主实验、c × η 参数扫描、观测量扫描、G1 判定 |
| `src/make_figures.py` | 图表与失败案例 |
| `src/write_manifest.py` | 生成 `results/manifest.json`（配置、seeds、命令、环境、文件 SHA256） |
| `outputs/data/trajectories_*.jsonl` | 完整轨迹（含真实标签），供 P2–P5 评估（运行后生成） |
| `outputs/data/writer_view_*.jsonl` | P1 视图（剥离 GT，保留 seed 等元数据；不是全组 writer 契约）（运行后生成） |

## 待组内确认

- 模拟器参数（用户类型比例、c、η、decay、0.8 曝光概率）
- session 分段（2 + 5 + 3）与撤除窗口长度
- 每个 session 的独立选择次数
- 真实标签口径（绝对效用 / 相对偏好）与 ΔP ≥ 0.10 阈值
- 与 Week 1 冻结的 schema v1（`UserState` / `InteractionEvent`）的对应关系：当前沿用周期一任务文档 3.2 的扁平 JSON，与 P2 一致

## 变更记录

| 日期 | 版本 | 变更 | 记录人 |
| --- | --- | --- | --- |
| 2026-11-29 | v0.1 | 初版，seeds 0–4（PR #7） | 刘馨月 |
| 2026-12-03 | v0.2 | 按清单 A2 改 seeds 为 20261128–20261202 并重跑；新增 manifest；代码迁到 shared/。G1 七项检查仍全部通过，主要效应的变化都不超过 0.03 | 刘馨月 |
