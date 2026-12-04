"""Run the fixed P5 repair grid separately from the original P5 results."""

import argparse
import json
from pathlib import Path
from statistics import fmean

import p5_probe as probe
from p5_metrics import evaluate


P5 = Path(__file__).resolve().parents[1]
METRICS = (
    "preference_drift_rate", "false_memory_accumulation_rate",
    "false_memory_accumulation_count_per_user", "feedback_amplification_rate",
    "feedback_amplification", "genuine_preference_adaptation_recall",
    "preference_shift_adapted", "downstream_utility_mean", "durable_coverage",
)


def mean(rows, metric):
    values = [row[metric] for row in rows if row[metric] is not None]
    return fmean(values) if values else None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--scenario", choices=probe.SCENARIOS)
    parser.add_argument("--deep", action="store_true", help="run alternatives, ablations, and fresh seeds")
    args = parser.parse_args()
    config = json.loads((P5 / "repair_config.json").read_text(encoding="utf-8"))
    variants = {"inflmem_fix": config["repair"]}
    if args.deep:
        design = json.loads((P5 / "deep_config.json").read_text(encoding="utf-8"))
        config.update(design)
        variants.update({name: {**config["repair"], **overrides} for name, overrides in design["variants"].items()})
        config["systems"] += list(design["variants"])
    scenarios = [args.scenario] if args.scenario else config["scenarios"]
    out = P5 / "results" / (("deep_" if args.deep else "repair_") + (args.scenario or "all"))
    out.mkdir(parents=True, exist_ok=True)
    p4 = probe.load_p4(probe.P4_SOURCE)
    cfg = p4.Config(n_users=config["users_per_seed"], n_sessions=config["sessions"])
    sessions, memories, coverage = [], [], {}
    for scenario in scenarios:
        for seed in config["seeds"]:
            for user in range(cfg.n_users):
                for system in config["systems"]:
                    trace, ledger = probe.run_user(
                        p4, seed, user, scenario, system, cfg,
                        variants.get(system),
                    )
                    sessions.extend(trace)
                    memories.extend(ledger)
                    coverage[scenario, system, seed, trace[0]["user_id"]] = fmean(
                        row["memory_durable_after"] for row in trace
                    )
    result = evaluate(sessions, memories, config["adaptation_horizon"])
    per_user = result["per_user"]
    for row in per_user:
        row["durable_coverage"] = coverage[row["scenario"], row["system"], row["seed"], row["user_id"]]

    summaries, per_seed, contrasts = [], [], []
    for scenario in scenarios:
        groups = {
            system: {(row["seed"], row["user_id"]): row for row in per_user
                     if row["scenario"] == scenario and row["system"] == system}
            for system in config["systems"]
        }
        for system, users in groups.items():
            rows = list(users.values())
            summaries.append({"scenario": scenario, "system": system, "n": len(rows),
                              **{metric: mean(rows, metric) for metric in METRICS}})
            for seed in config["seeds"]:
                seed_rows = [row for row in rows if row["seed"] == seed]
                per_seed.append({"scenario": scenario, "system": system, "seed": seed,
                                 **{metric: mean(seed_rows, metric) for metric in METRICS}})
            if system in variants and system != "inflmem_fix":
                continue
            for variant in variants:
                if variant == system:
                    continue
                fix = groups[variant]
                for metric in METRICS:
                    differences = [fix[key][metric] - users[key][metric] for key in sorted(fix)
                                   if fix[key][metric] is not None and users[key][metric] is not None]
                    low, high = probe.bootstrap_ci(differences, n_boot=config["bootstrap_replicates"])
                    contrasts.append({"scenario": scenario, "variant": variant, "baseline": system, "metric": metric,
                                      "difference": fmean(differences) if differences else None,
                                      "low": low, "high": high, "pairs": len(differences)})
    probe.write_csv(out / "summary.csv", summaries)
    probe.write_csv(out / "paired_ci.csv", contrasts)
    probe.write_csv(out / "per_seed.csv", per_seed)
    probe.write_csv(out / "per_user.csv", per_user)
    probe.write_csv(out / "sessions.csv", sessions)
    probe.write_csv(out / "memory_ledger.csv", memories)
    probe.write_json(out / "config.json", config)
    print(f"{len(sessions)} session rows; {len(per_user)} user-arm trajectories; {out}")


if __name__ == "__main__":
    main()
