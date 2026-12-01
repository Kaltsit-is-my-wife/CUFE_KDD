"""G2 permutation test skeleton.

Statistic: mean FDMR(B/C) - mean FDMR(A), user-level units.
Null: A and B/C users are exchangeable with respect to FDMR.
The final seed set / condition pooling / group definition must be frozen with
P1/P5 before this is used as the official G2 result.

Current dry-run input:
    experiments/004-inflmem/p2/results/p2_per_user.csv
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import random
import statistics
from pathlib import Path

DEFAULT_INPUT = Path(__file__).resolve().parents[1] / "results" / "p2_per_user.csv"


def percentile(values: list[float], p: float) -> float:
    values = sorted(values)
    k = (len(values) - 1) * p / 100.0
    lo = int(k)
    hi = min(lo + 1, len(values) - 1)
    if lo == hi:
        return values[lo]
    return values[lo] + (values[hi] - values[lo]) * (k - lo)


def load_user_fdmr(
    path: str | Path,
    writer: str = "naive",
    group_a: str = "A",
    groups_bc: tuple[str, ...] = ("B", "C"),
) -> tuple[list[float], list[float]]:
    a: list[float] = []
    bc: list[float] = []
    with open(path, encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            if row.get("writer") != writer:
                continue
            value = row.get("fdmr")
            if value in (None, ""):
                continue
            group = row.get("group")
            if group == group_a:
                a.append(float(value))
            elif group in groups_bc:
                bc.append(float(value))
    return a, bc


def cohen_d(a: list[float], bc: list[float]) -> float | None:
    if len(a) < 2 or len(bc) < 2:
        return None
    var_a = statistics.variance(a)
    var_bc = statistics.variance(bc)
    pooled = math.sqrt(
        ((len(a) - 1) * var_a + (len(bc) - 1) * var_bc) / (len(a) + len(bc) - 2)
    )
    if pooled == 0:
        return None
    return (statistics.mean(bc) - statistics.mean(a)) / pooled


def bootstrap_ci(
    a: list[float], bc: list[float], n_boot: int = 1000, seed: int = 20261128
) -> list[float] | None:
    if not a or not bc:
        return None
    rng = random.Random(seed + 1)
    diffs: list[float] = []
    for _ in range(n_boot):
        sample_a = [rng.choice(a) for _ in a]
        sample_bc = [rng.choice(bc) for _ in bc]
        diffs.append(statistics.mean(sample_bc) - statistics.mean(sample_a))
    return [percentile(diffs, 2.5), percentile(diffs, 97.5)]


def permutation_test(
    a: list[float],
    bc: list[float],
    n_perm: int = 10000,
    n_boot: int = 1000,
    seed: int = 20261128,
) -> dict:
    if not a or not bc:
        raise ValueError("both group A and group B/C need at least one value")
    n_a = len(a)
    pooled = a + bc
    observed = statistics.mean(bc) - statistics.mean(a)
    rng = random.Random(seed)
    greater = 0
    two_sided = 0
    for _ in range(n_perm):
        rng.shuffle(pooled)
        perm_a = pooled[:n_a]
        perm_bc = pooled[n_a:]
        stat = statistics.mean(perm_bc) - statistics.mean(perm_a)
        if stat >= observed:
            greater += 1
        if abs(stat) >= abs(observed):
            two_sided += 1
    return {
        "n_a": len(a),
        "n_bc": len(bc),
        "mean_a": statistics.mean(a),
        "mean_bc": statistics.mean(bc),
        "observed_diff": observed,
        "cohens_d": cohen_d(a, bc),
        "ci95": bootstrap_ci(a, bc, n_boot=n_boot, seed=seed),
        "p_value_greater": (1 + greater) / (n_perm + 1),
        "p_value_two_sided": (1 + two_sided) / (n_perm + 1),
        "n_perm": n_perm,
        "seed": seed,
        "note": (
            "A/B/C/D from P1 trajectory_type; B/C vs A; user-level permutation; "
            "final seed set and condition pooling must be frozen with P1/P5"
        ),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", default=str(DEFAULT_INPUT))
    parser.add_argument("--writer", default="naive")
    parser.add_argument("--group-a", default="A")
    parser.add_argument("--group-bc", default="B,C")
    parser.add_argument("--n-perm", type=int, default=10000)
    parser.add_argument("--n-boot", type=int, default=1000)
    parser.add_argument("--seed", type=int, default=20261128)
    parser.add_argument("--out", default=None)
    args = parser.parse_args()

    groups_bc = tuple(g.strip() for g in args.group_bc.split(",") if g.strip())
    a, bc = load_user_fdmr(args.input, args.writer, args.group_a, groups_bc)
    result = permutation_test(
        a, bc, n_perm=args.n_perm, n_boot=args.n_boot, seed=args.seed
    )
    result["input"] = args.input
    result["writer"] = args.writer
    result["group_a"] = args.group_a
    result["group_bc"] = list(groups_bc)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if args.out:
        Path(args.out).write_text(
            json.dumps(result, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )


if __name__ == "__main__":
    main()
