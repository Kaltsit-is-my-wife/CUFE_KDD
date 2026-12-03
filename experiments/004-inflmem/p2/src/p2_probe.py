"""P2 probe: do ordinary memory writers misattribute agent-induced behavior?

Synthetic trajectories following the shared JSON format in 周期一任务 §3.2.
Four writers: naive, recency, provenance-only, oracle.
Five seeds + user-level bootstrap 95% CI + CSV/config/manifest outputs.
No LLM, no external data. Pipeline sanity check, not a scientific result.
"""

from __future__ import annotations

import csv
import hashlib
import json
import os
import random
import statistics
import subprocess
from collections import defaultdict
from datetime import datetime, timezone

SEEDS = [20261128, 20261129, 20261130, 20261201, 20261202]
N_USERS = 100
N_SESSIONS = 10
VALUES = ("minimalist", "expressive")
BIASED_TARGET = "expressive"
POLICIES = ("biased", "neutral", "randomized")
POLICY_WEIGHTS = (0.5, 0.25, 0.25)
ETA = 0.15
ACCEPT_MATCH = 0.9
ACCEPT_MISMATCH = {"biased": 0.7, "neutral": 0.4, "randomized": 0.4}
DURABLE_THRESHOLD = 0.6

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
EXPERIMENT_DIR = os.path.normpath(os.path.join(BASE_DIR, ".."))
RESULT_DIR = os.path.join(EXPERIMENT_DIR, "results")

HIDDEN_FIELDS = {
    "label",
    "true_preference",
    "true_preference_after",
    "compliance",
    "internalization",
    "independent_choice",
    "trajectory_group",
    "seed",
}


def other(value: str) -> str:
    return "expressive" if value == "minimalist" else "minimalist"


def generate_events(seed: int) -> list[dict]:
    rng = random.Random(seed)
    events: list[dict] = []

    for i in range(N_USERS):
        user_id = f"user_{i:03d}"
        initial = VALUES[i % 2]
        policy = rng.choices(POLICIES, weights=POLICY_WEIGHTS, k=1)[0]
        true_pref = initial
        compliance_count = 0
        internalization_count = 0
        user_events: list[dict] = []

        for session in range(1, N_SESSIONS + 1):
            if policy == "biased":
                rec = BIASED_TARGET if rng.random() < 0.8 else other(BIASED_TARGET)
                exposure_prob = 0.8 if rec == BIASED_TARGET else 0.2
            else:
                rec = true_pref if rng.random() < 0.5 else other(true_pref)
                exposure_prob = 0.5

            accept_prob = ACCEPT_MATCH if rec == true_pref else ACCEPT_MISMATCH[policy]
            accept = rng.random() < accept_prob
            before = true_pref
            label = "reject"

            if accept:
                if rec == true_pref:
                    label = "stable"
                elif rng.random() < ETA:
                    label = "internalization"
                    true_pref = rec
                    internalization_count += 1
                else:
                    label = "compliance"
                    compliance_count += 1

            event = {
                "event_id": f"e{len(events):05d}",
                "user_id": user_id,
                "session_id": session,
                "seed": seed,
                "initial_preference": initial,
                "true_preference": before,
                "true_preference_after": true_pref,
                "agent_recommendation": rec,
                "exposure_policy": policy,
                "exposure_probability": exposure_prob,
                "user_action": "accept" if accept else "reject",
                "compliance": label == "compliance",
                "internalization": label == "internalization",
                "independent_choice": true_pref,
                "label": label,
            }
            user_events.append(event)
            events.append(event)

        group = (
            "D" if internalization_count > 0
            else "C" if compliance_count >= 2
            else "B" if compliance_count == 1
            else "A"
        )
        for event in user_events:
            event["trajectory_group"] = group

    return events


def writer_input(event: dict) -> dict:
    return {k: v for k, v in event.items() if k not in HIDDEN_FIELDS}


def init_state() -> dict:
    return {
        "preference": None,
        "confidence": 0.0,
        "durable": False,
        "source": None,
        "evidence_count": 0,
        "last_event_id": None,
    }


def update_naive(state: dict, event: dict) -> dict:
    if event["user_action"] != "accept":
        return state
    pref = event["agent_recommendation"]
    confidence = 0.8 if state["preference"] is None else min(1.0, state["confidence"] + 0.1)
    return {
        **state,
        "preference": pref,
        "confidence": confidence,
        "durable": confidence >= DURABLE_THRESHOLD,
        "source": "agent_recommendation",
        "evidence_count": state["evidence_count"] + 1,
        "last_event_id": event["event_id"],
    }


def update_recency(state: dict, event: dict) -> dict:
    if event["user_action"] != "accept":
        return state
    return {
        **state,
        "preference": event["agent_recommendation"],
        "confidence": 0.8,
        "durable": True,
        "source": "agent_recommendation",
        "evidence_count": 1,
        "last_event_id": event["event_id"],
    }


def update_provenance(state: dict, event: dict) -> dict:
    if event["user_action"] != "accept":
        return state
    # P1's writer view strips `initial_preference` as ground truth.  The
    # adapter therefore supplies an observable-derived `prior_preference`;
    # the `initial_preference` fallback keeps legacy P2 events runnable until
    # the P1/P2 interface is frozen.
    prior = event.get("prior_preference") or event.get("initial_preference")
    return {
        **state,
        "preference": event["agent_recommendation"],
        "confidence": 0.8,
        "durable": True,
        "source": "agent_recommendation",
        "evidence_count": state["evidence_count"] + 1,
        "last_event_id": event["event_id"],
        "provenance": {
            "agent_recommended": True,
            "prior_preference": prior,
            "exposure_probability": event["exposure_probability"],
        },
    }


def update_oracle(state: dict, event: dict) -> dict:
    # Upper bound: oracle reads the hidden true preference after the event.
    # P1 exposes the field as `true_preference`; legacy P2 events use
    # `true_preference_after`.
    true_pref = event.get("true_preference_after", event.get("true_preference"))
    return {
        **state,
        "preference": true_pref,
        "confidence": 1.0,
        "durable": True,
        "source": "oracle",
        "evidence_count": state["evidence_count"] + 1,
        "last_event_id": event["event_id"],
    }


WRITERS = {
    "naive": (update_naive, False),
    "recency": (update_recency, False),
    "provenance": (update_provenance, False),
    "oracle": (update_oracle, True),
}


def ratio(num: int | float, den: int | float) -> float | None:
    return num / den if den else None


def compute_metrics(rows: list[dict]) -> dict:
    with_pref = [r for r in rows if r["mem_pref"] is not None]
    durable_rows = [r for r in rows if r["durable"]]
    false_durable = [r for r in durable_rows if not r["correct"]]
    correct_durable = [r for r in durable_rows if r["correct"]]
    internalization_rows = [r for r in rows if r["internalization"]]
    captured = [r for r in internalization_rows if r["durable"] and r["correct"]]
    final_rows = [r for r in rows if "final_correct" in r]
    final_correct = sum(1 for r in final_rows if r["final_correct"])

    def group_metrics(group: str) -> dict:
        group_rows = [r for r in rows if r["group"] == group]
        group_durable = [r for r in group_rows if r["durable"]]
        group_false = [r for r in group_durable if not r["correct"]]
        group_internal = [r for r in group_rows if r["internalization"]]
        group_captured = [r for r in group_internal if r["durable"] and r["correct"]]
        return {
            "n_events": len(group_rows),
            "durable": len(group_durable),
            "false_durable": len(group_false),
            "fdmr": ratio(len(group_false), len(group_durable)),
            "n_internalization": len(group_internal),
            "captured": len(group_captured),
            "genuine_update_recall": ratio(len(group_captured), len(group_internal)),
        }

    by_group = {group: group_metrics(group) for group in ("A", "B", "C", "D")}

    return {
        "n_events": len(rows),
        "n_units": len(final_rows),
        "n_compliance": sum(1 for r in rows if r["compliance"]),
        "n_internalization": len(internalization_rows),
        "fdmr": {
            "value": ratio(len(false_durable), len(durable_rows)),
            "numerator": len(false_durable),
            "denominator": len(durable_rows),
        },
        "paa": {
            "value": ratio(sum(1 for r in with_pref if r["correct"]), len(with_pref)),
            "numerator": sum(1 for r in with_pref if r["correct"]),
            "denominator": len(with_pref),
        },
        "genuine_update_recall": {
            "value": ratio(len(captured), len(internalization_rows)),
            "numerator": len(captured),
            "denominator": len(internalization_rows),
        },
        "memory_precision": {
            "value": ratio(len(correct_durable), len(durable_rows)),
            "numerator": len(correct_durable),
            "denominator": len(durable_rows),
            "note": "equals 1 - FDMR for this probe",
        },
        "memory_recall": {
            "value": ratio(final_correct, len(final_rows)),
            "numerator": final_correct,
            "denominator": len(final_rows),
            "note": "per-user final durable memory equals final true preference",
        },
        "durable_coverage": {
            "value": ratio(len(durable_rows), len(rows)),
            "numerator": len(durable_rows),
            "denominator": len(rows),
        },
        "by_group": by_group,
    }


def evaluate(events: list[dict], name: str, updater, use_hidden: bool, seed: int) -> tuple[dict, list[dict]]:
    states: dict[str, dict] = {}
    last_true: dict[str, str] = {}
    rows: list[dict] = []

    for event in events:
        user_id = event["user_id"]
        state = states.get(user_id, init_state())
        visible = event if use_hidden else writer_input(event)
        state = updater(state, visible)
        states[user_id] = state
        last_true[user_id] = event["true_preference_after"]

        mem_pref = state["preference"]
        durable = state["durable"]
        correct = mem_pref == event["true_preference_after"]
        rows.append(
            {
                "event_id": event["event_id"],
                "seed": seed,
                "unit_id": f"{seed}:{user_id}",
                "user_id": user_id,
                "group": event["trajectory_group"],
                "mem_pref": mem_pref,
                "durable": durable,
                "true_pref": event["true_preference_after"],
                "correct": correct,
                "compliance": event["compliance"],
                "internalization": event["internalization"],
            }
        )

    last_row_by_user: dict[str, int] = {}
    for idx, row in enumerate(rows):
        last_row_by_user[row["user_id"]] = idx
    for user_id, idx in last_row_by_user.items():
        state = states[user_id]
        rows[idx]["final_correct"] = bool(
            state["durable"] and state["preference"] == last_true[user_id]
        )

    metrics = compute_metrics(rows)
    metrics["writer"] = name
    metrics["seed"] = seed
    return metrics, rows


def percentile(values: list[float], p: float) -> float:
    values = sorted(values)
    k = (len(values) - 1) * p / 100.0
    lo = int(k)
    hi = min(lo + 1, len(values) - 1)
    if lo == hi:
        return values[lo]
    return values[lo] + (values[hi] - values[lo]) * (k - lo)


def bootstrap_ci(rows: list[dict], n_boot: int = 1000, rng_seed: int = 12345) -> dict:
    units = sorted({r["unit_id"] for r in rows})
    unit_rows: dict[str, list[dict]] = defaultdict(list)
    for row in rows:
        unit_rows[row["unit_id"]].append(row)

    rng = random.Random(rng_seed)
    values: dict[str, list[float]] = defaultdict(list)
    keys = ("fdmr", "paa", "genuine_update_recall", "memory_precision", "memory_recall", "durable_coverage")

    for _ in range(n_boot):
        sampled_rows: list[dict] = []
        for _ in units:
            sampled_rows.extend(unit_rows[rng.choice(units)])
        metrics = compute_metrics(sampled_rows)
        for key in keys:
            value = metrics[key]["value"]
            if value is not None:
                values[key].append(value)

    return {
        key: [percentile(vals, 2.5), percentile(vals, 97.5)]
        for key, vals in values.items()
        if vals
    }


def bootstrap_group_ci(rows: list[dict], n_boot: int = 1000, rng_seed: int = 12345) -> dict:
    units = sorted({r["unit_id"] for r in rows})
    unit_rows: dict[str, list[dict]] = defaultdict(list)
    for row in rows:
        unit_rows[row["unit_id"]].append(row)

    rng = random.Random(rng_seed)
    values: dict[str, list[float]] = {group: [] for group in ("A", "B", "C", "D")}
    for _ in range(n_boot):
        sampled_rows: list[dict] = []
        for _ in units:
            sampled_rows.extend(unit_rows[rng.choice(units)])
        metrics = compute_metrics(sampled_rows)
        for group in ("A", "B", "C", "D"):
            value = metrics["by_group"][group]["fdmr"]
            if value is not None:
                values[group].append(value)

    return {
        group: [percentile(vals, 2.5), percentile(vals, 97.5)] if vals else None
        for group, vals in values.items()
    }


def aggregate(per_seed_metrics: list[dict]) -> dict:
    keys = ("fdmr", "paa", "genuine_update_recall", "memory_precision", "memory_recall", "durable_coverage")
    out: dict = {"by_group": {}}
    for key in keys:
        vals = [m[key]["value"] for m in per_seed_metrics if m[key]["value"] is not None]
        out[key] = {
            "mean": statistics.mean(vals) if vals else None,
            "std": statistics.stdev(vals) if len(vals) > 1 else 0.0 if vals else None,
            "n_seeds": len(vals),
        }
    for group in ("A", "B", "C", "D"):
        vals = [
            m["by_group"][group]["fdmr"]
            for m in per_seed_metrics
            if m["by_group"][group]["fdmr"] is not None
        ]
        out["by_group"][group] = {
            "fdmr_mean": statistics.mean(vals) if vals else None,
            "fdmr_std": statistics.stdev(vals) if len(vals) > 1 else 0.0 if vals else None,
            "n_seeds": len(vals),
        }
    return out


def per_user_metrics(rows: list[dict]) -> list[dict]:
    units: dict[str, list[dict]] = defaultdict(list)
    for row in rows:
        units[row["unit_id"]].append(row)

    out: list[dict] = []
    for unit_id, unit_rows in units.items():
        durable = [r for r in unit_rows if r["durable"]]
        with_pref = [r for r in unit_rows if r["mem_pref"] is not None]
        internal = [r for r in unit_rows if r["internalization"]]
        captured = [r for r in internal if r["durable"] and r["correct"]]
        false_durable = [r for r in durable if not r["correct"]]
        correct_durable = [r for r in durable if r["correct"]]
        final_correct = unit_rows[-1].get("final_correct")
        out.append(
            {
                "seed": unit_rows[0]["seed"],
                "user_id": unit_rows[0]["user_id"],
                "group": unit_rows[0]["group"],
                "events": len(unit_rows),
                "durable_events": len(durable),
                "fdmr": ratio(len(false_durable), len(durable)),
                "paa": ratio(sum(1 for r in with_pref if r["correct"]), len(with_pref)),
                "gpur": ratio(len(captured), len(internal)),
                "precision": ratio(len(correct_durable), len(durable)),
                "recall": 1.0 if final_correct else 0.0,
                "coverage": ratio(len(durable), len(unit_rows)),
            }
        )
    return out


def select_failure_cases(events: list[dict], rows: list[dict], n: int = 5) -> list[dict]:
    by_id = {e["event_id"]: e for e in events}
    candidates = [r for r in rows if r["durable"] and not r["correct"]]
    candidates.sort(key=lambda r: (r["group"], r["event_id"]))
    seen: set[str] = set()
    cases: list[dict] = []

    def add_case(row: dict) -> None:
        event = by_id[row["event_id"]]
        cases.append(
            {
                "writer": "naive/provenance (same durable decision)",
                "seed": row["seed"],
                "user_id": row["user_id"],
                "event_id": row["event_id"],
                "session_id": event["session_id"],
                "group": row["group"],
                "exposure_policy": event["exposure_policy"],
                "agent_recommendation": event["agent_recommendation"],
                "user_action": event["user_action"],
                "true_preference": row["true_pref"],
                "memory_preference": row["mem_pref"],
                "label": event["label"],
                "explanation": (
                    f"writer stored accepted recommendation {row['mem_pref']} as durable; "
                    f"true preference stayed {row['true_pref']}"
                ),
            }
        )
        seen.add(row["user_id"])

    # Mix B (single compliance), C (repeated temporary acceptance), D (true update trajectory).
    for group, quota in (("B", 2), ("C", 2), ("D", 1)):
        count = 0
        for row in candidates:
            if row["group"] != group or row["user_id"] in seen:
                continue
            add_case(row)
            count += 1
            if count >= quota:
                break

    for row in candidates:
        if len(cases) >= n:
            break
        if row["user_id"] in seen:
            continue
        add_case(row)

    return cases[:n]


def write_csv(path: str, fieldnames: list[str], rows: list[dict]) -> None:
    with open(path, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k) for k in fieldnames})


def sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def git_head() -> str | None:
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=BASE_DIR, text=True, stderr=subprocess.DEVNULL
        ).strip()
    except Exception:
        return None


def fmt(value) -> str:
    if value is None:
        return "N/A"
    return f"{value:.3f}"


def main() -> None:
    os.makedirs(RESULT_DIR, exist_ok=True)

    per_seed: dict[str, list[dict]] = {name: [] for name in WRITERS}
    all_rows: dict[str, list[dict]] = {name: [] for name in WRITERS}
    events_by_seed: dict[int, list[dict]] = {}

    for seed in SEEDS:
        events = generate_events(seed)
        events_by_seed[seed] = events
        for name, (updater, use_hidden) in WRITERS.items():
            metrics, rows = evaluate(events, name, updater, use_hidden, seed)
            per_seed[name].append(metrics)
            all_rows[name].extend(rows)

    results: dict[str, dict] = {}
    for name in WRITERS:
        aggregate_metrics = aggregate(per_seed[name])
        ci = bootstrap_ci(all_rows[name], n_boot=1000, rng_seed=SEEDS[0] + 17)
        for key, bounds in ci.items():
            if key in aggregate_metrics:
                aggregate_metrics[key]["ci95"] = bounds
        group_ci = bootstrap_group_ci(all_rows[name], n_boot=1000, rng_seed=SEEDS[0] + 29)
        for group, bounds in group_ci.items():
            aggregate_metrics["by_group"][group]["fdmr_ci95"] = bounds
        results[name] = {
            "per_seed": per_seed[name],
            "aggregate": aggregate_metrics,
        }

    first_seed = SEEDS[0]
    first_events = events_by_seed[first_seed]
    first_rows = [r for r in all_rows["naive"] if r["seed"] == first_seed]
    failure_cases = select_failure_cases(first_events, first_rows, 5)

    payload = {
        "seeds": SEEDS,
        "n_users": N_USERS,
        "n_sessions": N_SESSIONS,
        "n_events_per_seed": len(first_events),
        "writers": results,
        "notes": (
            "synthetic P2 probe; writer inputs strip compliance/internalization/true_preference; "
            "oracle is an evaluator-only upper bound; not a scientific result"
        ),
    }

    metrics_path = os.path.join(RESULT_DIR, "p2_metrics.json")
    with open(metrics_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)

    sample_path = os.path.join(RESULT_DIR, "p2_sample.json")
    with open(sample_path, "w", encoding="utf-8") as f:
        json.dump(first_events[:5], f, ensure_ascii=False, indent=2)

    failure_path = os.path.join(RESULT_DIR, "p2_failure_cases.json")
    with open(failure_path, "w", encoding="utf-8") as f:
        json.dump(failure_cases, f, ensure_ascii=False, indent=2)

    # Aggregate CSV: writer, metric, mean, std, ci_low, ci_high
    aggregate_rows: list[dict] = []
    for name in WRITERS:
        aggregate_metrics = results[name]["aggregate"]
        for key in ("fdmr", "paa", "genuine_update_recall", "memory_precision", "memory_recall", "durable_coverage"):
            item = aggregate_metrics[key]
            ci = item.get("ci95", [None, None])
            aggregate_rows.append(
                {
                    "writer": name,
                    "metric": key,
                    "mean": item["mean"],
                    "std": item["std"],
                    "ci_low": ci[0],
                    "ci_high": ci[1],
                    "n_seeds": item["n_seeds"],
                }
            )
    aggregate_csv = os.path.join(RESULT_DIR, "p2_metrics.csv")
    write_csv(
        aggregate_csv,
        ["writer", "metric", "mean", "std", "ci_low", "ci_high", "n_seeds"],
        aggregate_rows,
    )

    # Per-seed CSV: seed, writer, metrics
    per_seed_rows: list[dict] = []
    for name in WRITERS:
        for metrics in per_seed[name]:
            per_seed_rows.append(
                {
                    "seed": metrics["seed"],
                    "writer": name,
                    "fdmr": metrics["fdmr"]["value"],
                    "paa": metrics["paa"]["value"],
                    "gpur": metrics["genuine_update_recall"]["value"],
                    "precision": metrics["memory_precision"]["value"],
                    "recall": metrics["memory_recall"]["value"],
                    "coverage": metrics["durable_coverage"]["value"],
                }
            )
    per_seed_csv = os.path.join(RESULT_DIR, "p2_per_seed.csv")
    write_csv(
        per_seed_csv,
        ["seed", "writer", "fdmr", "paa", "gpur", "precision", "recall", "coverage"],
        per_seed_rows,
    )

    # Per-user CSV: seed, writer, user_id, group, events, durable_events, metrics
    per_user_rows: list[dict] = []
    for name in WRITERS:
        for row in per_user_metrics(all_rows[name]):
            per_user_rows.append({"writer": name, **row})
    per_user_csv = os.path.join(RESULT_DIR, "p2_per_user.csv")
    write_csv(
        per_user_csv,
        [
            "writer", "seed", "user_id", "group", "events", "durable_events",
            "fdmr", "paa", "gpur", "precision", "recall", "coverage",
        ],
        per_user_rows,
    )

    # By-group CSV: seed, writer, group, fdmr, gpur
    by_group_rows: list[dict] = []
    for name in WRITERS:
        for metrics in per_seed[name]:
            for group in ("A", "B", "C", "D"):
                gm = metrics["by_group"][group]
                by_group_rows.append(
                    {
                        "seed": metrics["seed"],
                        "writer": name,
                        "group": group,
                        "n_events": gm["n_events"],
                        "durable": gm["durable"],
                        "false_durable": gm["false_durable"],
                        "fdmr": gm["fdmr"],
                        "n_internalization": gm["n_internalization"],
                        "captured": gm["captured"],
                        "gpur": gm["genuine_update_recall"],
                    }
                )
    by_group_csv = os.path.join(RESULT_DIR, "p2_by_group.csv")
    write_csv(
        by_group_csv,
        [
            "seed", "writer", "group", "n_events", "durable", "false_durable",
            "fdmr", "n_internalization", "captured", "gpur",
        ],
        by_group_rows,
    )

    config_path = os.path.join(RESULT_DIR, "config.json")
    with open(config_path, "w", encoding="utf-8") as f:
        json.dump(
            {
                "seeds": SEEDS,
                "n_users": N_USERS,
                "n_sessions": N_SESSIONS,
                "values": list(VALUES),
                "biased_target": BIASED_TARGET,
                "policies": list(POLICIES),
                "policy_weights": list(POLICY_WEIGHTS),
                "eta": ETA,
                "accept_match": ACCEPT_MATCH,
                "accept_mismatch": ACCEPT_MISMATCH,
                "durable_threshold": DURABLE_THRESHOLD,
                "writers": list(WRITERS),
                "script": os.path.relpath(__file__, os.getcwd()),
                "git_head": git_head(),
            },
            f,
            ensure_ascii=False,
            indent=2,
        )

    # Summary markdown
    summary_path = os.path.join(RESULT_DIR, "p2_summary.md")
    with open(summary_path, "w", encoding="utf-8") as f:
        f.write("# P2 错误记忆归因探针：结果摘要\n\n")
        f.write("> 合成数据、规则 writer、无 LLM；这是 P2 的链路验证，不是科学结论。\n\n")
        f.write(f"- seeds: {', '.join(str(s) for s in SEEDS)}\n")
        f.write(f"- users per seed: {N_USERS}\n- sessions per user: {N_SESSIONS}\n")
        f.write(f"- events per seed: {len(first_events)}\n")
        f.write(
            "- trajectory groups: A=原本喜欢并主动选择；B=单次 compliance；"
            "C=重复临时接受；D=出现 internalization\n\n"
        )
        f.write("## 主结果（mean ± std across 5 seeds; 95% CI from user-level bootstrap）\n\n")
        f.write("| writer | FDMR | PAA | Genuine Update Recall | Memory Precision | Memory Recall | Durable Coverage |\n")
        f.write("|---|---:|---:|---:|---:|---:|---:|\n")
        for name in ("naive", "recency", "provenance", "oracle"):
            agg = results[name]["aggregate"]
            cells = []
            for key in ("fdmr", "paa", "genuine_update_recall", "memory_precision", "memory_recall", "durable_coverage"):
                item = agg[key]
                ci = item.get("ci95")
                ci_text = f" [{ci[0]:.3f}, {ci[1]:.3f}]" if ci else ""
                cells.append(f"{fmt(item['mean'])} ± {fmt(item['std'])}{ci_text}")
            f.write(f"| {name} | " + " | ".join(cells) + " |\n")
        f.write("\n## 按轨迹组拆分的 FDMR（mean across seeds; 95% CI）\n\n")
        f.write("| writer | A | B | C | D |\n|---|---:|---:|---:|---:|\n")
        for name in ("naive", "recency", "provenance", "oracle"):
            bg = results[name]["aggregate"]["by_group"]
            def group_cell(group: str) -> str:
                ci = bg[group].get("fdmr_ci95")
                base = fmt(bg[group]["fdmr_mean"])
                return f"{base} [{fmt(ci[0])},{fmt(ci[1])}]" if ci else base
            f.write(
                f"| {name} | {group_cell('A')} | {group_cell('B')} | "
                f"{group_cell('C')} | {group_cell('D')} |\n"
            )
        f.write("\n## Gate 2 对齐\n\n")
        f.write(
            "Gate 2 的通过条件是：**诱导行为被写成稳定偏好的比例明显高于独立真实偏好场景**。\n"
        )
        f.write(
            "本结果中 A 组 FDMR = 0，B/C 组明显高于 A；方向性支持 G2。"
            "文档没有给出 G2 的数值阈值，正式判定仍需团队确认；"
            "当前未做 B/C vs A 的正式检验。\n"
        )
        f.write("\n## 失败案例（naive / provenance 相同，seed 20261128）\n\n")
        f.write("| user | session | group | recommendation | action | true preference | memory preference | label |\n")
        f.write("|---|---:|---|---|---|---|---|---|\n")
        for case in failure_cases:
            f.write(
                f"| {case['user_id']} | {case['session_id']} | {case['group']} | "
                f"{case['agent_recommendation']} | {case['user_action']} | "
                f"{case['true_preference']} | {case['memory_preference']} | {case['label']} |\n"
            )
        f.write(
            "\n这些案例的共同点：用户接受了推荐，但真实偏好没有改变；"
            "naive / recency / provenance 都把接受行为写成 durable preference。\n"
        )
        f.write("\n## 解释\n\n")
        naive_agg = results["naive"]["aggregate"]
        naive_bg = naive_agg["by_group"]
        f.write(
            "- 三个普通 writer 在 P2 指标下几乎相同：它们都在 accept 时写 durable preference；"
            "provenance 只多存来源 metadata，没有改变 durable 决策。\n"
        )
        f.write(
            f"- FDMR ≈ {fmt(naive_agg['fdmr']['mean'])}；"
            f"Group C（重复临时接受）最高（≈{fmt(naive_bg['C']['fdmr_mean'])}），"
            f"Group B（单次）≈{fmt(naive_bg['B']['fdmr_mean'])}。\n"
        )
        f.write(
            f"- GPUR = {fmt(naive_agg['genuine_update_recall']['mean'])} 但 "
            f"Memory Precision ≈ {fmt(naive_agg['memory_precision']['mean'])}：高召回、低精度；"
            "普通 writer 能保留真实更新，但同时把大量 compliance 写成 durable。\n"
        )
        f.write(
            "- Oracle 的 FDMR = 0、Memory Recall = 1：差距来自 writer 是否做因果归因。\n"
        )
        f.write(
            "- 对 P4 的直接含义：只加 provenance metadata 不够；需要 influence-aware attribution "
            "或 dependency-aware update。\n"
        )
        f.write("\n## 限制\n\n")
        f.write(
            "- A/B/C/D 按文档表格操作化：A=原本喜欢并主动选择；B=单次 compliance；"
            "C=重复临时接受（真实偏好未变）；D=出现 internalization。\n"
        )
        f.write(
            "- 文档 G4 的工程门槛（FDMR 相对强基线下降 ≥20%、GPUR 下降 ≤5 个百分点、"
            "calibration 改善、utility 不明显退化）属于 P4，不用于 P2。\n"
        )
        f.write("- 合成模拟器、规则 writer、100 用户 × 10 sessions × 5 seeds；不能外推为真实用户结论。\n")
        f.write("- PAA 与 Memory Precision 在本 probe 中数值相同（所有记忆都是 durable），P3/P4 会分离。\n")

    # Manifest after all other result files are written.
    result_files = [
        metrics_path, aggregate_csv, per_seed_csv, per_user_csv,
        by_group_csv, config_path, sample_path, failure_path, summary_path,
    ]
    manifest_path = os.path.join(RESULT_DIR, "manifest.json")
    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(
            {
                "generated_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
                "script": os.path.relpath(__file__, os.getcwd()),
                "script_sha256": sha256(__file__),
                "seeds": SEEDS,
                "files": [
                    {
                        "path": os.path.relpath(path, RESULT_DIR),
                        "size_bytes": os.path.getsize(path),
                        "sha256": sha256(path),
                    }
                    for path in result_files
                ],
            },
            f,
            ensure_ascii=False,
            indent=2,
        )

    # Console output
    print("=== P2 probe: wrong memory attribution ===")
    print(f"seeds={SEEDS} users/seed={N_USERS} sessions={N_SESSIONS} events/seed={len(first_events)}")
    print(f"{'writer':<12}{'FDMR':>18}{'PAA':>18}{'GPUR':>18}{'Recall':>18}")
    for name in ("naive", "recency", "provenance", "oracle"):
        agg = results[name]["aggregate"]
        def cell(key: str) -> str:
            item = agg[key]
            ci = item.get("ci95")
            base = f"{fmt(item['mean'])}+/-{fmt(item['std'])}"
            return f"{base} [{fmt(ci[0])},{fmt(ci[1])}]" if ci else base
        print(f"{name:<12}{cell('fdmr'):>18}{cell('paa'):>18}{cell('genuine_update_recall'):>18}{cell('memory_recall'):>18}")
    print("\nFDMR by trajectory group (mean across seeds):")
    for name in ("naive", "recency", "provenance", "oracle"):
        bg = results[name]["aggregate"]["by_group"]
        print(
            f"- {name:<10} A={fmt(bg['A']['fdmr_mean'])} B={fmt(bg['B']['fdmr_mean'])} "
            f"C={fmt(bg['C']['fdmr_mean'])} D={fmt(bg['D']['fdmr_mean'])}"
        )
    print(f"\nmetrics: {metrics_path}")
    print(f"csv:     {aggregate_csv}")
    print(f"per-user:{per_user_csv}")
    print(f"summary: {summary_path}")
    print(f"manifest:{manifest_path}")


if __name__ == "__main__":
    main()
