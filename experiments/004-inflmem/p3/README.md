# P3 依赖证据与置信度膨胀探针

> 负责人：丁宇（P3）
>
> 状态：**独立机制实验完成；P3 standalone Conditional Go**
>
> 范围：受控合成机制探针，不是论文 benchmark，不代表真实用户效应，也不是团队级最终 Gate

## 先看什么

| 内容 | 文件 |
|---|---|
| 实验结果、指标、稳健性与失败案例 | [`results/p3_summary.md`](results/p3_summary.md) |
| 结果文件导航 | [`results/README.md`](results/README.md) |
| 依赖链、跨 Session 合并与噪声注入 | [`dependency_chain.md`](dependency_chain.md) |
| 与共享 schema/生成器的复用判定 | [`shared_schema_alignment.md`](shared_schema_alignment.md) |
| 周期二复验和差异说明 | [`results/p3_cycle2_difference_note.md`](results/p3_cycle2_difference_note.md) |
| 可复现配置 | [`configs/p3_config.json`](configs/p3_config.json) |

## 结论

P3 回答的问题是：

> 同一 Agent 推荐链产生的多次接受，是否会被错误当成多个独立证据，导致长期记忆置信度膨胀；依赖感知更新能否降低这种错误，同时保留真正独立选择的证据？

主配置使用 5 个固定种子，每个种子 100 名用户、10 个 Session、50 个匹配对。每对轨迹具有相同目标值和接受次数，只改变证据是否来自同一推荐链。

| 方法 | Group B 置信度 | 独立置信度 | Inflation | Brier | ECE | FDMR | 独立 recall |
|---|---:|---:|---:|---:|---:|---:|---:|
| Naive | 0.907 | 0.907 | 0.478 | 0.432 | 0.407 | 0.500 | 1.000 |
| Provenance-aware | 0.516 | 0.907 | 0.264 | 0.159 | 0.225 | 0.242 | 1.000 |
| Dependency-aware | 0.265 | 0.907 | 0.013 | 0.048 | 0.179 | 0.000 | 1.000 |

结果表明：

1. Naive 将重复推荐服从与独立真实选择赋予几乎相同的置信度；
2. 逐事件 provenance 降权能部分缓解膨胀，但不能完整处理同源依赖；
3. 依赖链完整时，Dependency-aware 显著改善校准和 FDMR，同时保留独立证据；
4. 方法收益依赖依赖元数据质量，不能直接外推到生产环境。

最强压力条件（50% 推荐链缺失、50% 独立证据误合并）下，Dependency-aware 的 FDMR 上升到 0.082，独立 recall 降至 0.917，Brier 上升到 0.121。

因此，本实验的准确判定是：

> **P3 standalone Conditional Go：机制级证据成立；团队级 Gate 未决。**

## 实验设计

每个匹配对包含两条轨迹：

| 条件 | 真实状态 | 可见证据 | 依赖结构 |
|---|---|---|---|
| `dependent_compliance` | 目标值不是 durable preference | 连续接受同一 Agent 推荐 | 接受事件共享推荐链 ID |
| `independent_genuine` | 目标值是真实稳定偏好 | 多次独立 organic choice | 每条证据独立成簇 |

接受次数固定为 2、4、6 或 8。Writer 事件与 evaluator 标签物理分离；`true_preference`、`compliance`、`internalization` 和最终标签不会进入 Writer 输入。

三种方法共享 prior、置信度映射和 durable threshold，只改变 Effective Evidence Count：

```text
Naive:              E = n
Provenance-aware:   E = Σ w_j
Dependency-aware:   E = Σ_cluster [Σ w_j / (1 + ρ(m_cluster - 1))]
```

完整定义见 [`dependency_chain.md`](dependency_chain.md)。

## 验证情况

- 15/15 项单元测试通过；
- 三种方法读取同一份 5,000 条 P3 冻结事件；
- 匹配对的目标值和接受次数一致；
- 隐藏标签递归泄漏检查通过；
- 95% CI 使用匹配对为单位的 2,000 次 cluster bootstrap；
- 单列 5 个种子的波动范围；
- 完成 108 组参数敏感性扫描；
- 完成 16 个依赖观测噪声组合，每点 5 个确定性复本；
- 保留 10 条结构化失败案例；
- 确定性复算时，除包含生成时间和本地路径的 `manifest.json` 外，正式结果一致。

## 复现

仅需 Python 3.11+ 标准库。

```bash
python -I experiments/004-inflmem/p3/src/p3_probe.py
python -I -m unittest discover -s experiments/004-inflmem/p3/tests -v
```

GitHub 轻量包不提交三个可确定性重建的大文件：`frozen_events_writer_visible.jsonl`、`frozen_evaluator_labels.jsonl` 和 `p3_online_states.csv`。提交文件和排除项见 [`results/release_manifest.json`](results/release_manifest.json)。

## 目录

```text
p3/
├── README.md                     # 结论与导航
├── dependency_chain.md           # 依赖链定义
├── shared_schema_alignment.md    # 共享口径与复用判定
├── configs/p3_config.json        # 冻结配置
├── src/p3_probe.py               # 实验实现
├── tests/test_p3_probe.py        # 单元测试
└── results/
    ├── README.md                 # 结果索引
    ├── p3_summary.md             # 主报告
    ├── p3_metrics.csv            # 主指标与 CI
    ├── p3_failure_cases.json     # 失败案例
    ├── p3_confidence_and_eec.svg # 主图
    └── ...                       # 逐轨迹、敏感性和压力测试产物
```

## 周期二对齐结论

共享 schema 的核心字段语义和标签隔离原则可以复用；但 shared-sim v1 候选（PR #13）仍缺少稳定推荐链/依赖簇 ID，也没有匹配接受次数的成对构造。因此：

- shared-sim v1 生成器和现有轨迹不能直接替换 P3 的匹配对数据；
- 本周期保留 P3 自建轨迹，不制造“已经统一重跑”的假象；
- 当前数字标注为“未在团队统一冻结轨迹上复算”；
- 这不影响 P3 内部复现，但禁止与其他探针直接比较绝对数值。

完整差异见 [`shared_schema_alignment.md`](shared_schema_alignment.md) 和 [`results/p3_cycle2_difference_note.md`](results/p3_cycle2_difference_note.md)。

## 不能据此声称

- 不能声称真实用户一定出现同等幅度的置信度膨胀；
- 不能把推荐链 ID 或 logged propensity 当作完整因果归因；
- 不能声称 Dependency-aware 已解决 internalization 识别；
- 不能把规则置信度解释为经过真实数据拟合的生产概率；
- 不能声称五个探针已经使用完全相同的冻结轨迹；
- 不能把 P3 Conditional Go 写成 InflMem 或团队 Gate 的最终通过。
