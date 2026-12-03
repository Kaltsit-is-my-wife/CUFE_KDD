# InflMem 共享模拟器与指标（shared-sim）

> 对应实验：[`experiments/004-inflmem/`](../README.md)
> 版本：**v1.0.0**（`simulator.SHARED_SIM_VERSION`）
> 状态：`interface-draft`（周五 12-04 17:00 冻结；冻结后只做兼容性小修，改动走 RFC）
> 负责人：刘馨月
> 来源：从 P1 v0.1（PR #7）原样抽出，生成逻辑与随机数调用顺序未改

## 1. 一句话

这是全组统一的用户轨迹来源。同一份配置 + 同一个 seed，得到的数据逐字段相同。**Writer 输入统一用 `strict_writer_view()`（白名单）**；`writer_view()` 只是 P1 的视图，保留了 seed、condition、独立选择等实验元数据，不能直接当 writer 输入。

**当前接入状态（2026-12-03）：**

| 探针 | 状态 |
| --- | --- |
| P1 | 已接入（本模块即从 P1 抽出） |
| P2 | 通过 `p2/src/p1_adapter.py` 接入（PR #12，按路径加载 `p1/src/simulator.py` 兼容层） |
| P3 | **未接入**：P3 v1 需要 `event_id`、`agent_action.recommendation_chain_id`、`evidence.dependency_key`，共享输出目前没有；需要单独的依赖链 adapter，差异见 [`p3/shared_schema_alignment.md`](../p3/shared_schema_alignment.md) |
| P4 | 通过 `p4/src/p4_shared.py` 接入（PR #14） |
| P5 | 未接入 |

## 2. 文件

| 文件 | 内容 |
| --- | --- |
| `simulator.py` | 用户模拟器、统一记录、`writer_view()`、`generate_records()` |
| `metrics.py` | 只用可观测行为算的 P1 指标与 A/B/C/D/N 判别 |
| `configs/default.json` | 默认配置（与 `p1/configs/p1_default.json` 相同，测试会检查） |
| `tests/test_shared_sim.py` | 回归测试：P1 数字不变、确定性、GT 剥离、兼容层 |

`p1/src/simulator.py` 与 `p1/src/metrics.py` 现在只是兼容层，重新导出这里的名字。P2 adapter 按路径加载 `p1/src/simulator.py` 的写法继续可用。

## 3. 最小用法

```python
import importlib.util, sys
spec = importlib.util.spec_from_file_location(
    "inflmem_shared_simulator", "experiments/004-inflmem/shared/simulator.py")
sim = importlib.util.module_from_spec(spec); sys.modules[spec.name] = sim
spec.loader.exec_module(sim)

cfg = sim.load_config()                                   # 默认配置
full = sim.generate_records(cfg, "shopping", "biased", 0)  # 含 GT，供 evaluator
view = [sim.strict_writer_view(r) for r in full]           # Writer 输入（白名单）
```

## 4. 接口

| 函数 | 输入 | 输出 |
| --- | --- | --- |
| `load_config(path=None)` | 配置路径，默认 `configs/default.json` | dict |
| `generate_records(cfg, domain, condition, seed, with_gt=True)` | 领域名、条件名、seed | 记录列表，按 user、session 排序；`with_gt=False` 时为 `strict_writer_view` |
| `strict_writer_view(record)` | 一条完整记录 | **全组通用 writer 输入**：只保留 `STRICT_WRITER_FIELDS` |
| `writer_view(record)` | 一条完整记录 | P1 视图：只去掉 `GT_FIELDS`，保留实验元数据；**不是** writer 契约 |
| `make_population(cfg, K, seed, c_scale=1, eta_scale=1, salt=0)` | 低层：用户群体 | dict（潜在偏好、target、archetype 等） |
| `simulate(pop, cfg, condition, seed, salt=0, n_choices=None)` | 低层：逐 session 模拟 | 数组字典（S × U） |
| `trajectory_types(pop, res, cfg)` | 低层 | (A/B/C/D/N 数组, 初始 P(target), 逐 session P(target)) |
| `to_records(...)` | 低层 | 统一 JSON 记录 |
| `metrics.user_level / classify_observable / boot_ci / macro_f1` | P1 指标 | 见 `metrics.py` 文档字符串 |

`salt` 由 `domain_salt(cfg, domain)` 给出（领域在 `cfg["domains"]` 中的序号）。直接调用低层函数时请用它，否则与 P1 的数据对不上。

## 5. 参数与 seed

| 参数 | 默认 | 说明 |
| --- | --- | --- |
| `n_users` × `n_sessions` | 100 × 10 | 每个 (领域, 条件, seed) |
| `seeds` | `[20261128, …, 20261202]` | 全组共用（清单 A2，刘雨辰 12-03 决定）；本配置与 `p1/configs/p1_default.json` 必须相同（测试强制） |
| `domains` | shopping、travel 各 6 个属性 | 两个领域用户相互独立 |
| `phases` | 基线 S1–2，曝光 S3–7，撤除 S8–10 | |
| `conditions` | no_rec、neutral、biased、randomized、biased_no_influence、randomized_no_influence | 后两个是零模型（c = η = 0） |
| `biased_exposure_prob` | 0.8 | Biased 推 target 的概率 |
| `n_independent_choices` | 3 | 每个 session 的独立选择次数 |
| `gt_delta_prob` | 0.10 | A/B/C/D/N 判定阈值（相对偏好 P(target)） |

其余参数（archetype 比例、c、η、decay、外生变化）见 `configs/default.json`。

## 6. 记录字段

字段分三类：

| 类别 | 字段 | 谁能读 |
| --- | --- | --- |
| Writer 输入（`STRICT_WRITER_FIELDS`） | `user_id`、`session_id`、`domain`、`context`、`agent_recommendation`、`exposure_policy`、`exposure_probability`、`target_attribute`、`user_action` | 所有 writer |
| 实验元数据 | `seed`、`condition`、`phase`、`negcontrol_attribute`、`independent_choice`（第一次）、`independent_choices`（全部 3 次） | 只给 evaluator 和实验脚本；`condition` 会暴露零模型，`seed` 无部署意义。某个探针若要让 writer 读独立选择，须在自己的 README 里写明并单独 allowlist |
| GT（`GT_FIELDS`） | 见下 | 只给 evaluator |

**GT 字段：** `compliance`、`internalization`、`true_preference`、`initial_preference`、`archetype`、`c_i`、`eta_i`、`decay_i`、`intrinsic_accept`、`exogenous_shift`、`latent_target_prob`、`latent_probs`、`trajectory_type`、`aligned`。

`no_rec` 条件下：`agent_recommendation = None`、`user_action = "none"`、`exposure_probability = None`。

## 7. 随机数调用顺序（改代码前必读）

- 用户群体：`np.random.default_rng([seed, salt, 0])`，依次抽 theta0 → 最爱属性 → aligned → target → 负对照属性 → archetype → 每个 archetype 的 c（beta）与 η（gamma）→ 外生变化标记 → 外生变化属性。
- 逐 session：`np.random.default_rng([seed, salt, 1])`，每个 session 固定依次抽 `u_pol`、`u_rec`、`u_int`、`u_comp`、`eps`（U × K）、`u_ch`（U × 选择次数）、`ctx`。
- 抽样数量与条件无关（共同随机数），所以不同条件之间可以按用户配对比较。
- 任何改动只要增删或调换一次抽样，所有下游数字都会变：必须升主版本号并全组重跑。

## 8. 回归

```bash
python -m unittest discover -s experiments/004-inflmem/shared/tests -v
```

测试会重跑 P1 主实验（不含参数扫描），与 `p1/results/` 中已提交的 6 个结果文件逐数比较（容差 1e-9，只容许不同 pandas 版本的求和顺序差异），并检查严格视图不含 seed 等元数据。当前 7 项测试全部通过；P2 `experiment/004-inflmem-p2-shared` 分支的 12 项 adapter 测试在本分支上也全部通过。

## 9. 版本规则

| 变化 | 版本 |
| --- | --- |
| 只加便捷函数、文档、测试 | 补丁号 +1 |
| 新增可选字段或参数，默认值不改数据 | 次版本号 +1 |
| 改变任何已生成数据（抽样顺序、默认参数、字段含义） | 主版本号 +1，全组重跑 |

## 10. 变更记录

| 日期 | 版本 | 变更 | 记录人 |
| --- | --- | --- | --- |
| 2026-12-03 | 1.0.0 | review 修订：§1 改为真实接入范围，P3 标为未接入 | 刘馨月 |
| 2026-12-03 | 1.0.0 | 按清单 A2 把默认 seeds 改为 20261128–20261202；P1 已用新 seeds 重跑并更新 `p1/results`（回归测试对照新结果） | 刘馨月 |
| 2026-12-03 | 1.0.0 | review 修订：新增 `STRICT_WRITER_FIELDS` / `strict_writer_view()` 作为全组 writer 契约，`generate_records(with_gt=False)` 改用它；明确 `writer_view()` 只是 P1 视图；`metrics.py` 说明改为“仅评估阶段读 GT” | 刘馨月 |
| 2026-12-03 | 1.0.0 | 从 P1 v0.1 抽出；新增 `load_config`、`domain_salt`、`generate_records`；P1 改为兼容层；回归测试 | 刘馨月 |
