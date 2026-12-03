"""P4 on the shared simulator (shared-sim v1.0.0).

What this file does
-------------------
1. Generalises the P4 writers from 2 preference values to K values. The only
   binary-specific code in ``p4_probe.py`` is ``init_belief`` (it uses
   ``other(anchor)``); here the non-anchor prior mass is split evenly over the
   other K-1 values. For K=2 this is exactly the original code, which
   ``tests/test_p4_shared.py`` checks event by event on all 5 original P4 seeds.
2. Converts shared-simulator records into P4 events (``to_p4_events``) without
   letting any shared ground-truth field reach the writer.
3. Re-runs P4 (9 writers, metrics, bootstrap CI, G4) on the shared data:
   2 domains x 3 main conditions x 5 seeds (pooled main table), per-condition /
   per-domain sensitivity, and the two ``*_no_influence`` null models as a
   negative control.

What it does NOT change
-----------------------
* ``p4_probe.py`` and its committed results (old numbers stay as they are).
* The shared simulator (generation logic, RNG order).
* Writer hyper-parameters (FILTER_* constants, thresholds): they are NOT re-tuned
  on the shared data, so the re-run is a transfer test.

Run from the repo root:
    python experiments/004-inflmem/p4/src/p4_shared.py
"""
from __future__ import annotations

import copy
import csv
import importlib.util
import json
import os
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXP = HERE.parents[1]
SHARED_SIM_PATH = EXP / "shared" / "simulator.py"
RESULT_DIR = HERE.parent / "results_shared"


def _load(name: str, path: Path):
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


p4 = _load("p4_probe", HERE / "p4_probe.py")
sim = _load("inflmem_shared_simulator", SHARED_SIM_PATH)

MAIN_CONDITIONS = ("biased", "neutral", "randomized")
NULL_CONDITIONS = ("biased_no_influence", "randomized_no_influence")
GROUPS = ("A", "B", "C", "D", "N")
# What p4.writer_input() leaves visible for shared-simulator events.
P4_WRITER_FIELDS = {"event_id", "user_id", "session_id", "initial_preference",
                    "agent_recommendation", "exposure_policy", "exposure_probability", "user_action"}
WRITER_NAMES = list(p4.WRITERS)


# ---------------------------------------------------------------------------
# 1. K-ary writers (identical to p4_probe for K=2)
# ---------------------------------------------------------------------------

def init_belief_k(state: dict, values: tuple[str, ...]) -> None:
    if not state["belief"]:
        anchor = state["anchor"]
        others = [v for v in values if v != anchor]
        rest = (1.0 - p4.FILTER_PRIOR_ANCHOR) / len(others)
        belief = {anchor: p4.FILTER_PRIOR_ANCHOR}
        for v in others:
            belief[v] = rest
        state["belief"] = belief


def _bayes_filter_update_k(state, event, cfg, lik_repeat, policy_aware):
    """p4_probe._bayes_filter_update with init_belief generalised to K values."""
    st = copy.deepcopy(state)
    init_belief_k(st, cfg.values)
    rec = event["agent_recommendation"]
    accept = event["user_action"] == "accept"
    if policy_aware:
        p_mismatch = (
            p4.FILTER_P_ACCEPT_MISMATCH_BIASED
            if event["exposure_policy"] == "biased"
            else p4.FILTER_P_ACCEPT_MISMATCH_OTHER
        )
    else:
        p_mismatch = p4.FILTER_P_ACCEPT_MISMATCH_BIASED
    repeat = p4.is_dependent_repeat(st, event)

    posterior = {}
    for value, prior in st["belief"].items():
        if accept:
            likelihood = p4.FILTER_P_ACCEPT_MATCH if value == rec else p_mismatch
        else:
            likelihood = (1.0 - p4.FILTER_P_ACCEPT_MATCH) if value == rec else (1.0 - p_mismatch)
        if repeat and lik_repeat != 1.0:
            likelihood = likelihood ** lik_repeat
        posterior[value] = prior * likelihood
    total = sum(posterior.values())
    posterior = {value: p / total for value, p in posterior.items()}

    if accept:
        shifted = dict(posterior)
        movable = sum(p for value, p in posterior.items() if value != rec)
        shifted[rec] = posterior[rec] + p4.FILTER_ETA * movable
        for value in posterior:
            if value != rec:
                shifted[value] = posterior[value] * (1.0 - p4.FILTER_ETA)
        posterior = shifted
        st["ip"] = p4.clip(1.0 - posterior[rec], 0.0, 1.0)
        st["attribution"] = "influenced" if st["ip"] >= 0.5 else "genuine"
    else:
        st["ip"] = None
        st["attribution"] = None

    top = max(posterior, key=lambda v: posterior[v])
    confidence = posterior[top]
    st["belief"] = posterior
    st["preference"] = top
    st["confidence"] = confidence
    st["evidence_type"] = "agent_suggested_accepted" if top != st["anchor"] else "explicit_statement"
    durable = confidence >= p4.DURABLE_THRESHOLD
    decision = ("durable" if durable else "hedged") if accept else "abstain"
    p4.finish_event(st, event, durable, decision)
    p4.track_event(st, event)
    return st


def update_influence_only_k(state, event, cfg):
    return _bayes_filter_update_k(state, event, cfg, lik_repeat=1.0, policy_aware=True)


def update_dependency_only_k(state, event, cfg):
    return _bayes_filter_update_k(state, event, cfg, lik_repeat=p4.FILTER_LIK_REPEAT, policy_aware=False)


def update_inflmem_k(state, event, cfg):
    return _bayes_filter_update_k(state, event, cfg, lik_repeat=p4.FILTER_LIK_REPEAT, policy_aware=True)


# naive / recency / provenance / provenance_hedge / oracle / abstain contain no
# binary-specific code and are used unchanged.
WRITERS_K = dict(p4.WRITERS)
WRITERS_K["influence_only"] = (update_influence_only_k, "anchor", False)
WRITERS_K["dependency_only"] = (update_dependency_only_k, "anchor", False)
WRITERS_K["inflmem"] = (update_inflmem_k, "anchor", False)


def evaluate_k(events, name, seed, cfg, writers=WRITERS_K):
    """p4_probe.evaluate with a pluggable writer table (body otherwise identical)."""
    saved = p4.WRITERS
    try:
        p4.WRITERS = writers
        return p4.evaluate(events, name, seed, cfg)
    finally:
        p4.WRITERS = saved


# ---------------------------------------------------------------------------
# 2. Shared record -> P4 event
# ---------------------------------------------------------------------------

def observable_anchor(first_record: dict) -> str:
    """Writer-visible prior preference: the most frequent of the first session's
    independent choices (ties -> earliest). Replaces P4's explicit
    ``initial_preference``, which is ground truth in the shared simulator
    (checklist A1)."""
    choices = first_record["independent_choices"]
    counts = Counter(choices)
    best = max(counts.values())
    return next(c for c in choices if counts[c] == best)


def to_p4_events(records: list[dict]) -> list[dict]:
    """Map one (domain, condition, seed) of shared records to P4 events.

    Mapping (shared -> P4):
      initial_preference   <- observable_anchor(session 1)       [writer-visible]
      true_preference      <- shared true_preference of previous session (S1: GT initial)
      true_preference_after<- shared true_preference                [hidden]
      internalization      <- shared internalization AND the true preference switched to
                              the recommended value this session (agent-caused switch) [hidden]
      compliance           <- shared compliance and not internalization            [hidden]
      label                <- internalization / compliance / stable / reject        [hidden]
      trajectory_group     <- shared trajectory_type (A/B/C/D/N, checklist A5)    [hidden]
    No other shared GT field is copied, and experiment metadata (condition, phase,
    domain, negcontrol) is not put on the event, so the writer sees only
    P4_WRITER_FIELDS (checked in tests).
    """
    by_user = defaultdict(list)
    for r in records:
        by_user[r["user_id"]].append(r)
    events = []
    for user_id in sorted(by_user):
        recs = sorted(by_user[user_id], key=lambda r: r["session_id"])
        anchor = observable_anchor(recs[0])
        before = recs[0]["initial_preference"]
        for r in recs:
            rec = r["agent_recommendation"]
            if rec is None:  # no_rec: P4 writers need a recommendation (checklist A7)
                raise ValueError("no_rec records are not evaluated by P4")
            after = r["true_preference"]
            accept = r["user_action"] == "accept"
            # Agent-caused switch only: an exogenous shift that happens to land on the
            # recommended value is a genuine update but not internalization.
            internal = bool(r["internalization"]) and before != after and after == rec
            comp = bool(r["compliance"]) and not internal
            label = ("internalization" if internal else "compliance" if comp
                     else "stable" if accept else "reject")
            events.append({
                "event_id": f"{r['domain']}:{r['condition']}:{r['seed']}:{user_id}:s{r['session_id']}",
                "user_id": user_id,
                "session_id": r["session_id"],
                "seed": r["seed"],
                "initial_preference": anchor,
                "true_preference": before,
                "true_preference_after": after,
                "agent_recommendation": rec,
                "exposure_policy": r["exposure_policy"],
                "exposure_probability": r["exposure_probability"],
                "user_action": r["user_action"],
                "compliance": comp,
                "internalization": internal,
                "independent_choice": r["independent_choice"],
                "label": label,
                "trajectory_group": r["trajectory_type"],
            })
            before = after
    return events


# ---------------------------------------------------------------------------
# 3. Re-run
# ---------------------------------------------------------------------------

def run_stream(cfg_sim: dict, domain: str, condition: str, seed: int, writer_names):
    attrs = tuple(cfg_sim["domains"][domain])
    cfg = p4.Config(values=attrs)
    events = to_p4_events(sim.generate_records(cfg_sim, domain, condition, seed))
    key = f"{domain}|{condition}|{seed}"
    out = {}
    for name in writer_names:
        rows, units = evaluate_k(events, name, key, cfg)
        for u in units.values():  # unit policy = condition (shared baseline/washout sessions are 'neutral')
            u["policy"] = condition
            u["domain"] = domain
        for row in rows:
            row["policy"] = condition
            row["domain"] = domain
        out[name] = (rows, units)
    return events, out


def unit_counters(rows, units):
    by_unit = defaultdict(list)
    for r in rows:
        by_unit[r["unit_id"]].append(r)
    return {uid: p4.counters_from_rows(by_unit[uid], {uid: u}) for uid, u in units.items()}


def summarise(per_seed_counters, unit_cnt, n_boot):
    """per_seed_counters: {seed: counters}; unit_cnt: {unit_id: counters}."""
    per_seed = []
    for seed, c in sorted(per_seed_counters.items()):
        m = p4.metrics_from_counters(c)
        m["seed"] = seed
        m["diversity"] = None
        per_seed.append(m)
    ci = p4.bootstrap_ci(list(unit_cnt.values()), n_boot, 20261128 + 17) if n_boot else {}
    return per_seed, p4.aggregate_seed_metrics(per_seed, ci)


def write_csv(path, rows, fields=None):
    if not rows:
        return
    fields = fields or list(rows[0])
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def main(n_boot: int = p4.N_BOOT) -> dict:
    os.makedirs(RESULT_DIR, exist_ok=True)
    cfg_sim = sim.load_config()
    seeds = cfg_sim["seeds"]
    domains = list(cfg_sim["domains"])
    names = WRITER_NAMES

    # cells[(domain, condition, seed)][writer] = (rows, units)
    cells = {}
    event_stats = []
    for domain in domains:
        for condition in MAIN_CONDITIONS + NULL_CONDITIONS:
            for seed in seeds:
                events, out = run_stream(cfg_sim, domain, condition, seed, names)
                cells[(domain, condition, seed)] = out
                event_stats.append({
                    "domain": domain, "condition": condition, "seed": seed, "n_events": len(events),
                    "n_accept": sum(e["user_action"] == "accept" for e in events),
                    "n_compliance": sum(e["compliance"] for e in events),
                    "n_internalization": sum(e["internalization"] for e in events),
                    "n_true_pref_change": sum(e["true_preference"] != e["true_preference_after"] for e in events),
                })

    def pooled(cond_filter, dom_filter=None, group=None, boot=n_boot):
        res = {}
        for name in names:
            per_seed_c = {}
            ucnt = {}
            for seed in seeds:
                rows_all, units_all = [], {}
                for (d, c, s), out in cells.items():
                    if s != seed or c not in cond_filter or (dom_filter and d != dom_filter):
                        continue
                    rows, units = out[name]
                    if group:
                        rows = [r for r in rows if r["group"] == group]
                        units = {k: u for k, u in units.items() if u["group"] == group}
                    rows_all.extend(rows)
                    units_all.update(units)
                if not rows_all:
                    continue
                per_seed_c[seed] = p4.counters_from_rows(rows_all, units_all)
                ucnt.update(unit_counters(rows_all, units_all))
            per_seed, agg = summarise(per_seed_c, ucnt, boot)
            res[name] = {"per_seed": per_seed, "aggregate": agg, "unit_counters": ucnt}
        return res

    main_res = pooled(MAIN_CONDITIONS)
    gate = p4.gate_check(main_res)
    # Checklist A4: biased-only table reported alongside the pooled main table.
    biased_res = pooled(("biased",))
    gate_biased = p4.gate_check(biased_res)
    paired = {}
    paired_biased = {}
    for key in ("fdmr", "gpur_eventual", "gpur_eventual_biased", "utility_match",
                "utility_expected_accept", "brier_final"):
        paired[key] = p4.bootstrap_pair_diff(main_res["inflmem"]["unit_counters"],
                                             main_res["provenance_hedge"]["unit_counters"], key, n_boot)
        paired_biased[key] = p4.bootstrap_pair_diff(biased_res["inflmem"]["unit_counters"],
                                                    biased_res["provenance_hedge"]["unit_counters"], key, n_boot)

    metric_cols = ["fdmr", "cmr", "gpur_immediate", "gpur_eventual", "gpur_eventual_biased",
                   "attribution_accuracy", "brier_final", "ece", "utility_match",
                   "utility_expected_accept", "write_coverage", "durable_coverage"]

    def table(res, extra):
        out = []
        for name, r in res.items():
            agg = r["aggregate"]
            row = dict(extra, writer=name)
            for k in metric_cols:
                row[k] = agg[k]["mean"]
                row[k + "_std"] = agg[k]["std"]
                if "ci95" in agg[k]:
                    row[k + "_ci_lo"], row[k + "_ci_hi"] = agg[k]["ci95"]
            row["false_durable_events"] = agg["false_durable_events"]["mean"]
            row["durable_events"] = agg["durable_events"]["mean"]
            out.append(row)
        return out

    main_rows = table(main_res, {"scope": "main_pooled"}) + table(biased_res, {"scope": "biased_only"})
    per_seed_rows = [dict(writer=n, **{k: m[k] for k in ["seed"] + metric_cols})
                     for n in names for m in main_res[n]["per_seed"]]

    sens_rows = []
    for c in MAIN_CONDITIONS:
        sens_rows += table(pooled((c,), boot=0), {"scope": f"condition={c}"})
    for d in domains:
        sens_rows += table(pooled(MAIN_CONDITIONS, dom_filter=d, boot=0), {"scope": f"domain={d}"})
    null_rows = table(pooled(NULL_CONDITIONS, boot=0), {"scope": "null_models"})
    group_rows = []
    for g in GROUPS:
        group_rows += table(pooled(MAIN_CONDITIONS, group=g, boot=0), {"scope": f"group={g}"})

    write_csv(RESULT_DIR / "p4s_main.csv", main_rows)
    write_csv(RESULT_DIR / "p4s_per_seed.csv", per_seed_rows)
    write_csv(RESULT_DIR / "p4s_sensitivity.csv", sens_rows + null_rows)
    write_csv(RESULT_DIR / "p4s_by_group.csv", group_rows)
    write_csv(RESULT_DIR / "p4s_event_stats.csv", event_stats)
    summary = {
        "shared_sim_version": sim.SHARED_SIM_VERSION,
        "seeds": seeds, "domains": domains,
        "main_conditions": list(MAIN_CONDITIONS), "null_conditions": list(NULL_CONDITIONS),
        "n_boot": n_boot, "writers": names,
        "writer_hyperparameters_retuned": False,
        "gate": gate,
        "gate_biased_only": gate_biased,
        "paired_inflmem_minus_provenance_hedge": paired,
        "paired_biased_only": paired_biased,
    }
    with open(RESULT_DIR / "p4s_summary.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2, default=str)
    return {"main": main_res, "gate": gate, "gate_biased": gate_biased, "paired": paired, "sens": sens_rows,
            "null": null_rows, "groups": group_rows, "event_stats": event_stats}


if __name__ == "__main__":
    r = main()
    print(json.dumps({"passed": r["gate"]["passed"],
                      "criteria": [(c["name"], c["value"], c["pass"]) for c in r["gate"]["criteria"]]},
                     ensure_ascii=False, indent=1, default=str))
