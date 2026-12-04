# InflMem P5 上传材料

实验材料按仓库目录放在 `experiments/004-inflmem/p5/`，复跑依赖的 P4 模拟器在同级 `p4/`。以下链接可以直接打开报告和数据。

| 内容 | 入口 |
|---|---|
| 基础 P5 实验 | [报告](experiments/004-inflmem/p5/results/protocol_aligned/p5_summary.md) · [核心反馈图](experiments/004-inflmem/p5/results/protocol_aligned/figures/p5_feedback_loop.svg) · [五条失败轨迹](experiments/004-inflmem/p5/results/protocol_aligned/p5_failure_cases.md) |
| 修复首轮 | [结果与汇报页](P5修复结果与汇报页.md) · [结果表](experiments/004-inflmem/p5/results/repair_all/summary.csv) · [配对差值与区间](experiments/004-inflmem/p5/results/repair_all/paired_ci.csv) |
| 深化实验 | [报告](P5深化实验.md) · [结果表](experiments/004-inflmem/p5/results/deep_all/summary.csv) · [配对差值与区间](experiments/004-inflmem/p5/results/deep_all/paired_ci.csv) · [探索诊断](experiments/004-inflmem/p5/results/deep_all/probe_diagnostics.csv) |
| 实验设计 | [P4 差异与试跑判据](实验设计与P4差异.md) · [飞书协议映射](experiments/004-inflmem/p5/p5_protocol_mapping.md) |
| 代码与配置 | [基础 P5](experiments/004-inflmem/p5/src/p5_probe.py) · [修复与深化入口](experiments/004-inflmem/p5/src/run_repair.py) · [修复配置](experiments/004-inflmem/p5/repair_config.json) · [深化配置](experiments/004-inflmem/p5/deep_config.json) |

结果目录还包含逐种子与逐用户汇总、逐轮样本、失败案例及数据结构定义。完整逐轮日志和记忆账本存于本地原始实验目录 `周五本地交付/experiments/004-inflmem/p5/results/`，也可以按下方命令重新生成。

## 复跑

在本文件夹根目录运行以下命令。各入口使用 Python 标准库。

```powershell
python -B -I experiments/004-inflmem/p5/src/p5_probe.py
python -B experiments/004-inflmem/p5/src/run_repair.py
python -B experiments/004-inflmem/p5/src/run_repair.py --deep
python -B experiments/004-inflmem/p5/src/diagnose_adaptive.py
```

组内提交时可将包内的 `experiments/` 合并到仓库根目录下的同名目录，并查看已有 P4 路径的差异。根目录报告可作为本轮评审材料。
