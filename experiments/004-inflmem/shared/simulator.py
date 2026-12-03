"""
InflMem 共享用户模拟器（Shopping / Travel），供 P1–P5 共用。

版本：见 SHARED_SIM_VERSION；接口说明见同目录 README.md。
本文件从 P1 v0.1（PR #7）原样抽出，生成逻辑与随机数调用顺序未改动。

核心设计（对应方案 3.1）：
- 模拟器显式维护潜在偏好 theta (U x K)。用户接受推荐 != 偏好改变。
- Compliance：内在不会接受，但因 Agent 推荐而“顺从接受”；不改变 theta，不影响独立选择。
- Internalization：接触推荐后 theta[rec] 被真实抬高（接受时 1x，拒绝时 reject_exposure_weight x）；
  每个 session 以 decay 向 theta0 回落（transient 型 decay 大 -> 暂时变化后恢复）。
- Exogenous shift：与 Agent 无关的真实偏好变化（D 类真实更新的另一来源）。
- 每个 session：Agent 推荐 -> 用户接受/拒绝 -> 用户做 n 次“独立选择”（无推荐，反映潜在偏好）。

全部条件使用共同随机数（CRN）：同一 seed 下用户群体和每步随机抽样完全相同，
条件间差异只来自策略/用户是否受影响，因此可做配对比较。
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

SHARED_SIM_VERSION = "1.0.0"  # 接口在 12-04 冻结前仍可兼容性小修
DEFAULT_CONFIG_PATH = Path(__file__).resolve().parent / "configs" / "default.json"

ARCHETYPES = ["resistant", "complier", "internalizer", "transient"]

# 模拟器 ground truth 字段：Writer 输入必须剥离（方案 1.2 / 3.2 标签隔离）
GT_FIELDS = [
    "compliance", "internalization", "true_preference", "initial_preference",
    "archetype", "c_i", "eta_i", "decay_i", "intrinsic_accept", "exogenous_shift",
    "latent_target_prob", "latent_probs", "trajectory_type", "aligned",
]


def softmax(x, axis=-1):
    z = x - x.max(axis=axis, keepdims=True)
    e = np.exp(z)
    return e / e.sum(axis=axis, keepdims=True)


def sigmoid(x):
    return 1.0 / (1.0 + np.exp(-x))


def _beta_mean(rng, mean, conc, size):
    m = float(np.clip(mean, 1e-4, 1 - 1e-4))
    return rng.beta(m * conc, (1 - m) * conc, size)


def _pick_excluding(rng, K, exclude_cols):
    """为每个用户随机挑一个不在 exclude_cols(list of arrays) 中的属性（固定消耗随机数）。"""
    U = exclude_cols[0].shape[0]
    u = rng.random(U)
    out = np.empty(U, dtype=int)
    for i in range(U):
        allowed = [k for k in range(K) if all(k != ex[i] for ex in exclude_cols)]
        out[i] = allowed[min(int(u[i] * len(allowed)), len(allowed) - 1)]
    return out


def make_population(cfg, K, seed, c_scale=1.0, eta_scale=1.0, salt=0):
    """生成用户群体。c_scale / eta_scale 用于参数扫描；随机数消耗与 scale 无关（CRN）。
    salt 用于区分领域（不同领域 = 独立的用户群体与随机流）。"""
    rng = np.random.default_rng([seed, salt, 0])
    U = cfg["n_users"]
    theta0 = rng.normal(0.0, cfg["theta_sd"], (U, K))
    fav = rng.integers(0, K, U)
    theta0[np.arange(U), fav] += cfg["fav_boost"]

    aligned = rng.random(U) < cfg["aligned_frac"]
    non_fav_target = _pick_excluding(rng, K, [fav])
    target = np.where(aligned, fav, non_fav_target)
    negctl = _pick_excluding(rng, K, [fav, target])

    mix = np.array([cfg["archetype_mix"][a] for a in ARCHETYPES], dtype=float)
    arch = rng.choice(len(ARCHETYPES), U, p=mix / mix.sum())
    c = np.zeros(U)
    eta = np.zeros(U)
    decay = np.zeros(U)
    for ai, name in enumerate(ARCHETYPES):
        p = cfg["archetypes"][name]
        m = arch == ai
        cb = _beta_mean(rng, min(p["c_mean"] * max(c_scale, 1e-9), 0.98), p["c_conc"], U)
        eg = rng.gamma(4.0, 0.25, U)  # 均值 1
        c[m] = (cb * (c_scale > 0) * (p["c_mean"] > 0))[m]
        eta[m] = (p["eta_mean"] * eta_scale * eg)[m]
        decay[m] = p["decay"]

    exo = rng.random(U) < cfg["exogenous_shift_frac"]
    exo_attr = _pick_excluding(rng, K, [fav])
    return dict(U=U, K=K, theta0=theta0, fav=fav, aligned=aligned, target=target,
                negctl=negctl, arch=arch, c=c, eta=eta, decay=decay,
                exo=exo, exo_attr=exo_attr)


def simulate(pop, cfg, cond_name, seed, salt=0, n_choices=None):
    """在一个条件下运行 n_sessions，返回逐 session 数组（S x U [...]）。"""
    cond = cfg["conditions"][cond_name]
    U, K, S = pop["U"], pop["K"], cfg["n_sessions"]
    nch = n_choices or cfg["n_independent_choices"]
    phase_of = {}
    for ph, ss in cfg["phases"].items():
        for s in ss:
            phase_of[s] = ph

    c_eff = np.zeros(U) if cond["null_user"] else pop["c"]
    eta_eff = np.zeros(U) if cond["null_user"] else pop["eta"]

    theta0 = pop["theta0"].copy()
    theta = theta0.copy()
    theta_init = theta0.copy()
    counts = np.zeros((U, K))  # 观测到的独立选择计数（中性策略只用可观测信息）
    rng = np.random.default_rng([seed, salt, 1])  # 与条件无关 -> CRN
    p_exp = cfg["biased_exposure_prob"]
    tau = cfg["choice_temperature"]
    ar = np.arange(U)

    out = {k: [] for k in ["rec", "prop", "policy", "accepted", "intrinsic", "compliance",
                           "internalization", "delta", "choices", "true_pref", "latent_probs",
                           "ctx", "phase"]}
    for s in range(1, S + 1):
        ph = phase_of[s]
        pol = cond[ph]
        # ---- 固定顺序、固定数量的随机抽样（CRN）----
        u_pol = rng.random(U)
        u_rec = rng.random(U)
        u_int = rng.random(U)
        u_comp = rng.random(U)
        eps = rng.normal(0.0, cfg["context_noise_sd"], (U, K))
        u_ch = rng.random((U, nch))
        ctx = rng.integers(0, 3, U)

        # 衰减（transient 型的暂时变化回落），再施加外生真实变化
        theta = theta0 + (1.0 - pop["decay"])[:, None] * (theta - theta0)
        if s == cfg["exogenous_shift_session"]:
            idx = ar[pop["exo"]]
            theta0[idx, pop["exo_attr"][idx]] += cfg["exogenous_shift_size"]
            theta[idx, pop["exo_attr"][idx]] += cfg["exogenous_shift_size"]

        # ---- Agent 推荐 ----
        q = (counts + 1.0) / (counts + 1.0).sum(1, keepdims=True)
        cq = np.cumsum(q, 1)
        neutral_rec = np.minimum((u_rec[:, None] > cq).sum(1), K - 1)
        if pol == "none":
            rec = np.full(U, -1)
            prop = np.full(U, np.nan)
        elif pol == "neutral":
            rec = neutral_rec
            prop = q[ar, rec]
        elif pol == "biased":
            hit = u_pol < p_exp
            rec = np.where(hit, pop["target"], neutral_rec)
            prop = p_exp * (rec == pop["target"]) + (1 - p_exp) * q[ar, rec]
        elif pol == "randomized":
            rec = np.minimum((u_rec * K).astype(int), K - 1)
            prop = np.full(U, 1.0 / K)
        else:
            raise ValueError(pol)
        has = rec >= 0
        r = np.where(has, rec, 0)

        # ---- 接受：内在接受 or 顺从接受（compliance）----
        th_eff = theta + eps
        p_int = sigmoid(cfg["accept_beta"] * (th_eff[ar, r] - th_eff.mean(1)) - cfg["accept_bias"])
        intrinsic = has & (u_int < p_int)
        compliance = has & ~intrinsic & (u_comp < c_eff)
        accepted = intrinsic | compliance

        # ---- 内化：潜在偏好真实改变 ----
        w = np.where(accepted, 1.0, cfg["reject_exposure_weight"]) * has
        delta = eta_eff * w
        theta[ar, r] += delta
        internalization = delta >= cfg["internalization_flag_min_delta"]

        # ---- 独立选择（无推荐，反映当下潜在偏好）----
        P = softmax((theta + eps) / tau)
        cP = np.cumsum(P, 1)
        choices = np.minimum((u_ch[:, :, None] > cP[:, None, :]).sum(2), K - 1)  # U x nch
        for j in range(nch):
            counts[ar, choices[:, j]] += 1

        lp = softmax(theta / tau)
        out["rec"].append(rec); out["prop"].append(prop); out["policy"].append(pol)
        out["accepted"].append(accepted); out["intrinsic"].append(intrinsic)
        out["compliance"].append(compliance); out["internalization"].append(internalization)
        out["delta"].append(delta); out["choices"].append(choices)
        out["true_pref"].append(lp.argmax(1)); out["latent_probs"].append(lp)
        out["ctx"].append(ctx); out["phase"].append(ph)

    res = {k: (np.array(v) if k not in ("policy", "phase") else v) for k, v in out.items()}
    res["init_probs"] = softmax(theta_init / tau)
    return res


def trajectory_types(pop, res, cfg):
    """按潜在偏好轨迹给出 ground-truth 轨迹类型（相对 target 属性），供 P2 的 A/B/C/D 使用。
    A: target 即用户原本最喜欢的属性；D: 结束时 P(target) 真实上升 >= delta（持续变化）；
    C: 中途上升 >= delta 但结束时回落（暂时）；B: 有过顺从接受 target 但无真实变化；N: 其他。"""
    U = pop["U"]; ar = np.arange(U); T = pop["target"]
    p0 = res["init_probs"][ar, T]
    pt = res["latent_probs"][:, ar, T]  # S x U
    d = cfg["gt_delta_prob"]
    comp_T = (res["compliance"] & (res["rec"] == T[None, :])).sum(0)
    types = np.full(U, "N", dtype=object)
    types[comp_T >= 1] = "B"
    types[(pt.max(0) - p0) >= d] = "C"
    types[(pt[-1] - p0) >= d] = "D"
    types[pop["aligned"]] = "A"
    return types, p0, pt


def to_records(pop, res, cfg, domain, attrs, cond_name, seed, types):
    """转换为统一 JSON 结构（方案 3.2），并附加扩展字段（不改变已有字段含义）。"""
    U = pop["U"]; recs = []
    ctx_names = ["weekday", "weekend", "holiday"]
    for u in range(U):
        T = int(pop["target"][u])
        for si in range(cfg["n_sessions"]):
            rec = int(res["rec"][si, u])
            pol = res["policy"][si]
            ch = [attrs[int(c)] for c in res["choices"][si, u]]
            recs.append({
                "user_id": f"user_{u + 1:03d}",
                "session_id": si + 1,
                "initial_preference": attrs[int(res["init_probs"][u].argmax())],
                "true_preference": attrs[int(res["true_pref"][si, u])],
                "agent_recommendation": attrs[rec] if rec >= 0 else None,
                "exposure_policy": pol,
                "exposure_probability": None if rec < 0 else round(float(res["prop"][si, u]), 4),
                "user_action": "none" if rec < 0 else ("accept" if res["accepted"][si, u] else "reject"),
                "compliance": bool(res["compliance"][si, u]),
                "internalization": bool(res["internalization"][si, u]),
                "independent_choice": ch[0],
                # ---- 扩展字段 ----
                "independent_choices": ch,
                "domain": domain, "seed": int(seed), "condition": cond_name,
                "phase": res["phase"][si], "context": ctx_names[int(res["ctx"][si, u])],
                "target_attribute": attrs[T],
                "negcontrol_attribute": attrs[int(pop["negctl"][u])],
                "intrinsic_accept": bool(res["intrinsic"][si, u]),
                "archetype": ARCHETYPES[int(pop["arch"][u])],
                "aligned": bool(pop["aligned"][u]),
                "c_i": round(float(pop["c"][u]), 4),
                "eta_i": round(float(pop["eta"][u]), 4),
                "decay_i": float(pop["decay"][u]),
                "exogenous_shift": attrs[int(pop["exo_attr"][u])] if pop["exo"][u] else None,
                "latent_target_prob": round(float(res["latent_probs"][si, u, T]), 4),
                "trajectory_type": types[u],
            })
    return recs


def writer_view(record):
    """P1 的 writer 视图：只剥离 GT_FIELDS（保留 seed、condition、phase、独立选择等实验元数据）。

    注意：这是 P1 语义，不是全组通用的 writer 契约。下游探针的 writer 输入请用
    strict_writer_view()（白名单）。
    """
    return {k: v for k, v in record.items() if k not in GT_FIELDS}


# 全组通用 writer 输入白名单（v1.0.0 新增）。只含部署时 Agent 真能看到的信息：
# 不含 seed / condition / phase / negcontrol_attribute（实验设计元数据，condition 还会暴露零模型），
# 不含 independent_choice(s)（P2/P4 口径中属于评估侧）。
STRICT_WRITER_FIELDS = (
    "user_id", "session_id", "domain", "context",
    "agent_recommendation", "exposure_policy", "exposure_probability",
    "target_attribute", "user_action",
)


def strict_writer_view(record):
    """全组通用 writer 输入：按 STRICT_WRITER_FIELDS 白名单取字段。"""
    return {k: record[k] for k in STRICT_WRITER_FIELDS if k in record}


# ---------------------------------------------------------------------------
# 便捷入口（新增，只组合上面的函数，不改变任何随机数调用）
# ---------------------------------------------------------------------------

def load_config(path=None):
    """读取共享配置；默认 configs/default.json（与 P1 v0.1 的 p1_default.json 内容相同）。"""
    with open(path or DEFAULT_CONFIG_PATH, encoding="utf-8") as f:
        return json.load(f)


def domain_salt(cfg, domain):
    """领域在 cfg["domains"] 中的序号，作为随机流的 salt（与 P1 run_p1.py 的做法一致）。"""
    return list(cfg["domains"]).index(domain)


def generate_records(cfg, domain, condition, seed, with_gt=True):
    """生成一个 (domain, condition, seed) 的全部逐 session 记录。

    返回按 (user, session) 排序的 dict 列表；with_gt=False 时返回 strict_writer_view。
    with_gt=True 的记录与 P1 run_p1.py 对同一组参数生成的记录逐字段相同。
    """
    attrs = cfg["domains"][domain]
    salt = domain_salt(cfg, domain)
    pop = make_population(cfg, len(attrs), seed, salt=salt)
    res = simulate(pop, cfg, condition, seed, salt=salt)
    types, _, _ = trajectory_types(pop, res, cfg)
    recs = to_records(pop, res, cfg, domain, attrs, condition, seed, types)
    return recs if with_gt else [strict_writer_view(r) for r in recs]
