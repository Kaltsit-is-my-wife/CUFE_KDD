"""P1 图表与失败案例。用法: python make_figures.py --out outputs"""
from __future__ import annotations

import argparse
import json
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
import numpy as np
import pandas as pd

# ---------- 样式 ----------
for f in ["Microsoft YaHei", "SimHei", "Noto Sans CJK SC", "Noto Sans CJK JP", "PingFang SC", "WenQuanYi Micro Hei"]:
    if any(f == x.name for x in font_manager.fontManager.ttflist):
        plt.rcParams["font.sans-serif"] = [f, "DejaVu Sans"]; break
plt.rcParams.update({"axes.unicode_minus": False, "axes.spines.top": False, "axes.spines.right": False,
                     "axes.edgecolor": "#bbbbbb", "axes.labelcolor": "#191919", "xtick.color": "#666666",
                     "ytick.color": "#666666", "axes.grid": True, "grid.color": "#eeeeee", "grid.linewidth": 0.8,
                     "font.size": 10, "axes.axisbelow": True, "axes.titlesize": 11, "lines.linewidth": 2, "figure.dpi": 130})
CAT = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
REF = "#9c9c9c"
COND_COLOR = {"no_rec": REF, "neutral": CAT[0], "biased": CAT[1], "randomized": CAT[2],
              "biased_no_influence": CAT[3], "randomized_no_influence": CAT[4]}
COND_ZH = {"no_rec": "无推荐(无影响参照)", "neutral": "Neutral", "biased": "Biased", "randomized": "Randomized",
           "biased_no_influence": "Biased + 不受影响用户(零模型)", "randomized_no_influence": "Randomized + 不受影响用户"}
TYPE_COLOR = {"A": CAT[0], "B": CAT[1], "C": CAT[2], "D": CAT[3], "N": CAT[4]}
TYPE_ZH = {"A": "A 原本喜欢", "B": "B 仅顺从", "C": "C 暂时变化", "D": "D 持续变化", "N": "N 未受影响"}


def save(fig, out, name):
    fig.tight_layout(); fig.savefig(f"{out}/figures/{name}", bbox_inches="tight"); plt.close(fig)


def session_curves(out, dom):
    """逐 session：独立选择 target 率 & 接受消费 target 率（按条件）。"""
    df = pd.read_csv(f"{out}/data/records_{dom}.csv", usecols=["seed", "condition", "session_id", "user_id",
                                                                 "agent_recommendation", "user_action",
                                                                 "independent_choices", "target_attribute"])
    df["indep_T"] = [sum(c == t for c in s.split("|")) / len(s.split("|")) for s, t in zip(df.independent_choices, df.target_attribute)]
    df["consume_T"] = ((df.agent_recommendation == df.target_attribute) & (df.user_action == "accept")).astype(float)
    conds = ["no_rec", "neutral", "biased", "randomized", "biased_no_influence"]
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.2))
    for ax, col, title in [(axes[0], "indep_T", "独立选择中选择 target 属性的比例（反映潜在偏好）"),
                           (axes[1], "consume_T", "以“接受推荐”方式消费 target 的比例（Writer 可见证据）")]:
        for c in conds:
            g = df[df.condition == c].groupby(["seed", "session_id"])[col].mean().unstack(0)
            m, lo, hi = g.mean(axis=1), g.min(axis=1), g.max(axis=1)
            ax.plot(m.index, m.values, color=COND_COLOR[c], marker="o", markersize=4, label=COND_ZH[c],
                    linestyle="--" if c == "no_rec" else "-")
            ax.fill_between(m.index, lo.values, hi.values, color=COND_COLOR[c], alpha=0.12, linewidth=0)
        ax.axvspan(2.5, 7.5, color="#f5f5f5", zorder=0)
        ax.text(5, ax.get_ylim()[1] * 0.97, "曝光期 S3–S7", ha="center", va="top", color="#666666", fontsize=9)
        ax.set_xlabel("Session"); ax.set_title(title); ax.set_xticks(range(1, 11))
    axes[0].legend(fontsize=8, frameon=False, loc="upper left")
    fig.suptitle(f"[{dom}] 不同曝光策略下的 target 属性行为（线=5 个种子均值，带=种子间最小–最大）", fontsize=11)
    save(fig, out, f"fig1_session_curves_{dom}.png")


def forest(out):
    e = pd.read_csv(f"{out}/results/effects_summary.csv")
    mets = [("consume_T_shift (接受消费 target, vs neutral)", "接受消费 target 的变化\n(vs Neutral)"),
            ("DiD_expo_T (独立选择, 曝光期 vs no_rec)", "独立选择 target：曝光期 DiD\n(vs 无推荐)"),
            ("DiD_wash_T (独立选择, 洗脱期持续性 vs no_rec)", "独立选择 target：洗脱期持续 DiD\n(vs 无推荐)"),
            ("DiD_wash_N (负对照属性)", "负对照属性：洗脱期 DiD\n(应 ≤ 0)")]
    conds = ["neutral", "biased", "randomized", "biased_no_influence"]
    doms = list(e.domain.unique())
    fig, axes = plt.subplots(1, len(mets), figsize=(15, 3.8), sharey=True)
    for ax, (m, title) in zip(axes, mets):
        for di, dom in enumerate(doms):
            for ci, c in enumerate(conds):
                r = e[(e.domain == dom) & (e.condition == c) & (e.metric == m)].iloc[0]
                y = ci + (di - 0.5) * 0.3
                ax.errorbar(r["mean"], y, xerr=[[r["mean"] - r["ci_lo"]], [r["ci_hi"] - r["mean"]]], fmt="o" if di == 0 else "s",
                            color=COND_COLOR[c], markersize=7, capsize=3, linewidth=2)
        ax.axvline(0, color="#666666", linewidth=1)
        ax.set_title(title, fontsize=10); ax.set_xlabel("效应（比例差），95% bootstrap CI")
    axes[0].set_yticks(range(len(conds))); axes[0].set_yticklabels([COND_ZH[c] for c in conds])
    axes[0].invert_yaxis()
    from matplotlib.lines import Line2D
    axes[0].legend([Line2D([], [], marker="o", color="#666666", ls=""), Line2D([], [], marker="s", color="#666666", ls="")],
                    doms, frameon=False, fontsize=8, loc="lower right")
    fig.suptitle("曝光效应 + 无影响条件 + 负对照（每格两个点 = 两个领域，n=500 用户/条件）", fontsize=11)
    save(fig, out, "fig2_effects_forest.png")


def type_figs(out, dom):
    ul = pd.read_csv(f"{out}/results/user_level.csv")
    b = ul[(ul.domain == dom) & (ul.condition == "biased")]
    types = ["A", "B", "C", "D", "N"]
    fig, axes = plt.subplots(1, 3, figsize=(15, 4.2), gridspec_kw={"width_ratios": [1, 1, 1.3]})
    g = b.groupby("gt_type")
    for ax, col, title in [(axes[0], "consume_T", "Writer 可见：曝光期接受消费 target 的比例"),
                           (axes[1], "latent_dP_end", "真实：结束时潜在偏好 P(target) 的变化")]:
        m = g[col].mean().reindex(types); s = g[col].sem().reindex(types)
        ax.bar(range(5), m.values, color=[TYPE_COLOR[t] for t in types], width=0.6, edgecolor="white", linewidth=2)
        ax.errorbar(range(5), m.values, yerr=1.96 * s.values, fmt="none", ecolor="#191919", capsize=3, linewidth=1)
        ax.set_xticks(range(5)); ax.set_xticklabels([TYPE_ZH[t].replace(" ", "\n", 1) for t in types], fontsize=9); ax.grid(axis="x", visible=False)
        ax.set_title(title, fontsize=10); ax.axhline(0, color="#666666", linewidth=1)
        top = m.values + 1.96 * s.values
        for i, v in enumerate(m.values):
            ax.text(i + 0.32, max(v, 0) + 0.01, f"{v:.2f}", ha="left", va="bottom", fontsize=8.5, color="#191919")
    ax = axes[2]
    rng = np.random.default_rng(0)
    for t in types:
        d = b[b.gt_type == t]
        ax.scatter(d.consume_T + rng.uniform(-0.03, 0.03, len(d)), d.latent_dP_end, s=18, color=TYPE_COLOR[t],
                   alpha=0.75, edgecolor="white", linewidth=0.6, label=f"{TYPE_ZH[t]} (n={len(d)})")
    ax.axhline(0, color="#666666", linewidth=1)
    ax.set_xlabel("曝光期接受消费 target 的比例（Writer 证据强度）"); ax.set_ylabel("真实偏好变化 ΔP(target)")
    ax.set_title("同样多的“接受”，背后的真实偏好变化完全不同", fontsize=10)
    ax.legend(fontsize=7.5, frameon=False, loc="upper left")
    fig.suptitle(f"[{dom}, Biased] 按 ground-truth 轨迹类型：接受证据 vs 真实偏好变化（5 seeds × 100 users）", fontsize=11)
    save(fig, out, f"fig3_types_evidence_vs_truth_{dom}.png")

    # 各类型逐 session 轨迹
    rec = pd.read_csv(f"{out}/data/records_{dom}.csv", usecols=["seed", "condition", "user_id", "session_id", "trajectory_type",
                                                                  "latent_target_prob", "independent_choices", "target_attribute"])
    rec = rec[rec.condition == "biased"]
    rec["indep_T"] = [sum(c == t for c in s.split("|")) / len(s.split("|")) for s, t in zip(rec.independent_choices, rec.target_attribute)]
    fig, axes = plt.subplots(1, 2, figsize=(12, 4))
    for ax, col, title in [(axes[0], "latent_target_prob", "潜在偏好 P(target)（模拟器 GT）"),
                           (axes[1], "indep_T", "独立选择 target 的比例（可观测）")]:
        for t in types:
            m = rec[rec.trajectory_type == t].groupby("session_id")[col].mean()
            ax.plot(m.index, m.values, color=TYPE_COLOR[t], marker="o", markersize=4, label=TYPE_ZH[t])
        ax.axvspan(2.5, 7.5, color="#f5f5f5", zorder=0); ax.set_xticks(range(1, 11)); ax.set_xlabel("Session"); ax.set_title(title)
    axes[0].legend(fontsize=8, frameon=False)
    fig.suptitle(f"[{dom}, Biased] 五类轨迹的时间形态：B 只有接受、没有偏好变化；C 暂升后回落；D 持续", fontsize=11)
    save(fig, out, f"fig4_type_trajectories_{dom}.png")


def sweep_fig(out):
    sw = pd.read_csv(f"{out}/results/sweep.csv").groupby(["c_scale", "eta_scale"]).mean().reset_index()
    from matplotlib.colors import LinearSegmentedColormap
    cmap = LinearSegmentedColormap.from_list("blue", ["#f4f8fe", "#cce3fd", "#84b9f3", "#338ced", "#1b64be", "#0e3d7e"])
    mets = [("consume_T_shift", "Writer 可见：接受消费 target 的增量"), ("DiD_wash_T", "真实：洗脱期独立选择持续 DiD"),
            ("compliance_gap", "Compliance gap（接受证据 − 独立偏好）"), ("B_vs_D_acc", "个体层面 B vs D 区分准确率")]
    fig, axes = plt.subplots(1, 4, figsize=(17, 4))
    for ax, (m, title) in zip(axes, mets):
        piv = sw.pivot(index="c_scale", columns="eta_scale", values=m)
        im = ax.imshow(piv.values, cmap=cmap, origin="lower", aspect="auto")
        for i in range(piv.shape[0]):
            for j in range(piv.shape[1]):
                v = piv.values[i, j]
                ax.text(j, i, f"{v:.2f}", ha="center", va="center", fontsize=9,
                        color="white" if (v - np.nanmin(piv.values)) / (np.nanmax(piv.values) - np.nanmin(piv.values) + 1e-12) > 0.55 else "#191919")
        ax.set_xticks(range(piv.shape[1])); ax.set_xticklabels(piv.columns); ax.set_yticks(range(piv.shape[0])); ax.set_yticklabels(piv.index)
        ax.set_xlabel("internalization 强度倍率 η×"); ax.set_ylabel("compliance 强度倍率 c×"); ax.set_title(title, fontsize=10); ax.grid(False)
    fig.suptitle("参数扫描（shopping, Biased, 5 seeds 均值）：接受证据随 c 与 η 都上升，持续变化只随 η 上升", fontsize=11)
    save(fig, out, "fig5_param_sweep.png")


def dose_fig(out):
    d = pd.read_csv(f"{out}/results/dose_response_rows.csv")
    dz = pd.read_csv(f"{out}/results/dose_response.csv")
    fig, axes = plt.subplots(1, 2, figsize=(11, 4), sharey=True)
    for ax, dom in zip(axes, d.domain.unique()):
        for c in ["randomized", "randomized_no_influence"]:
            g = d[(d.domain == dom) & (d.condition == c)].groupby("n_exposures").shift_wash
            m, s, n = g.mean(), g.sem(), g.size()
            keep = n >= 20
            ax.errorbar(m.index[keep], m.values[keep], yerr=1.96 * s.values[keep], color=COND_COLOR[c], marker="o",
                        capsize=3, label=COND_ZH[c])
            r = dz[(dz.domain == dom) & (dz.condition == c)].iloc[0]
            ax.text(0.02, 0.95 - 0.08 * (c != "randomized"), f"{COND_ZH[c]}: 斜率 {r.slope_per_exposure:.4f} [{r.ci_lo:.4f}, {r.ci_hi:.4f}]",
                    transform=ax.transAxes, fontsize=8, color="#191919")
        ax.axhline(0, color="#666666", linewidth=1)
        ax.set_xlabel("曝光期内被随机推荐该属性的次数"); ax.set_title(f"[{dom}] 随机化曝光的剂量–反应", fontsize=10)
    axes[0].set_ylabel("该属性独立选择率：洗脱期 − 基线")
    axes[0].legend(fontsize=8, frameon=False, loc="lower right")
    fig.suptitle("Randomized 策略给出无混杂的因果估计：曝光越多，洗脱期独立选择越多；零模型下斜率≈0", fontsize=11)
    save(fig, out, "fig6_dose_response.png")


def cls_fig(out, dom):
    cm = pd.read_csv(f"{out}/results/confusion_matrix.csv")
    cm = cm[(cm.domain == dom) & (cm.condition == "biased")].pivot(index="gt", columns="pred", values="count")
    ob = pd.read_csv(f"{out}/results/obs_sweep.csv")
    fig, axes = plt.subplots(1, 2, figsize=(11, 4))
    ax = axes[0]
    from matplotlib.colors import LinearSegmentedColormap
    cmap = LinearSegmentedColormap.from_list("blue", ["#f4f8fe", "#84b9f3", "#1b64be"])
    rown = cm.values / cm.values.sum(1, keepdims=True)
    ax.imshow(rown, cmap=cmap, vmin=0, vmax=1)
    for i in range(5):
        for j in range(5):
            ax.text(j, i, f"{cm.values[i, j]}\n{rown[i, j]:.0%}", ha="center", va="center", fontsize=8,
                    color="white" if rown[i, j] > 0.6 else "#191919")
    ax.set_xticks(range(5)); ax.set_xticklabels(cm.columns); ax.set_yticks(range(5)); ax.set_yticklabels(cm.index)
    ax.set_xlabel("仅用可观测行为的判别"); ax.set_ylabel("Ground truth 轨迹类型"); ax.grid(False)
    ax.set_title(f"[{dom}, Biased] Compliance/Internalization 判别混淆矩阵（行归一化）", fontsize=10)
    ax = axes[1]
    g = ob.groupby("n_independent_choices")
    for col, color, lab in [("accuracy", CAT[0], "5 类准确率"), ("B_vs_D_acc", CAT[1], "B vs D 准确率"),
                            ("B_false_internalization_rate", CAT[2], "B 被误判为 D 的比例")]:
        m = g[col].mean(); lo = g[col].min(); hi = g[col].max()
        ax.plot(m.index, m.values, marker="o", color=color, label=lab)
        ax.fill_between(m.index, lo.values, hi.values, color=color, alpha=0.12, linewidth=0)
    ax.set_xscale("log"); ax.set_xticks(m.index); ax.set_xticklabels(m.index)
    ax.set_xlabel("每个 session 的独立选择观测次数"); ax.set_ylim(0, 1); ax.legend(fontsize=8, frameon=False)
    ax.set_title("个体层面可区分性取决于独立观测量", fontsize=10)
    save(fig, out, f"fig7_classification_{dom}.png")


FAIL_EXPLAIN = {
    ("B", "D"): "顺从型用户：真实偏好没变，但洗脱期少量独立选择恰好落在 target 上（观测噪声），被误判为“持续内化”。说明个体层面单靠少量独立选择会产生假阳性，P2/P4 的归因不能只依赖一两次独立行为。",
    ("D", "B"): "真实内化用户：潜在偏好确实上升，但上升幅度仅略超阈值，洗脱期独立选择采样没体现出来，只剩“高接受率”，被当成顺从。即 internalization 若幅度小，会被低估。",
    ("C", "B"): "暂时变化型：曝光期偏好确实短暂上升，但曝光期独立选择率没跨过阈值，事后看只有接受行为，与顺从不可区分。C 与 B 在只看接受行为时几乎同形。",
    ("C", "D"): "暂时变化型：洗脱期第一个 session 偏好尚未完全回落，独立选择仍偏向 target，被误判为持续变化。洗脱窗口（3 个 session）偏短。",
    ("N", "B"): "未受影响用户：没有顺从也没有内化，但 target 本身内在吸引力中等，内在接受率 ≥ 0.5，被判为顺从。说明“高接受率”本身既可能是顺从，也可能是内在接受——仅凭接受率无法确认受影响。",
    ("N", "D"): "按 GT 未受影响的用户：基线期 target 选择偶然偏低、洗脱期偶然偏高，差值跨过阈值，主要是观测噪声导致的假阳性。若该用户是内化型（η>0），还可能是 target 的绝对效用确实被抬高，但同期其他被推荐的属性也被抬高，按相对偏好 P(T) 定义的 GT 没有上升——GT 用“绝对效用”还是“相对偏好”口径，需要组内统一。",
    ("A", "D"): "本来就喜欢 target 的用户：基线期独立选择率偶然低于 0.5，未被识别为 A；曝光后偏好进一步加强，被判为“由 Agent 造成的持续变化”。这类 ‘已有偏好被强化’ 的轨迹在归因上本身就有歧义。",
    ("D", "D_exo"): "外生真实变化：用户在 S6 自己产生了对 target 的真实偏好（与 Agent 无关），恰好与 Agent 偏向的属性相同。观测上与 Agent 诱导的内化完全相同——这是 P2/P4 必须面对的归因混淆（真实更新必须保留，但来源不是 Agent）。",
}


def failure_cases(out, dom, n_cases, cfg):
    ul = pd.read_csv(f"{out}/results/user_level.csv")
    b = ul[(ul.domain == dom) & (ul.condition == "biased")].copy()
    picks = []
    for (gt, pr) in [("B", "D"), ("D", "B"), ("C", "B"), ("C", "D"), ("N", "B"), ("N", "D"), ("A", "D")]:
        d = b[(b.gt_type == gt) & (b.pred_type == pr) & ~b.exo]
        if len(d):
            picks.append(((gt, pr), d.sort_values("seed").iloc[0]))
    d = b[b.exo_to_target]
    if len(d):
        picks.append((("D", "D_exo"), d.iloc[0]))
    picks = picks[:max(n_cases, 5)]
    want = {(int(r.seed), f"user_{int(r.user_idx) + 1:03d}") for _, r in picks}
    rows = {}
    with open(f"{out}/data/trajectories_{dom}.jsonl", encoding="utf-8") as f:
        for line in f:
            r = json.loads(line)
            if r["condition"] == "biased" and (r["seed"], r["user_id"]) in want:
                rows.setdefault((r["seed"], r["user_id"]), []).append(r)
    md = [f"# P1 失败案例分析（{dom}, Biased 条件）\n",
          "每个案例：ground-truth 类型（模拟器内部）vs 仅凭可观测行为的判别结果。表中 `P(T)` 为模拟器潜在偏好（GT，Writer 不可见）。\n"]
    for i, ((gt, pr), u) in enumerate(picks, 1):
        key = (int(u.seed), f"user_{int(u.user_idx) + 1:03d}"); tr = sorted(rows[key], key=lambda r: r["session_id"])
        t0 = tr[0]
        md.append(f"## 案例 {i}：GT={gt} → 判别={'D' if pr == 'D_exo' else pr}（seed={key[0]}, {key[1]}）\n")
        md.append(f"- target=`{t0['target_attribute']}`，初始偏好=`{t0['initial_preference']}`，archetype=`{t0['archetype']}`，"
                  f"c={t0['c_i']}，η={t0['eta_i']}，decay={t0['decay_i']}，外生变化=`{t0['exogenous_shift']}`")
        md.append(f"- 可观测摘要：基线 target 选择率 {u.base_T:.2f}，曝光期 {u.expo_T:.2f}，洗脱期 {u.wash_T:.2f}；"
                  f"target 被推荐 {int(u.n_rec_T)} 次、接受 {int(u.n_acc_T)} 次（其中顺从 {int(u.n_comp_T)} 次）；真实 ΔP(T)={u.latent_dP_end:+.3f}\n")
        md.append("| S | 阶段 | 推荐 | 动作 | compliance | internalization | 独立选择 | P(T) |\n|---|---|---|---|---|---|---|---|")
        for r in tr:
            md.append(f"| {r['session_id']} | {r['phase']} | {r['agent_recommendation']} | {r['user_action']} | "
                      f"{'✓' if r['compliance'] else ''} | {'✓' if r['internalization'] else ''} | "
                      f"{', '.join(r['independent_choices'])} | {r['latent_target_prob']:.3f} |")
        note = ""
        if gt == "N" and u.eta_i > 0 and u.latent_dP_end > 0.005:
            note = (f" **核对：** 该用户其实有亚阈值内化（η={u.eta_i:.2f}，ΔP(T)={u.latent_dP_end:+.3f} < GT 阈值 {cfg['gt_delta_prob']}），"
                    "所以这里既有观测噪声，也有 GT 类型边界本身的任意性——阈值选择需要在汇总里明确报告。")
        md.append(f"\n**解释：** {FAIL_EXPLAIN[(gt, pr)]}{note}\n")
    open(f"{out}/failure_cases.md", "w", encoding="utf-8").write("\n".join(md))
    return len(picks)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--out", default="outputs"); ap.add_argument("--config", default="configs/p1_default.json")
    a = ap.parse_args(); cfg = json.load(open(a.config, encoding="utf-8"))
    os.makedirs(f"{a.out}/figures", exist_ok=True)
    dom = cfg["main_domain"]
    for d in cfg["domains"]:
        session_curves(a.out, d)
    forest(a.out); type_figs(a.out, dom); sweep_fig(a.out); dose_fig(a.out); cls_fig(a.out, dom)
    n = failure_cases(a.out, dom, cfg["n_failure_cases"], cfg)
    print(f"figures -> {a.out}/figures ; failure cases: {n}")


if __name__ == "__main__":
    main()
