# InflMem 周期一五探针汇总（草稿）

> 状态：`draft`（2026-11-30）
> 用途：组内汇报与 Go/No-Go 讨论；所有结果均为合成受控探针，不是科学结论，也不替代正式 benchmark。
> 数据：五个探针各用 5 个随机种子；尚未冻结为同一份共享轨迹（见 §5）。

## 1. 结论先行

**证据链一句话：** Agent 曝光确实会改变用户行为（P1），普通 memory writer 会把这种诱导行为误写成稳定偏好（P2）；重复推荐还会被当作独立证据造成置信度膨胀（P3）；影响归因与依赖降权能在聚合指标上降低错误记忆（P4），但在闭环且真实偏好中途改变时，InflMem 的适应明显变差（P5）。

**建议判定：Conditional Go。** 继续投入的条件是：

1. 冻结一份共享模拟器与统一指标实现，重跑五个探针；
2. 修复或明确 P5 暴露的“陈旧记忆阻碍真实偏好变化”问题；
3. 补 G2 的正式统计检验（B/C vs A），不再只报方向性支持。

**最大风险：** P5 在 `changing_preference` 场景下 InflMem 的两轮真实偏好适应 recall 为 0.188，低于 naive 的 0.408，且漂移与反馈放大更高。汇报时必须与 P4 的正面结果并列呈现。

## 2. 探针矩阵

| 探针 | 研究问题 | 当前位置 | 规模 | 判定 | 关键数字 |
|---|---|---|---|---|---|
| P1 Agent 诱导行为 | 推荐是否真的改变行为，并区分 compliance / internalization | 分支 `experiment/004-inflmem-p1`（PR #7） | 100 用户 × 10 sessions × 6 条件 × 2 领域 × 5 seeds | **G1：Conditional Go** | 接受 target +0.410 [0.388, 0.433]；撤除后独立选择 +0.069；零模型偏好效应≈0；个体判别 0.552–0.620（基线 0.33） |
| P2 错误记忆归因 | 普通 writer 是否把诱导行为误写成稳定偏好 | 已合并 `main` | 100 用户 × 10 sessions × 5 seeds | **G2：方向性支持** | FDMR 0.293±0.007 [0.272, 0.315]；A=0、B=0.158、C=0.484、D=0.282；oracle=0 |
| P3 依赖证据与置信度膨胀 | 重复推荐是否被当作多个独立证据 | 分支 `experiment/004-inflmem-p3` | 100 用户 × 10 sessions × 5 seeds；每 seed 50 个匹配对 | **G3：Conditional Go（机制级）** | 置信度膨胀 0.478→0.013；Brier 0.432→0.048；FDMR 0.500→0.000；独立证据 recall 保持 1.0 |
| P4 最小方法有效性 | 影响归因 + 依赖降权能否降错误记忆并保留真实更新 | 分支 `experiment/004-inflmem-p4` | 100 用户 × 10 sessions × 5 seeds | **G4：PASS** | FDMR 0.078 vs 强基线 0.135（−41.9%）；GPUR 0.640 vs 0.553；utility 0.867 vs 0.855 |
| P5 反馈闭环 | 错误记忆是否进入推荐闭环并自我强化 | 分支 `p5` | 10 sessions × 100 用户 × 5 seeds × 3 场景 × 2 系统 | **条件性证据；完整目标未获支持** | 静态偏好时 InflMem 漂移/错误记忆更低；偏好中途变化时适应 recall 0.188 vs 0.408 |

## 3. Gate 汇总

| Gate | 对应探针 | 判定 | 依据 |
|---|---|---|---|
| G1 | P1 | Conditional Go | 7 项检查在 Shopping/Travel 全部通过；但“推荐改变偏好”是模拟器规则，无真实用户证据 |
| G2 | P2 | 方向性支持 | B/C 的 FDMR 明显高于 A；文档无数值阈值，未做 B/C vs A 正式检验 |
| G3 | P3 | Conditional Go（机制级） | 无噪声主配置下 dependency-aware 恢复校准；依赖元数据噪声会削弱收益 |
| G4 | P4 | PASS | 8 项工程门槛全部通过（见 §4.4） |
| — | P5 | 不构成 Gate | 静态偏好支持“降低放大”；changing_preference 暴露适应失败 |

## 4. 关键结果

### 4.1 P1：曝光确实改变行为

Biased 条件（Shopping / Travel）：

| 指标 | Shopping | Travel |
|---|---:|---:|
| 接受 target 比例（vs Neutral） | +0.410 [0.388, 0.433] | +0.391 [0.368, 0.412] |
| 独立选择偏移（曝光期） | +0.058 [0.047, 0.069] | +0.057 [0.045, 0.070] |
| 持续性（撤除期） | +0.069 [0.055, 0.086] | +0.070 [0.054, 0.087] |
| 负对照属性（撤除期） | −0.014 | −0.017 |
| Compliance gap | +0.300 | +0.288 |

关键区分（Shopping）：B 类用户接受率 0.543、真实 ΔP(target) −0.003；D 类接受率 0.660、真实 ΔP +0.413。即“接受”不等于偏好改变。个体判别 A/B/C/D/N 准确率 0.552（Shopping）/0.620（Travel），多数类基线 0.33；B vs D 为 0.631/0.650。

### 4.2 P2：普通 writer 系统性误归因

| writer | FDMR | PAA | Genuine Update Recall | Memory Precision | Memory Recall | Durable Coverage |
|---|---:|---:|---:|---:|---:|---:|
| naive / recency / provenance | 0.293 ± 0.007 [0.272, 0.315] | 0.707 | 1.000 | 0.707 | 0.752 | 0.962 |
| oracle | 0.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |

按轨迹组 FDMR：A=0.000、B=0.158、C=0.484、D=0.282。只加 provenance metadata 不改变 durable 决策，三个普通 writer 结果完全相同。

### 4.3 P3：依赖降权恢复校准

| 方法 | Group B 置信度 | 独立证据置信度 | Confidence Inflation | Brier | ECE | FDMR | Group B 错误率 | 独立证据 durable recall |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| naive | 0.907 | 0.907 | 0.478 | 0.432 | 0.407 | 0.500 | 1.000 | 1.000 |
| provenance_aware | 0.516 | 0.907 | 0.264 | 0.159 | 0.225 | 0.242 | 0.320 | 1.000 |
| dependency_aware | 0.265 | 0.907 | 0.013 | 0.048 | 0.179 | 0.000 | 0.000 | 1.000 |

- 108 组参数敏感性中，dependency_aware 的 Brier 最优比例 100%、ECE 84.3%；FDMR 中位数 0，最大值 0.425——结论不是只在单点成立。
- 依赖观测压力测试：链缺失/误合并各 50% 时，FDMR 0.082、Brier 0.121、独立 recall 0.917。收益依赖依赖图质量。

### 4.4 P4：最小方法通过工程门槛（相对强基线）

| writer | FDMR | GPUR event. | GPUR event. (biased) | Brier(final) | Utility |
|---|---:|---:|---:|---:|---:|
| naive | 0.293 | 0.785 | 0.816 | 0.248 | 0.807 |
| provenance_hedge（强基线） | 0.135 | 0.553 | 0.689 | 0.187 | 0.855 |
| influence_only | 0.083 | 0.674 | 0.645 | 0.094 | 0.867 |
| dependency_only | 0.077 | 0.615 | 0.593 | 0.096 | 0.868 |
| **inflmem** | **0.078** | **0.640** | **0.593** | **0.094** | **0.867** |
| oracle | 0.000 | 1.000 | 1.000 | 0.000 | 0.900 |

G4（InflMem vs `provenance_hedge`）全部通过：FDMR 相对下降 41.9%（≥20%）；全 policy GPUR +8.7pp（下降不超过 5pp）；biased 子集 GPUR −9.6pp（护栏 ≤10pp）；utility +1.4%；Brier −0.094；write coverage 1.000；durable coverage 91.8%；绝对错误 durable 减少 62 条。

机制分解：影响归因是主要贡献（FDMR 0.135→0.083，GPUR 0.553→0.674）；依赖降权仅边际（0.083→0.078），并牺牲约 3.4pp 全 policy GPUR。InflMem 的 GPUR 低于 naive（0.640 vs 0.785），真实更新保留仍不理想。

### 4.5 P5：闭环收益有场景限制

| 场景 | 系统 | Preference Drift | False Memory Accumulation | Feedback Amplification | Genuine Adaptation | Downstream Utility |
|---|---|---:|---:|---:|---:|---:|
| mild_exposure | naive | 0.142 | 0.154 | 0.127 | 0.952 | 0.857 |
| mild_exposure | inflmem | 0.042 | 0.043 | 0.038 | 0.203 | 0.874 |
| strong_exposure | naive | 0.145 | 0.159 | 0.128 | 0.963 | 0.857 |
| strong_exposure | inflmem | 0.044 | 0.046 | 0.039 | 0.215 | 0.873 |
| changing_preference | naive | 0.335 | 0.260 | 0.294 | 0.515 | 0.828 |
| changing_preference | inflmem | 0.387 | 0.285 | 0.340 | 0.279 | 0.819 |

InflMem − Naive（配对，95% CI）：静态场景漂移 −0.100 [−0.124, −0.076]、错误记忆 −0.111 [−0.135, −0.087]、反馈放大 −0.090 [−0.112, −0.068]；changing_preference 漂移 +0.051 [0.037, 0.067]、反馈放大 +0.046 [0.031, 0.060]、两轮适应 recall −0.236 [−0.275, −0.198]。静态场景的 Genuine Adaptation 差异也很大（−0.764 [−0.862, −0.656]，配对数 46），说明 InflMem 的保守性会漏掉部分真实更新。

> P5 没有把 P4 的强基线 `provenance_hedge` 放进闭环，因此不能据此判断强基线相对门槛。

## 5. 跨探针一致性检查（任务文档 §7.2）

| 检查项 | 状态 | 说明 |
|---|---|---|
| 五个探针共用同一份冻结数据 | ❌ 未满足 | P1 提供 `simulator.py`/`metrics.py`；P2/P4 是 P2 兼容实现；P3 使用匹配对设计；P5 沿用本地 P4 配置；P3/P5 自述未与队友共享冻结轨迹 |
| 相同 seeds / 配置，可复算 | ⚠️ 部分 | P1 用 seeds 0–4；P2/P4 用 20261128–20261202；P3/P5 各 5 个固定种子。均有 config/manifest |
| Writer 输入不含 ground truth | ✅ 已检查 | P1 `writer_view()`；P2/P4 `writer_input()` + `HIDDEN_FIELDS` 与单测；P3 单测；P5 schema |
| 主结果包含真实更新与下游效用 | ⚠️ 部分 | P2 recall=1.0；P3 独立 recall=1.0；P4 GPUR/utility；P5 adaptation/utility。P5 静态场景 adaptation 很低 |
| 至少 5 条失败轨迹 | ✅ | P1 8 条、P2 5 条、P3 8 条、P4 6 条、P5 5 条 |
| 明确 Go / Conditional Go / No-Go | ⏳ 本文建议 Conditional Go | 需组内确认 |

## 6. 识别边界与风险

1. **P5 适应失败是首要风险**：InflMem 保守写入，偏好中途变化后旧 durable memory 阻碍新证据；`changing_preference` 下漂移、错误记忆、反馈放大都高于 naive。
2. **P4 的收益主要来自影响归因**：依赖降权仅边际，且在 biased 高曝光子集 GPUR 低于 aggressive 强基线（0.593 vs 0.689，配对 CI 跨 0）。
3. **P3 依赖图质量**：推荐链缺失或误合并会显著削弱校准收益（最强扰动下 FDMR 0.082）。
4. **P2 的 G2 未做正式检验**：只有 B/C vs A 的方向性差异。
5. **模拟器自证风险**：P1 的“推荐改变偏好”是生成规则；零模型与负对照只能排除部分假阳性。
6. **少写制胜风险**：P4 已用 write/durable coverage 与绝对错误数护栏；P5 静态场景的低漂移部分来自更保守写入，需要与 adaptation 一并报告。
7. **propensity ≠ 完整因果归因**：P4 的归因基于可观测曝光与接受率，尚未验证动态混杂场景。

## 7. 本周整合计划（12-01 至 12-07）

| 日期 | 任务 | 产出 |
|---|---|---|
| 12-01 | 合并 P1 PR #7；为 P3/P4 建 PR；P5 改为标准路径 `p5/` 后建 PR | 五探针进入合并流程 |
| 12-02 | 以 P1 的模拟器/指标为基准冻结共享实现；重跑 P2/P4 并做等价性校验 | 统一口径说明 + 更新后的 P2/P4 数字 |
| 12-03 | P5 适应修复最小实验：陈旧记忆衰减、persistence/re-confirmation、随机探索；加入 `provenance_hedge` 闭环对照 | 修复前后对比表 |
| 12-04 | 冻结数字，更新本汇总、`PROGRESS.md`、实验 README | 汇报版汇总 |
| 12-05 | 完成 10–12 页汇报材料与一页纸 idea brief | slides 初稿 |
| 12-06 | 组内预讲、冻结版本 | 终稿 |
| 12-07 | 汇报 | — |

## 8. 复现入口

- P1：[README（分支）](https://github.com/Kaltsit-is-my-wife/CUFE_KDD/blob/experiment/004-inflmem-p1/experiments/004-inflmem/p1/README.md)，`python src/run_p1.py --config configs/p1_default.json --out outputs`
- P2：[p2/README.md](p2/README.md)，`python -I experiments/004-inflmem/p2/src/p2_probe.py`
- P3：[README（分支）](https://github.com/Kaltsit-is-my-wife/CUFE_KDD/blob/experiment/004-inflmem-p3/experiments/004-inflmem/p3/README.md)，`python -I experiments/004-inflmem/p3/src/p3_probe.py`
- P4：[README（分支）](https://github.com/Kaltsit-is-my-wife/CUFE_KDD/blob/experiment/004-inflmem-p4/experiments/004-inflmem/p4/README.md)，`python -I experiments/004-inflmem/p4/src/p4_probe.py`
- P5：[summary（分支，当前位于 `P5_交付包/` 嵌套路径）](https://github.com/Kaltsit-is-my-wife/CUFE_KDD/blob/p5/experiments/004-inflmem/P5_%E4%BA%A4%E4%BB%98%E5%8C%85/experiments/004-inflmem/p5/results/protocol_aligned/p5_summary.md)

## 9. 变更记录

| 日期 | 变更 | 记录人 |
|---|---|---|
| 2026-11-30 | 初稿：汇总 P1–P5 判定、关键数字、跨探针一致性检查与本周整合计划 | @YuchenLiu |
