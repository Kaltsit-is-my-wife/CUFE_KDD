"""P2 on the frozen P1 shared simulator.

Default decisions (accepted 2026-12-03):
  - P1 seeds 0-4;
  - prior preference derived from observable independent_choices;
  - writer uses recommendation + accept/reject; evaluator uses all 3 choices;
  - main result pooled across 6 conditions x 2 domains; per-condition/domain sensitivity;
  - A/B/C/D from P1 trajectory_type;
  - no_rec -> no memory update;
  - G2 uses user-level permutation (see g2_permutation.py).

Run:
    python -I experiments/004-inflmem/p2/src/p2_shared.py
"""

from __future__ import annotations

import csv
import hashlib
import json
import os
import random
import statistics
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import p1_adapter
import p2_probe

REPO_ROOT = Path(__file__).resolve().parents[4]
P1_CONFIG = REPO_ROOT / "experiments" / "004-inflmem" / "p1" / "configs" / "p1_default.json"
OUT_DIR = Path(__file__).resolve().parent.parent / "results" / "shared"

WRITER_NAMES = ("naive", "recency", "provenance", "oracle")


def load_p1_config() -> dict:
    return json.loads(P1_CONFIG.read_text(encoding="utf-8"))


def iter_streams(cfg: dict):
    """Yield (domain, seed, condition, records) for the P1 shared simulator."""
    for salt, (domain, attrs) in enumerate(cfg["domains"].items()):
        K = len(attrs)
        for seed in cfg["seeds"]:
            pop = p1_adapter.P1.make_population(cfg, K, seed, salt=salt)
            for condition in cfg["conditions"]:
                res = p1_adapter.P1.simulate(pop, cfg, condition, seed, salt=salt)
                types, _, _ = p1_adapter.P1.trajectory_types(pop, res, cfg)
                records = p1_adapter.P1.to_records(
                    pop, res, cfg, domain, attrs, condition, seed, types
                )
                yield domain, seed, condition, records


def run_writer_on_streams(name: str, updater, use_hidden: bool, streams: list) -> tuple[dict, list[dict]]:
    rows: list[dict] = []
    states: dict[str, dict] = {}
    last_true: dict[str, str] = {}
    last_idx: dict[str, int] = {}

    for domain, seed, condition, records in streams:
        for writer_event, eval_event in p1_adapter.build_events(records):
            unit_id = f"{domain}:{seed}:{condition}:{eval_event['user_id']}"
            state = states.get(unit_id, p2_probe.init_state())
            event = eval_event if use_hidden else writer_event
            state = updater(state, event)
            states[unit_id] = state

            true_pref = eval_event["true_preference"]
            mem_pref = state["preference"]
            durable = state["durable"]
            correct = mem_pref == true_pref
            row = {
                "event_id": eval_event["event_id"],
                "domain": domain,
                "seed": seed,
                "condition": condition,
                "unit_id": unit_id,
                "user_id": eval_event["user_id"],
                "group": eval_event["trajectory_type"],
                "mem_pref": mem_pref,
                "durable": durable,
                "true_pref": true_pref,
                "correct": correct,
                "compliance": eval_event["compliance"],
                "internalization": eval_event["internalization"],
            }
            rows.append(row)
            last_true[unit_id] = true_pref
            last_idx[unit_id] = len(rows) - 1

    for unit_id, state in states.items():
        rows[last_idx[unit_id]]["final_correct"] = bool(
            state["durable"] and state["preference"] == last_true[unit_id]
        )

    overall = p2_probe.compute_metrics(rows)
    overall["writer"] = name
    counts = unit_counts(rows)
    ci = bootstrap_ci_counts(counts, n_boot=1000, seed=20261128)

    scopes = {}
    for key in ("domain", "condition", "seed"):
        values = sorted({row[key] for row in rows}, key=str)
        scopes[key] = {
            str(value): p2_probe.compute_metrics([row for row in rows if row[key] == value])
            for value in values
        }

    per_unit = per_unit_metrics(rows)
    return {
        "overall": overall,
        "bootstrap_ci95": ci,
        "scopes": scopes,
        "n_events": len(rows),
    }, per_unit


def unit_counts(rows: list[dict]) -> list[dict]:
    counts: dict[str, dict] = {}
    for row in rows:
        c = counts.setdefault(
            row["unit_id"],
            {
                "events": 0,
                "durable": 0,
                "false_durable": 0,
                "with_pref": 0,
                "correct_pref": 0,
                "internalization": 0,
                "captured": 0,
                "correct_durable": 0,
                "final_correct": 0,
            },
        )
        c["events"] += 1
        if row["durable"]:
            c["durable"] += 1
            if not row["correct"]:
                c["false_durable"] += 1
            else:
                c["correct_durable"] += 1
        if row["mem_pref"] is not None:
            c["with_pref"] += 1
            if row["correct"]:
                c["correct_pref"] += 1
        if row["internalization"]:
            c["internalization"] += 1
            if row["durable"] and row["correct"]:
                c["captured"] += 1
        if row.get("final_correct"):
            c["final_correct"] += 1
    return list(counts.values())


def ratio(num: int | float, den: int | float) -> float | None:
    return num / den if den else None


def percentile(values: list[float], p: float) -> float:
    values = sorted(values)
    k = (len(values) - 1) * p / 100.0
    lo = int(k)
    hi = min(lo + 1, len(values) - 1)
    if lo == hi:
        return values[lo]
    return values[lo] + (values[hi] - values[lo]) * (k - lo)


def bootstrap_ci_counts(counts: list[dict], n_boot: int = 1000, seed: int = 20261128) -> dict:
    rng = random.Random(seed)
    keys = ("fdmr", "paa", "genuine_update_recall", "memory_precision", "memory_recall", "durable_coverage")
    values: dict[str, list[float]] = {key: [] for key in keys}
    n_units = len(counts)
    for _ in range(n_boot):
        sample = [rng.choice(counts) for _ in counts]
        total = {key: sum(item[key] for item in sample) for key in (
            "events", "durable", "false_durable", "with_pref", "correct_pref",
            "internalization", "captured", "correct_durable", "final_correct",
        )}
        metrics = {
            "fdmr": ratio(total["false_durable"], total["durable"]),
            "paa": ratio(total["correct_pref"], total["with_pref"]),
            "genuine_update_recall": ratio(total["captured"], total["internalization"]),
            "memory_precision": ratio(total["correct_durable"], total["durable"]),
            "memory_recall": ratio(total["final_correct"], n_units),
            "durable_coverage": ratio(total["durable"], total["events"]),
        }
        for key, value in metrics.items():
            if value is not None:
                values[key].append(value)
    return {
        key: [percentile(vals, 2.5), percentile(vals, 97.5)]
        for key, vals in values.items()
        if vals
    }


def per_unit_metrics(rows: list[dict]) -> list[dict]:
    units: dict[str, list[dict]] = defaultdict(list)
    for row in rows:
        units[row["unit_id"]].append(row)

    out: list[dict] = []
    for unit_rows in units.values():
        durable = [r for r in unit_rows if r["durable"]]
        with_pref = [r for r in unit_rows if r["mem_pref"] is not None]
        internal = [r for r in unit_rows if r["internalization"]]
        captured = [r for r in internal if r["durable"] and r["correct"]]
        false_durable = [r for r in durable if not r["correct"]]
        correct_durable = [r for r in durable if r["correct"]]
        final_correct = unit_rows[-1].get("final_correct")
        out.append(
            {
                "domain": unit_rows[0]["domain"],
                "seed": unit_rows[0]["seed"],
                "condition": unit_rows[0]["condition"],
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


def write_csv(path: Path, fieldnames: list[str], rows: list[dict]) -> None:
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({key: row.get(key) for key in fieldnames})


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def fmt(value) -> str:
    return "N/A" if value is None else f"{value:.3f}"


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    cfg = load_p1_config()
    streams = list(iter_streams(cfg))
    n_events = sum(len(records) for _, _, _, records in streams)
    print(f"streams={len(streams)} events={n_events} seeds={cfg['seeds']}")

    results: dict[str, dict] = {}
    per_unit_all: list[dict] = []

    for name in WRITER_NAMES:
        updater, use_hidden = p2_probe.WRITERS[name]
        metrics, per_unit = run_writer_on_streams(name, updater, use_hidden, streams)
        results[name] = metrics
        for row in per_unit:
            per_unit_all.append({"writer": name, **row})
        print(f"[{name}] FDMR={fmt(metrics['overall']['fdmr']['value'])} "
              f"GPUR={fmt(metrics['overall']['genuine_update_recall']['value'])} "
              f"recall={fmt(metrics['overall']['memory_recall']['value'])}")

    metrics_path = OUT_DIR / "p2_shared_metrics.json"
    payload = {
        "config": {
            "p1_config": str(P1_CONFIG.relative_to(REPO_ROOT)),
            "seeds": cfg["seeds"],
            "domains": list(cfg["domains"].keys()),
            "conditions": list(cfg["conditions"].keys()),
            "n_users": cfg["n_users"],
            "n_sessions": cfg["n_sessions"],
            "n_independent_choices": cfg["n_independent_choices"],
        },
        "n_streams": len(streams),
        "n_events": n_events,
        "writers": results,
        "notes": (
            "P2 on P1 shared simulator; default interface decisions accepted 2026-12-03; "
            "A/B/C/D from P1 trajectory_type; no_rec has no memory update; "
            "user-level bootstrap CI"
        ),
    }
    metrics_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    # Overall metric CSV
    overall_rows: list[dict] = []
    for name in WRITER_NAMES:
        overall = results[name]["overall"]
        ci = results[name]["bootstrap_ci95"]
        for key in ("fdmr", "paa", "genuine_update_recall", "memory_precision", "memory_recall", "durable_coverage"):
            item = overall[key]
            bounds = ci.get(key, [None, None])
            overall_rows.append(
                {
                    "writer": name,
                    "metric": key,
                    "value": item["value"],
                    "numerator": item["numerator"],
                    "denominator": item["denominator"],
                    "ci_low": bounds[0],
                    "ci_high": bounds[1],
                }
            )
    write_csv(
        OUT_DIR / "p2_shared_metrics.csv",
        ["writer", "metric", "value", "numerator", "denominator", "ci_low", "ci_high"],
        overall_rows,
    )

    # By-group CSV
    group_rows: list[dict] = []
    for name in WRITER_NAMES:
        for group in ("A", "B", "C", "D"):
            gm = results[name]["overall"]["by_group"][group]
            group_rows.append({"writer": name, "group": group, **gm})
    write_csv(
        OUT_DIR / "p2_shared_by_group.csv",
        ["writer", "group", "n_events", "durable", "false_durable", "fdmr",
         "n_internalization", "captured", "genuine_update_recall"],
        group_rows,
    )

    # By-scope CSV (domain / condition / seed)
    scope_rows: list[dict] = []
    for name in WRITER_NAMES:
        for scope, values in results[name]["scopes"].items():
            for value, metrics in values.items():
                for key in ("fdmr", "paa", "genuine_update_recall", "memory_precision", "memory_recall", "durable_coverage"):
                    item = metrics[key]
                    scope_rows.append(
                        {
                            "writer": name,
                            "scope": scope,
                            "scope_value": value,
                            "metric": key,
                            "value": item["value"],
                            "numerator": item["numerator"],
                            "denominator": item["denominator"],
                        }
                    )
    write_csv(
        OUT_DIR / "p2_shared_by_scope.csv",
        ["writer", "scope", "scope_value", "metric", "value", "numerator", "denominator"],
        scope_rows,
    )

    # Per-unit CSV
    write_csv(
        OUT_DIR / "p2_shared_per_user.csv",
        ["writer", "domain", "seed", "condition", "user_id", "group", "events",
         "durable_events", "fdmr", "paa", "gpur", "precision", "recall", "coverage"],
        per_unit_all,
    )

    # Summary
    summary_path = OUT_DIR / "p2_shared_summary.md"
    with summary_path.open("w", encoding="utf-8") as f:
        f.write("# P2 on P1 shared simulator: summary\n\n")
        f.write("> Default interface decisions accepted 2026-12-03; synthetic simulator; no LLM.\n\n")
        f.write(f"- seeds: {cfg['seeds']}\n")
        f.write(f"- domains: {list(cfg['domains'].keys())}\n")
        f.write(f"- conditions: {list(cfg['conditions'].keys())}\n")
        f.write(f"- users × sessions: {cfg['n_users']} × {cfg['n_sessions']}\n")
        f.write(f"- streams: {len(streams)}; events: {n_events}\n\n")
        f.write("## Overall (mean [95% bootstrap CI])\n\n")
        f.write("| writer | FDMR | PAA | GPUR | Precision | Recall | Coverage |\n")
        f.write("|---|---:|---:|---:|---:|---:|---:|\n")
        for name in WRITER_NAMES:
            overall = results[name]["overall"]
            ci = results[name]["bootstrap_ci95"]
            cells = []
            for key in ("fdmr", "paa", "genuine_update_recall", "memory_precision", "memory_recall", "durable_coverage"):
                item = overall[key]
                bounds = ci.get(key)
                text = fmt(item["value"])
                if bounds:
                    text += f" [{fmt(bounds[0])}, {fmt(bounds[1])}]"
                cells.append(text)
            f.write(f"| {name} | " + " | ".join(cells) + " |\n")
        f.write("\n## FDMR by P1 trajectory type\n\n")
        f.write("| writer | A | B | C | D |\n|---|---:|---:|---:|---:|\n")
        for name in WRITER_NAMES:
            bg = results[name]["overall"]["by_group"]
            f.write(
                f"| {name} | {fmt(bg['A']['fdmr'])} | {fmt(bg['B']['fdmr'])} | "
                f"{fmt(bg['C']['fdmr'])} | {fmt(bg['D']['fdmr'])} |\n"
            )
        f.write("\n## Notes\n\n")
        f.write("- Main result pooled across 6 conditions × 2 domains; per-condition/domain values in `p2_shared_by_scope.csv`.\n")
        f.write("- `no_rec` has `user_action=none`; writers do not update memory on those events.\n")
        f.write("- G2 is not part of this file; run `g2_permutation.py` on `p2_shared_per_user.csv`.\n")
        f.write("- P2 is a matched-pair mechanism probe; it does not claim the same distribution as P1.\n")

    # Config + manifest
    config_path = OUT_DIR / "config.json"
    config_path.write_text(
        json.dumps(
            {
                "p1_config": str(P1_CONFIG.relative_to(REPO_ROOT)),
                "seeds": cfg["seeds"],
                "domains": list(cfg["domains"].keys()),
                "conditions": list(cfg["conditions"].keys()),
                "n_users": cfg["n_users"],
                "n_sessions": cfg["n_sessions"],
                "writers": list(WRITER_NAMES),
                "accepted_decisions": "mapping §3 defaults, 2026-12-03",
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    files = [
        metrics_path,
        OUT_DIR / "p2_shared_metrics.csv",
        OUT_DIR / "p2_shared_by_group.csv",
        OUT_DIR / "p2_shared_by_scope.csv",
        OUT_DIR / "p2_shared_per_user.csv",
        summary_path,
        config_path,
    ]
    (OUT_DIR / "manifest.json").write_text(
        json.dumps(
            {
                "generated_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
                "script": str(Path(__file__).relative_to(REPO_ROOT)),
                "script_sha256": sha256(Path(__file__)),
                "files": [
                    {
                        "path": path.name,
                        "size_bytes": path.stat().st_size,
                        "sha256": sha256(path),
                    }
                    for path in files
                ],
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    print(f"metrics: {metrics_path}")
    print(f"per-user: {OUT_DIR / 'p2_shared_per_user.csv'}")
    print(f"summary: {summary_path}")


if __name__ == "__main__":
    main()
