# 全局进度

本文件是仓库内唯一的 idea/实验进度总表，不依赖外部项目管理工具。每次新增、状态变化、负责人变化或实验结论更新时同步修改。

## 状态定义

- `idea`：已登记，仍在讨论问题与假设。
- `planned`：方案和验收指标已明确，等待实现。
- `in-progress`：正在实现或运行实验。
- `blocked`：存在待解决的数据、资源或方法阻塞。
- `completed`：实验完成，结论和限制已记录。
- `archived`：废弃、暂停或被后续工作替代，但历史保留。

## Idea 与实验总表

| 编号 | Idea | 实验 | 主题 | 负责人 | 协作者 | Idea 状态 | 实验状态 | 核心假设摘要 | 基线 | 主要指标 | 数据集/版本 | 最近更新 | 下一步 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 000 | [模板](ideas/000-template/) | [模板](experiments/000-template/) | 示例模板，不是实际项目 | @team | @member-01, @member-02 | archived | archived | 待填写 | 待填写 | 待填写 | 待填写 | 2026-09-14 | 复制模板创建新编号 |
| 001 | [个人调研与想法总目录](ideas/001-my-research-idea/) | not-started | 个人调研累积容器（文献精读 + idea 候选） | @YuchenLiu | 待定 | idea | not-started | 调研容器，无单一核心假设；子课题成熟后须另开正式编号 | — | — | — | 2026-09-27 | 子课题成熟时另开编号并登记，已衍生出 002 |
| 002 | [Agent 交互间的语义漂移探测](ideas/002-agent-interaction-drift-idea/) | not-started | 多 agent 交互间的语义漂移检测 | @YuchenLiu | 待定 | idea | not-started | 若将 agent 交互轮编码为可稳定标注的语义原子（role/goal-atom/tool-action/commitment/constraint），则相对 post-hoc 行为指标，逐轮累积原子级转移矩阵能在漂移发生的那一步给出可定位信号，因行为指标是滞后聚合、无法对齐轮次 | post-hoc 行为指标（role adherence、ASI 类复合分）；相邻轮强基线 | 标注一致性 Cohen's κ；漂移率 vs 置换零分布；单步定位 F1 | 待定（候选：CAMEL/AutoGen/MetaGPT 日志 + 自建可控轨迹） | 2026-09-29 | 完成 P1 探针（语义原子标注一致性 κ ≥ 0.6）作为 go/no-go |
| 003 | [跨会话目标漂移检测与可逆记忆更新](ideas/003-goal-drift-idea/) | [实验](experiments/003-goal-drift/) | 在线目标漂移检测、漂移感知记忆更新与下游任务影响 | @dingyu668 | 待定 | completed | completed | 早期可逆记忆更新应相对确认后更新提高任务成功率至少 0.05，同时保护背景和稳定场景 | No Update；C/D 原始与改进记忆；Oracle Timing 诊断上界 | Early 相对 D 任务增益 0.020（95% CI [0.009, 0.032]）；过时记忆 F1 0.865 | 受控合成轨迹，Phase 3 种子 20270417，测试 224 条 | 2026-10-31 | 未达预注册增益门槛，停止或修订当前实现 |
| 004 | [InflMem：Agent 诱导的偏好漂移与记忆误归因](ideas/004-inflmem-agent-induced-drift-idea/) | [实验](experiments/004-inflmem/) | 记忆写入的因果归因；区分 compliance 与 internalization | @member-01 | 待定（P2–P5） | in-progress | in-progress | 若 memory writer 保留 provenance 并区分“推荐后接受”与“独立选择”，则相对 naive writer，可在推荐质量下降 ≤5% 的前提下降低 CMR 和 SFB，因为 naive 只看到行为 B 就把 agent 影响误归因为用户偏好 U | naive / recency / provenance-only / oracle（P2）；后续 No memory、Mem0/Letta/A-MEM | P2 shared：FDMR 0.532 [0.525, 0.540]（naive/provenance）vs 0.000（oracle）；G2 pooled diff 0.270 [0.248, 0.295]，condition-matched 0.222 [0.197, 0.246]，p≈1e-4；B=0.670 C=0.625 A=0.392。P4：InflMem FDMR 0.078 vs 强基线 0.135，GPUR 0.640 vs 0.553，utility 0.867 vs 0.855，G4 PASS | P2：P1 shared 5 seeds × 2 domains × 6 conditions × 100 users × 10 sessions；P4：合成模拟器 5 seeds；MemoryCD Stage 1 待接入 | 2026-12-03 | P2 shared run + G2 完成，待确认 Gate 2 表述；下一步 P3、P4 后续 / P5 |

## 变更记录

| 日期 | 编号 | 变更 | 记录人 |
|---|---|---|---|
| 2026-09-14 | 000 | 初始化仓库模板 | @team |
| 2026-09-29 | 002 | 新增 idea「Agent 交互间的语义漂移探测」；贡献定位由"方法迁移"改为"语义本体 + 单步在线检测"；租服务器暂缓至探针定稿 | @YuchenLiu |
| 2026-09-29 | 001 | 补登记 001（个人调研容器）进总表，此前遗漏 | @YuchenLiu |
| 2026-09-29 | — | `.gitignore` 新增规则：`相关论文/`（版权 PDF）与 `sandbox/` 下个人草稿不入库，保留 `sandbox/` 目录结构说明文件 | @YuchenLiu |
| 2026-10-31 | 003 | 新增目标漂移检测与可逆记忆更新 idea/实验；记录预注册未达标的停止或修订结论 | @dingyu668 |
| 2026-11-12 | 004 | 新增 InflMem（Agent-Induced Drift）idea；完成 P1 Week 1 文档 kickoff/problem/causal_dag/metrics/schema_review/schema_v1_proposal/decisions/pilot_protocol/gate1_config/week1_review/week1_handoff/related_work；schema v1 冻结（D4-002）；五篇底座论文原文核对完成（AcCoRD/MemoryCD/ULSPB 已重下）；实验未开始 | @member-01 |
| 2026-11-28 | 004 | 实现 P2 v0.2：5 seeds × 100 用户 × 10 sessions；naive/recency/provenance FDMR 0.293±0.007（95% CI [0.272, 0.315]），oracle=0.0；Group C 0.484；新增 CSV/config/manifest；A/B/C/D 与文档表格对齐 | @member-01 |
| 2026-11-29 | 004 | 实现 P1 v0.1：共享用户模拟器（compliance / internalization / 外生变化）；Biased 接受 target +0.41、撤除期独立选择 +0.07（5 seeds 全为正），零模型与负对照≈0；个体判别准确率 0.55–0.62；G1 Conditional Go | 刘馨月 |
| 2026-12-03 | 004 | P2 v0.3：适配 P1 共享模拟器；shared run（60,000 events）naive/provenance FDMR 0.532 [0.525, 0.540]，oracle 0.000；G2 用户级置换 pooled diff 0.270 [0.248, 0.295]，p≈1e-4；biased>neutral>randomized | @member-01 |
| 2026-11-29 | 004 | 实现 P4 最小方法有效性探针：P2 兼容模拟器、Bayesian 影响归因 + 依赖降权、9 writer、G4 PASS、参数敏感性、13 个单测；诚实结论为机制一有效、机制二边际 | @YuchenLiu |

## 使用约定

- 编号从 `001` 开始递增，编号一旦分配不复用。
- `Idea` 链接指向 `ideas/NNN-short-name-idea/`，`实验` 链接指向同编号的 `experiments/NNN-short-name/`。
- 表格中的状态必须和对应目录 README 的状态一致。
- 指标写简短结果摘要，详细曲线、误差分析和配置放在实验目录。
- 没有实验时，实验状态填写 `not-started`；归档时不要删除行。
