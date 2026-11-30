# InflMem P5 完整交付包

此文件夹汇总了本轮 P5 实验的可复现代码、P4 本地依赖、schemas、配置、原始结果、报告、失败轨迹和图表。内容已按飞书《周期一任务》的 P5 交付项整理。**本文件夹仅在本地，尚未写入 GitHub。**

## 目录

```text
P5_交付包/
├── README.md
└── experiments/004-inflmem/
    ├── p4/src/p4_probe.py                 # P5 使用的 P4 Writer 与模拟器配置
    └── p5/
        ├── README.md
        ├── p5_protocol_mapping.md         # 飞书要求到文件/指标的对应关系
        ├── schemas/                       # 共享事件、memory ledger、Writer输入 schema
        ├── src/                           # P5 runner 和指标实现
        └── results/protocol_aligned/      # 配置、CSV、报告、图、失败案例、哈希清单
```

## 复现实验

在本文件夹根目录打开 PowerShell：

```powershell
python -I experiments/004-inflmem/p5/src/p5_probe.py
```

输出写入 `experiments/004-inflmem/p5/results/protocol_aligned/`。运行使用 Python 标准库，不需要训练、LLM、API 或外部数据。

## 主要文件

- 实验结论与限制：`experiments/004-inflmem/p5/results/protocol_aligned/p5_summary.md`
- 配置与源码 SHA-256：`experiments/004-inflmem/p5/results/protocol_aligned/config.json`
- 逐轮用户结果：`experiments/004-inflmem/p5/results/protocol_aligned/p5_session_results.csv`
- Memory ledger：`experiments/004-inflmem/p5/results/protocol_aligned/p5_memory_ledger.csv`
- 逐用户与逐 seed 汇总、方法差异：`p5_per_user.csv`、`p5_per_seed.csv`、`p5_method_contrasts.csv`
- 失败轨迹（5 条）：`experiments/004-inflmem/p5/results/protocol_aligned/p5_failure_cases.md`
- 核心反馈图：`experiments/004-inflmem/p5/results/protocol_aligned/figures/p5_feedback_loop.svg`

## 结论摘要

本次合成实验包含 30,000 条 session 记录和 3,000 条 seed-user 配对轨迹。偏好稳定时，InflMem 的漂移和反馈放大低于 Naive；真实偏好中途改变时，InflMem 两轮适应召回为 0.188，低于 Naive 的 0.408，且漂移与反馈放大更高。结论是条件性机制证据，并暴露了适应真实偏好变化的失败点。实验参数是明确记录的预实验操作化假设，不能解释为现实发生率。

详细数值、置信区间、协议映射和限制见对应文件。报告不替代 P1–P4 的结果或全组 Go/No-Go 决策。
