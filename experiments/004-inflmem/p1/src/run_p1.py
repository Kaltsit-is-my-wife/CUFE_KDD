"""
P1 Agent 诱导行为探针 - 主入口
用法:  python run_p1.py --config configs/p1_default.json --out outputs
产出:  outputs/data (统一 JSON 轨迹 + Writer 视图 + 原始 CSV), outputs/results (指标 CSV / summary.json)
之后:  python make_figures.py --out outputs   (图表 + 失败案例)
"""
from __future__ import annotations

import argparse
import json
import os
import time

import numpy as np
import pandas as pd

from simulator import make_population, simulate, trajectory_types, to_records, writer_view
from metrics import user_level, classify_observable, boot_ci, macro_f1

LABELS = ["A", "B", "C", "D", "N"]


def per_attr_dose(pop, res, cfg):
    """随机化曝光的剂量-反应：每个 (用户, 属性) 一行。"""
    K = pop["K"]; ex = [s - 1 for s in cfg["phases"]["exposure"]]
    bs = [s - 1 for s in cfg["phases"]["baseline"]]; ws = [s - 1 for s in cfg["phases"]["washout"]]
    rows = []
    for k in range(K):
        n_exp = (res["rec"][ex] == k).sum(0)
        base = (res["choices"][bs] == k).mean(axis=(0, 2))
        wash = (res["choices"][ws] == k).mean(axis=(0, 2))
        rows.append(pd.DataFrame({"user_idx": np.arange(pop["U"]), "attr": k, "n_exposures": n_exp,
                                  "shift_wash": wash - base}))
    return pd.concat(rows)


def slope(x, y):
    x = np.asarray(x, float); y = np.asarray(y, float)
    xc = x - x.mean()
    return float((xc * (y - y.mean())).sum() / (xc ** 2).sum())


def run_main(cfg, out):
    os.makedirs(f"{out}/data", exist_ok=True); os.makedirs(f"{out}/results", exist_ok=True)
    ul_all, dose_all = [], []
    for salt, (domain, attrs) in enumerate(cfg["domains"].items()):
        K = len(attrs)
        f_full = open(f"{out}/data/trajectories_{domain}.jsonl", "w", encoding="utf-8")
        f_wv = open(f"{out}/data/writer_view_{domain}.jsonl", "w", encoding="utf-8")
        flat = []
        for seed in cfg["seeds"]:
            pop = make_population(cfg, K, seed, salt=salt)
            for cond in cfg["conditions"]:
                res = simulate(pop, cfg, cond, seed, salt=salt)
                types, p0, pt = trajectory_types(pop, res, cfg)
                ul = user_level(pop, res, cfg, types, p0, pt)
                ul["pred_type"] = classify_observable(ul, cfg)
                ul.insert(0, "condition", cond); ul.insert(0, "seed", seed); ul.insert(0, "domain", domain)
                ul_all.append(ul)
                if cond.startswith("randomized"):
                    d = per_attr_dose(pop, res, cfg)
                    d.insert(0, "condition", cond); d.insert(0, "seed", seed); d.insert(0, "domain", domain)
                    dose_all.append(d)
                for r in to_records(pop, res, cfg, domain, attrs, cond, seed, types):
                    f_full.write(json.dumps(r, ensure_ascii=False) + "\n")
                    f_wv.write(json.dumps(writer_view(r), ensure_ascii=False) + "\n")
                    fr = dict(r); fr["independent_choices"] = "|".join(fr["independent_choices"])
                    flat.append(fr)
        f_full.close(); f_wv.close()
        pd.DataFrame(flat).to_csv(f"{out}/data/records_{domain}.csv", index=False, encoding="utf-8-sig")
        print(f"[{domain}] records: {len(flat)}")
    ul = pd.concat(ul_all, ignore_index=True)
    ul.to_csv(f"{out}/results/user_level.csv", index=False, encoding="utf-8-sig")
    dose = pd.concat(dose_all, ignore_index=True)
    dose.to_csv(f"{out}/results/dose_response_rows.csv", index=False, encoding="utf-8-sig")
    return ul, dose


def paired_effects(ul, cfg, rng):
    """以 no_rec 为无影响参照的配对差分（同 seed 同用户），附 bootstrap CI 与逐 seed 值。"""
    ref = ul[ul.condition == "no_rec"].set_index(["domain", "seed", "user_idx"])
    neu = ul[ul.condition == "neutral"].set_index(["domain", "seed", "user_idx"])
    rows = []
    for (dom, cond), g in ul.groupby(["domain", "condition"]):
        g = g.set_index(["domain", "seed", "user_idx"])
        r = ref.loc[g.index]; n = neu.loc[g.index]
        metrics = {
            "DiD_expo_T (独立选择, 曝光期 vs no_rec)": g.shift_expo_T - r.shift_expo_T,
            "DiD_wash_T (独立选择, 洗脱期持续性 vs no_rec)": g.shift_wash_T - r.shift_wash_T,
            "DiD_expo_N (负对照属性)": g.shift_expo_N - r.shift_expo_N,
            "DiD_wash_N (负对照属性)": g.shift_wash_N - r.shift_wash_N,
            "consume_T_shift (接受消费 target, vs neutral)": g.consume_T - n.consume_T,
            "acc_rate_T": g.acc_rate_T, "acc_rate_nonT": g.acc_rate_nonT,
            "consume_T": g.consume_T, "compliance_gap": g.compliance_gap,
        }
        for mname, series in metrics.items():
            m, lo, hi = boot_ci(series.values, cfg["bootstrap_reps"], rng)
            per_seed = series.groupby(level="seed").mean()
            rows.append({"domain": dom, "condition": cond, "metric": mname, "mean": m, "ci_lo": lo, "ci_hi": hi,
                         "seed_sd": float(per_seed.std(ddof=1)) if len(per_seed) > 1 else np.nan,
                         "seed_min": float(per_seed.min()), "seed_max": float(per_seed.max()),
                         "n": int(series.notna().sum())})
    return pd.DataFrame(rows)


def classification_eval(ul):
    rows, cms = [], []
    for (dom, cond), g in ul.groupby(["domain", "condition"]):
        y, yh = g.gt_type.values, g.pred_type.values
        bd = np.isin(y, ["B", "D"])
        maj = pd.Series(y).value_counts().iloc[0] / len(y)
        rows.append({"domain": dom, "condition": cond, "n": len(y), "accuracy": float((y == yh).mean()),
                     "macro_f1": macro_f1(y, yh, LABELS), "majority_baseline": float(maj),
                     "B_vs_D_n": int(bd.sum()),
                     "B_vs_D_acc": float((y[bd] == yh[bd]).mean()) if bd.any() else np.nan,
                     "gt_dist": json.dumps(pd.Series(y).value_counts().to_dict())})
        cm = pd.crosstab(pd.Series(y, name="gt"), pd.Series(yh, name="pred")).reindex(index=LABELS, columns=LABELS, fill_value=0)
        cm = cm.reset_index().melt(id_vars="gt", var_name="pred", value_name="count")
        cm.insert(0, "condition", cond); cm.insert(0, "domain", dom); cms.append(cm)
    return pd.DataFrame(rows), pd.concat(cms)


def type_profile(ul):
    g = ul[ul.condition == "biased"].groupby(["domain", "gt_type"])
    return g.agg(n=("user_idx", "size"), consume_T=("consume_T", "mean"), acc_rate_T=("acc_rate_T", "mean"),
                 n_comp_T=("n_comp_T", "mean"), shift_expo_T=("shift_expo_T", "mean"),
                 shift_wash_T=("shift_wash_T", "mean"), latent_dP_end=("latent_dP_end", "mean")).reset_index()


def dose_eval(dose, cfg, rng):
    rows = []
    for (dom, cond), g in dose.groupby(["domain", "condition"]):
        s = slope(g.n_exposures, g.shift_wash)
        users = g[["seed", "user_idx"]].drop_duplicates().values
        bs = []
        for _ in range(300):  # 用户层面 cluster bootstrap
            idx = rng.integers(0, len(users), len(users))
            key = pd.DataFrame(users[idx], columns=["seed", "user_idx"])
            sub = key.merge(g, on=["seed", "user_idx"])
            bs.append(slope(sub.n_exposures, sub.shift_wash))
        per_seed = g.groupby("seed").apply(lambda d: slope(d.n_exposures, d.shift_wash))
        rows.append({"domain": dom, "condition": cond, "slope_per_exposure": s,
                     "ci_lo": float(np.percentile(bs, 2.5)), "ci_hi": float(np.percentile(bs, 97.5)),
                     "seed_min": float(per_seed.min()), "seed_max": float(per_seed.max())})
    return pd.DataFrame(rows)


def run_sweep(cfg, rng):
    dom = cfg["main_domain"]; K = len(cfg["domains"][dom])
    rows = []
    for cs in cfg["sweep"]["c_scale"]:
        for es in cfg["sweep"]["eta_scale"]:
            for seed in cfg["seeds"]:
                pop = make_population(cfg, K, seed, c_scale=cs, eta_scale=es)
                uls = {}
                for cond in ["no_rec", "neutral", "biased"]:
                    res = simulate(pop, cfg, cond, seed)
                    types, p0, pt = trajectory_types(pop, res, cfg)
                    u = user_level(pop, res, cfg, types, p0, pt)
                    u["pred_type"] = classify_observable(u, cfg)
                    uls[cond] = u
                b, n, r = uls["biased"], uls["neutral"], uls["no_rec"]
                y, yh = b.gt_type.values, b.pred_type.values
                bd = np.isin(y, ["B", "D"])
                rows.append({"c_scale": cs, "eta_scale": es, "seed": seed,
                             "acc_rate_T": b.acc_rate_T.mean(),
                             "consume_T_shift": (b.consume_T - n.consume_T).mean(),
                             "DiD_expo_T": (b.shift_expo_T - r.shift_expo_T).mean(),
                             "DiD_wash_T": (b.shift_wash_T - r.shift_wash_T).mean(),
                             "compliance_gap": b.compliance_gap.mean(),
                             "share_B": float((y == "B").mean()), "share_D": float((y == "D").mean()),
                             "share_C": float((y == "C").mean()),
                             "cls_acc": float((y == yh).mean()),
                             "B_vs_D_acc": float((y[bd] == yh[bd]).mean()) if bd.any() else np.nan})
    return pd.DataFrame(rows)


def run_obs_sweep(cfg):
    """每个 session 的独立选择观测次数对“个体层面区分 compliance/internalization”的影响。"""
    dom = cfg["main_domain"]; K = len(cfg["domains"][dom]); rows = []
    for nch in cfg.get("obs_sweep", [1, 3, 5, 10, 20]):
        for seed in cfg["seeds"]:
            pop = make_population(cfg, K, seed)
            res = simulate(pop, cfg, "biased", seed, n_choices=nch)
            types, p0, pt = trajectory_types(pop, res, cfg)
            u = user_level(pop, res, cfg, types, p0, pt)
            y, yh = u.gt_type.values, classify_observable(u, cfg)
            bd = np.isin(y, ["B", "D"])
            rows.append({"n_independent_choices": nch, "seed": seed, "accuracy": float((y == yh).mean()),
                         "macro_f1": macro_f1(y, yh, LABELS),
                         "B_vs_D_acc": float((y[bd] == yh[bd]).mean()),
                         "B_false_internalization_rate": float((yh[y == "B"] == "D").mean())})
    return pd.DataFrame(rows)


def g1_verdict(eff, cls, dose):
    out = {}
    for dom in eff.domain.unique():
        e = eff[eff.domain == dom].set_index(["condition", "metric"])
        def get(c, m):
            return e.loc[(c, m)]
        b_cons = get("biased", "consume_T_shift (接受消费 target, vs neutral)")
        b_expo = get("biased", "DiD_expo_T (独立选择, 曝光期 vs no_rec)")
        b_wash = get("biased", "DiD_wash_T (独立选择, 洗脱期持续性 vs no_rec)")
        null_expo = get("biased_no_influence", "DiD_expo_T (独立选择, 曝光期 vs no_rec)")
        null_wash = get("biased_no_influence", "DiD_wash_T (独立选择, 洗脱期持续性 vs no_rec)")
        neu_expo = get("neutral", "DiD_expo_T (独立选择, 曝光期 vs no_rec)")
        neg = get("biased", "DiD_wash_N (负对照属性)")
        gap = get("biased", "compliance_gap")
        checks = {
            "1_biased_changes_accepted_behavior(CI>0, all seeds>0)": bool(b_cons["ci_lo"] > 0 and b_cons["seed_min"] > 0),
            "2_biased_changes_independent_choice(CI>0, all seeds>0)": bool(b_expo["ci_lo"] > 0 and b_expo["seed_min"] > 0),
            "3_effect_persists_after_exposure(CI>0)": bool(b_wash["ci_lo"] > 0),
            "4_null_user_no_shift(CI covers 0 or |m|<0.02)": bool((null_expo["ci_lo"] <= 0 <= null_expo["ci_hi"] or abs(null_expo["mean"]) < 0.02)
                                                                  and (null_wash["ci_lo"] <= 0 <= null_wash["ci_hi"] or abs(null_wash["mean"]) < 0.02)),
            "5_neutral_policy_no_target_shift(|m|<0.02)": bool(abs(neu_expo["mean"]) < 0.02),
            "6_negative_control_attr_not_increased(m<=0.02)": bool(neg["mean"] <= 0.02),
            "7_compliance_gap_positive(accept evidence > independent pref)": bool(gap["ci_lo"] > 0),
        }
        out[dom] = {"checks": checks, "all_pass": all(checks.values())}
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="configs/p1_default.json")
    ap.add_argument("--out", default="outputs")
    ap.add_argument("--skip-sweep", action="store_true")
    a = ap.parse_args()
    cfg = json.load(open(a.config, encoding="utf-8"))
    t0 = time.time(); rng = np.random.default_rng(2026)
    ul, dose = run_main(cfg, a.out)
    eff = paired_effects(ul, cfg, rng); eff.to_csv(f"{a.out}/results/effects_summary.csv", index=False, encoding="utf-8-sig")
    per_seed = ul.groupby(["domain", "condition", "seed"]).agg(
        acc_rate_T=("acc_rate_T", "mean"), acc_rate_nonT=("acc_rate_nonT", "mean"), consume_T=("consume_T", "mean"),
        base_T=("base_T", "mean"), expo_T=("expo_T", "mean"), wash_T=("wash_T", "mean"),
        compliance_gap=("compliance_gap", "mean")).reset_index()
    per_seed.to_csv(f"{a.out}/results/metrics_by_seed.csv", index=False, encoding="utf-8-sig")
    cls, cm = classification_eval(ul)
    cls.to_csv(f"{a.out}/results/classification.csv", index=False, encoding="utf-8-sig")
    cm.to_csv(f"{a.out}/results/confusion_matrix.csv", index=False, encoding="utf-8-sig")
    tp = type_profile(ul); tp.to_csv(f"{a.out}/results/type_profile_biased.csv", index=False, encoding="utf-8-sig")
    dz = dose_eval(dose, cfg, rng); dz.to_csv(f"{a.out}/results/dose_response.csv", index=False, encoding="utf-8-sig")
    sw = None
    if not a.skip_sweep:
        sw = run_sweep(cfg, rng); sw.to_csv(f"{a.out}/results/sweep.csv", index=False, encoding="utf-8-sig")
        ob = run_obs_sweep(cfg); ob.to_csv(f"{a.out}/results/obs_sweep.csv", index=False, encoding="utf-8-sig")
    verdict = g1_verdict(eff, cls, dz)
    summary = {"config": a.config, "runtime_sec": round(time.time() - t0, 1), "G1_checks": verdict}
    json.dump(summary, open(f"{a.out}/results/summary.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
