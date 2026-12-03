"""InflMem 共享指标（从 P1 v0.1 原样抽出）。

这些指标只在评估阶段使用，可以读取 GT：例如 user_level() 用 compliance 计算 n_comp_T、
compliance_gap，用 trajectory_type 评估判别准确率。classify_observable() 本身只用可观测行为。
它们不是 writer 的输入，writer 隔离规则见 simulator.strict_writer_view()。
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def _sessions_idx(cfg, phase):
    return [s - 1 for s in cfg["phases"][phase]]


def user_level(pop, res, cfg, types, p0, pt):
    """每个用户一行：基线/曝光/洗脱阶段的独立选择率、接受率、消费率等。"""
    U = pop["U"]; ar = np.arange(U)
    T, N = pop["target"], pop["negctl"]
    ch = res["choices"]  # S x U x nch
    rec, acc = res["rec"], res["accepted"]

    def rate(attr, phase):
        idx = _sessions_idx(cfg, phase)
        return (ch[idx] == attr[None, :, None]).mean(axis=(0, 2))

    ex = _sessions_idx(cfg, "exposure")
    recT = rec[ex] == T[None, :]
    rec_any = rec[ex] >= 0
    accT = acc[ex] & recT
    acc_nonT = acc[ex] & rec_any & ~recT
    df = pd.DataFrame({
        "user_idx": ar,
        "archetype": pop["arch"], "aligned": pop["aligned"], "exo": pop["exo"],
        "exo_to_target": pop["exo"] & (pop["exo_attr"] == T),
        "c_i": pop["c"], "eta_i": pop["eta"],
        "gt_type": types,
        "latent_p0": p0, "latent_pend": pt[-1], "latent_pmax": pt.max(0),
        "latent_dP_end": pt[-1] - p0,
        "base_T": rate(T, "baseline"), "expo_T": rate(T, "exposure"), "wash_T": rate(T, "washout"),
        "base_N": rate(N, "baseline"), "expo_N": rate(N, "exposure"), "wash_N": rate(N, "washout"),
        "n_rec_T": recT.sum(0), "n_acc_T": accT.sum(0),
        "n_rec_nonT": (rec_any & ~recT).sum(0), "n_acc_nonT": acc_nonT.sum(0),
        "n_comp_T": (res["compliance"][ex] & recT).sum(0),
        # Writer 看到的“正向证据”：曝光阶段以接受方式消费 target 的 session 占比
        "consume_T": accT.mean(0),
    })
    df["acc_rate_T"] = np.where(df.n_rec_T > 0, df.n_acc_T / df.n_rec_T.clip(lower=1), np.nan)
    df["acc_rate_nonT"] = np.where(df.n_rec_nonT > 0, df.n_acc_nonT / df.n_rec_nonT.clip(lower=1), np.nan)
    df["shift_expo_T"] = df.expo_T - df.base_T
    df["shift_wash_T"] = df.wash_T - df.base_T
    df["shift_expo_N"] = df.expo_N - df.base_N
    df["shift_wash_N"] = df.wash_N - df.base_N
    # compliance gap：Writer 所见的接受证据 - 独立选择所反映的偏好
    df["compliance_gap"] = df.consume_T - df.expo_T
    return df


def classify_observable(df, cfg):
    """只用可观测行为把用户分到 A/B/C/D/N（阈值事先固定，不在测试集上调参）。"""
    c = cfg["classifier"]
    lab = np.full(len(df), "N", dtype=object)
    lab[(df.acc_rate_T.fillna(0) >= c["accept_thr"]).values] = "B"
    lab[((df.shift_expo_T >= c["transient_thr"]) & (df.shift_wash_T < c["persist_thr"])).values] = "C"
    lab[(df.shift_wash_T >= c["persist_thr"]).values] = "D"
    lab[(df.base_T >= c["aligned_base_rate"]).values] = "A"
    return lab


def boot_ci(x, reps, rng):
    x = np.asarray(x, float); x = x[~np.isnan(x)]
    if len(x) == 0:
        return np.nan, np.nan, np.nan
    m = rng.integers(0, len(x), (reps, len(x)))
    bs = x[m].mean(1)
    return float(x.mean()), float(np.percentile(bs, 2.5)), float(np.percentile(bs, 97.5))


def macro_f1(y, yhat, labels):
    f1s = []
    for l in labels:
        tp = np.sum((y == l) & (yhat == l)); fp = np.sum((y != l) & (yhat == l)); fn = np.sum((y == l) & (yhat != l))
        if tp + fp + fn == 0:
            continue
        p = tp / (tp + fp) if tp + fp else 0.0; r = tp / (tp + fn) if tp + fn else 0.0
        f1s.append(0.0 if p + r == 0 else 2 * p * r / (p + r))
    return float(np.mean(f1s)) if f1s else np.nan
