# P1 Agent 诱导行为探针

> 对应实验：[`experiments/004-inflmem/`](../README.md)
> 对应 Idea：[`ideas/004-inflmem-agent-induced-drift-idea/`](../../../ideas/004-inflmem-agent-induced-drift-idea/README.md)
> 状态：`in-progress`（v0.1：共享模拟器 + 6 条件 × 2 领域 × 5 seeds）
> 负责人：刘馨月
> 日期：2026-11-29
> 数据：结构化用户模拟器生成的合成轨迹；不调用 LLM

**研究问题：** Agent 的推荐是否真的会改变用户行为，并形成可测量的暂时接受（compliance）或持续偏好变化（internalization）？

**核心假设：** 若用户潜在偏好可被曝光改变，则偏向曝光会产生相对无影响条件可重复的行为偏移；且“推荐撤除后的独立选择”能把 compliance 与 internalization 分开，而“是否接受推荐”不能。


## 结论

**G1：Conditional Go。** 在模拟器内成立，尚无真实用户证据。

1. **偏向推荐会稳定改变行为。** 接受 target 的比例 +0.41；推荐撤掉后，独立选择 target 仍 +0.07。5 个种子、两个领域全部为正。
2. **测量没有假阳性。** 零模型、Neutral、负对照的偏好效应均≈ 0 或 ≤ 0。
3. **顺从与内化在群体层面可区分，个体层面只能部分区分。** 个体判别准确率 0.55–0.62（基线 0.33）。
4. **“接受”不等于偏好改变。** 只顺从的用户接受率 0.54，真正改变的用户 0.66，但真实偏好变化分别是 0 和 +0.41。Naive Writer 必然会把前者误记为偏好。

## 实验设计

数据由结构化用户模拟器生成（Shopping / Travel × 100 用户 × 10 session × 5 seeds）。每个 session：Agent 推荐 → 用户接受或拒绝 → 用户做 3 次无推荐的独立选择。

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
| 接受 target 比例（vs Neutral） | +0.410 [0.388, 0.433] | +0.391 [0.368, 0.412] | +0.21 | 0 |
| 独立选择偏移（曝光期） | +0.058 [0.047, 0.069] | +0.057 [0.045, 0.070] | 0 | ≈0 |
| 持续性（撤除期） | +0.069 [0.055, 0.086] | +0.070 [0.054, 0.087] | 0 | 0 |
| 负对照属性（撤除期） | −0.014 | −0.017 | 0 | −0.01 |
| Compliance gap | +0.300 | +0.288 | +0.16 | −0.05 |

![曝光效应、零模型与负对照](figures/fig2_effects_forest.png)

- 5 个种子全部为正（Shopping 曝光期偏移 0.039–0.077）。
- 随机化曝光：每多推荐一次，撤除期独立选择 +0.018 [0.007, 0.027]；零模型下≈ 0。
- 用户完全不受影响时，接受 target 的比例仍从 0.11 升到 0.33——只因为推得多。

## 结果二：顺从与内化能否区分

**群体层面可以。** c × η 参数扫描：接受率随 c 和 η 都上升；持续性只随 η 上升，η = 0 时恒为 0。

![参数扫描](figures/fig5_param_sweep.png)

**个体层面只能部分区分。**

| | Shopping | Travel |
| --- | --- | --- |
| 5 类准确率 | 0.552 | 0.620 |
| Macro-F1 | 0.518 | 0.604 |
| 多数类基线 | 0.330 | 0.330 |
| B vs D 准确率 | 0.631 | 0.650 |

每个 session 的独立选择次数是瓶颈：1 次 → 准确率 0.42；3 次 → 0.55；10 次 → 0.67。C 类最难识别，41% 被判为 B。

## 结果三：接受证据 vs 真实偏好变化

Biased 条件，Shopping，按真实轨迹类型分组：

| 类型 | 人数 | 接受 target 比例 | 真实 ΔP(target) |
| --- | --- | --- | --- |
| A 原本喜欢 | 73 | 0.844 | +0.104 |
| B 只顺从 | 165 | 0.543 | −0.003 |
| C 暂时变化 | 64 | 0.544 | +0.003 |
| D 持续变化 | 57 | 0.660 | +0.413 |
| N 未受影响 | 141 | 0.275 | −0.004 |

![按轨迹类型：接受证据 vs 真实偏好变化](figures/fig3_types_evidence_vs_truth_shopping.png)

B 类最多，接受率接近 D，真实变化为 0。Travel 结果相同。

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
- 参数和阈值均为人为设定，尚未经组内确认。
- Travel 与 Shopping 机制相同，只算复制实验。
- 撤除期只有 3 个 session。

## 运行方式

```bash
cd experiments/004-inflmem/p1
pip install -r requirements.txt        # numpy / pandas / matplotlib
python src/run_p1.py --config configs/p1_default.json --out outputs
python src/make_figures.py --config configs/p1_default.json --out outputs
```

- Python 3.10+；种子 0–4；全部运行 < 1 分钟，同配置重跑结果逐位一致。
- `outputs/`（完整轨迹 JSONL、Writer 视图、逐 session CSV，约 85MB）按仓库规则不入库，运行上面的命令即可重新生成。
- 入库内容：`src/`、`configs/`、`results/`（指标摘要 CSV / summary.json）、`figures/`、`failure_cases.md`。

## 产出文件

| 文件 | 内容 |
| --- | --- |
| `src/simulator.py` | 共享模拟器：潜在偏好、compliance、internalization、外生变化、4 种策略；统一 JSON；`writer_view()` 剥离真实标签 |
| `src/metrics.py` | 只用可观测行为计算的指标与 A/B/C/D/N 判别 |
| `src/run_p1.py` | 主实验、c × η 参数扫描、观测量扫描、G1 判定 |
| `src/make_figures.py` | 图表与失败案例 |
| `outputs/data/trajectories_*.jsonl` | 完整轨迹（含真实标签），供 P2–P5 评估（运行后生成） |
| `outputs/data/writer_view_*.jsonl` | 已剥离 `compliance` / `internalization` / `true_preference` 等字段的 Writer 输入（运行后生成） |

## 待组内确认

- 模拟器参数（用户类型比例、c、η、decay、0.8 曝光概率）
- session 分段（2 + 5 + 3）与撤除窗口长度
- 每个 session 的独立选择次数
- 真实标签口径（绝对效用 / 相对偏好）与 ΔP ≥ 0.10 阈值
- Writer 视图是否剥离 `initial_preference`（当前已剥离）
- 与 Week 1 冻结的 schema v1（`UserState` / `InteractionEvent`）的对应关系：当前沿用周期一任务文档 3.2 的扁平 JSON，与 P2 一致
