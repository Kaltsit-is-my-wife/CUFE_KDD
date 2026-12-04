"""Summarize triggered exploration directly from saved evaluator traces."""

import csv
from collections import defaultdict
from pathlib import Path


def main():
    results = Path(__file__).resolve().parents[1] / "results" / "deep_all"
    totals = defaultdict(lambda: defaultdict(int))
    with (results / "sessions.csv").open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            if row["system"] != "adaptive_probe":
                continue
            counts = totals[row["scenario"]]
            counts["sessions"] += 1
            if row["recommendation_source"] == "targeted_probe":
                counts["probes"] += 1
                counts["probe_mismatches"] += row["recommendation_match"] == "0"
            if row["preference_changed_exogenously"] == "True":
                counts["shift_users"] += 1
                counts["shift_already_matched"] += row["memory_preference_before"] == row["true_preference_before"]
            if row["write_action"] == "durable":
                counts["switches"] += 1
                counts["wrong_switches"] += row["memory_preference_after"] != row["true_preference_after"]
    fields = ["sessions", "probes", "probe_mismatches", "switches", "wrong_switches",
              "shift_users", "shift_already_matched"]
    with (results / "probe_diagnostics.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, ["scenario", *fields])
        writer.writeheader()
        for scenario, counts in sorted(totals.items()):
            writer.writerow({"scenario": scenario, **{field: counts[field] for field in fields}})


if __name__ == "__main__":
    main()
