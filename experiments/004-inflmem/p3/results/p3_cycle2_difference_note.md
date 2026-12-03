# P3 Cycle 2 复验与口径差异说明

> 状态：**未在团队统一冻结轨迹上重跑；周期一数字经本地确定性复验后保留。**
>
> 初次核对：2026-12-01；仓库状态复核：2026-12-03
>
> P3 实验基线 commit：`171157c94bb29c295b347e6220d8af790b907e3b`；PR #8 merge：`4fecc16b30aa62ab80500907fc061ed95c217b8f`

## 1. 本周期采取的路径

任务书规定：能复用共享生成器则重跑；不能复用则写清差异、P3 暂不重跑并标注“未统一”。初次核对 `main@350f31e` 与 P1 分支 `ba93838` 时，P1 尚未合入 main。2026-12-03 在 `main@07f37e4` 与 shared-sim PR #13 head `e8a95f9` 上复核后，仓库状态虽已变化，但决定性技术差异没有消失：共享轨迹仍缺少 P3 必需的依赖链标识和 matched-pair 约束。因此继续采用第二条路径。

这不是以“等待 P1”为理由跳过 P3 工作：P3 已独立完成且可复现；未完成的是跨探针同一冻结数据身份，而不是 P3 自身实验。

## 2. 复验证据

运行环境与命令：

```text
Python 3.14.0
python -I -m unittest discover -s experiments/004-inflmem/p3/tests -v
python -I experiments/004-inflmem/p3/src/p3_probe.py
```

结果：

- 单元测试：15/15 通过；
- 复算规模：5 seeds × 100 用户 × 10 sessions；每 seed 50 个匹配对；共 5,000 条 writer-visible 事件；
- 除 `manifest.json` 外，复算前后正式结果文件 SHA256 全部不变；
- `manifest.json` 仅因 `generated_at` 和本地绝对路径更新而改变，不是数值不稳定；
- 复算后的主表与 README、`p3_metrics.csv`、`p3_summary.md` 一致。

## 3. 保留的周期一数字（未统一）

| 方法 | Group B confidence | 独立 confidence | Inflation | Brier | ECE | FDMR | Group B 错误率 | 独立 recall |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Naive | 0.907 | 0.907 | 0.478 | 0.432 | 0.407 | 0.500 | 1.000 | 1.000 |
| Provenance-aware | 0.516 | 0.907 | 0.264 | 0.159 | 0.225 | 0.242 | 0.320 | 1.000 |
| Dependency-aware | 0.265 | 0.907 | 0.013 | 0.048 | 0.179 | 0.000 | 0.000 | 1.000 |

这些数字只支持以下陈述：在 P3 自建、受控、matched-pair 合成轨迹及预注册配置下，dependency-aware 规则减少了重复依赖证据造成的过度自信，同时保留独立证据增长。

不能据此声称：

- 数字已在 P1/P2/P4 的同一份冻结轨迹上复现；
- 与其他探针表中的同名指标可直接横向比较；
- 真实用户会出现同等幅度效应；
- chain ID 或 propensity 完成了真实因果归因；
- dependency-aware 已解决 internalization 识别。

## 4. 与共享实现的决定性差异

不能直接复用的决定性原因有四项：

1. **数据身份不成立**：P1 已合入 main，shared-sim PR #13 也已通过 P3 owner 审查但复核时尚未合并；P3 配置的 `source_commit` 仍指向 P2 对齐来源，且没有基于 shared-sim 冻结 commit 生成 P3 数据，因此不能声称同一轨迹身份。
2. **处理单元不同**：P1 为多条件、双领域、阶段式轨迹；P3 为同目标和相同接受数的 matched pairs。
3. **依赖变量缺失**：P1 没有稳定 recommendation chain/dependency key；若从行为结果或隐藏标签事后推断，会破坏 label-blind 约束。
4. **指标与聚合不同**：P3 的 EEC、confidence inflation、配对 bootstrap 和在线 FDMR 不是 P1 指标函数的等价输出。

字段级差异和迁移前置条件详见 `../shared_schema_alignment.md`；簇定义、跨 session 规则和噪声注入详见 `../dependency_chain.md`。

## 5. Gate 表述

P3 维持 **Conditional Go（仅机制级）**：

- 内部可复现性通过；
- 隐藏标签隔离测试通过；
- 无噪声主配置支持预注册方向；
- 依赖观测压力测试揭示明确失败边界；
- 团队级统一轨迹 Gate 未通过，不能升级为团队最终 Go。
