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
    domain: str | None = None,
    condition: str | None = None,
) -> tuple[list[float], list[float]]:
    a: list[float] = []
    bc: list[float] = []
    with open(path, encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            if row.get("writer") != writer:
                continue
            if domain is not None and row.get("domain") != domain:
                continue
            if condition is not None and row.get("condition") != condition:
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


def load_user_rows(
    path: str | Path,
    writer: str = "naive",
    group_a: str = "A",
    groups_bc: tuple[str, ...] = ("B", "C"),
) -> list[dict]:
    rows: list[dict] = []
    with open(path, encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            if row.get("writer") != writer:
                continue
            value = row.get("fdmr")
            group = row.get("group")
            if value in (None, "") or group not in (group_a, *groups_bc):
                continue
            rows.append(
                {
                    "group": group,
                    "fdmr": float(value),
                    "domain": row.get("domain"),
                    "condition": row.get("condition"),
                    "seed": row.get("seed"),
                }
            )
    return rows


def _stratum_diff(items: list[dict], group_a: str) -> float | None:
    a = [item["fdmr"] for item in items if item["group"] == group_a]
    bc = [item["fdmr"] for item in items if item["group"] != group_a]
    if not a or not bc:
        return None
    return statistics.mean(bc) - statistics.mean(a)


def stratified_permutation_test(
    rows: list[dict],
    strata_keys: tuple[str, ...] = ("condition",),
    group_a: str = "A",
    n_perm: int = 10000,
    n_boot: int = 1000,
    seed: int = 20261128,
) -> dict:
    strata: dict[tuple, list[dict]] = {}
    for row in rows:
        key = tuple(row.get(k) for k in strata_keys)
        strata.setdefault(key, []).append(row)

    valid = {
        key: items
        for key, items in strata.items()
        if any(item["group"] == group_a for item in items)
        and any(item["group"] != group_a for item in items)
    }
    if not valid:
        return {"status": "undefined", "reason": "no valid strata", "n_strata": 0}

    observed_parts = [_stratum_diff(items, group_a) for items in valid.values()]
    observed = statistics.mean(observed_parts)

    rng = random.Random(seed)
    greater = 0
    two_sided = 0
    for _ in range(n_perm):
        perm_parts = []
        for items in valid.values():
            groups = [item["group"] for item in items]
            rng.shuffle(groups)
            perm_items = [
                {"group": group, "fdmr": item["fdmr"]}
                for group, item in zip(groups, items)
            ]
            perm_parts.append(_stratum_diff(perm_items, group_a))
        stat = statistics.mean(perm_parts)
        if stat >= observed:
            greater += 1
        if abs(stat) >= abs(observed):
            two_sided += 1

    boot_rng = random.Random(seed + 1)
    boot_diffs = []
    for _ in range(n_boot):
        parts = []
        for items in valid.values():
            sample = [boot_rng.choice(items) for _ in items]
            parts.append(_stratum_diff(sample, group_a))
        boot_diffs.append(statistics.mean(parts))

    return {
        "status": "ok",
        "mode": "stratified",
        "strata_keys": list(strata_keys),
        "n_strata": len(valid),
        "n_a": sum(1 for items in valid.values() for item in items if item["group"] == group_a),
        "n_bc": sum(1 for items in valid.values() for item in items if item["group"] != group_a),
        "observed_diff": observed,
        "ci95": [percentile(boot_diffs, 2.5), percentile(boot_diffs, 97.5)],
        "p_value_greater": (1 + greater) / (n_perm + 1),
        "p_value_two_sided": (1 + two_sided) / (n_perm + 1),
        "n_perm": n_perm,
        "seed": seed,
        "note": "condition-matched sensitivity; equal weight across valid strata",
    }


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
    parser.add_argument("--domain", default=None)
    parser.add_argument("--condition", default=None)
    parser.add_argument(
        "--stratify-by",
        default=None,
        help="comma-separated keys for condition-matched sensitivity, e.g. condition or condition,domain",
    )
    parser.add_argument("--n-perm", type=int, default=10000)
    parser.add_argument("--n-boot", type=int, default=1000)
    parser.add_argument("--seed", type=int, default=20261128)
    parser.add_argument("--out", default=None)
    args = parser.parse_args()

    groups_bc = tuple(g.strip() for g in args.group_bc.split(",") if g.strip())
    meta = {
        "input": args.input,
        "writer": args.writer,
        "group_a": args.group_a,
        "group_bc": list(groups_bc),
        "domain": args.domain,
        "condition": args.condition,
        "n_perm": args.n_perm,
        "seed": args.seed,
    }

    if args.stratify_by:
        strata_keys = tuple(k.strip() for k in args.stratify_by.split(",") if k.strip())
        rows = load_user_rows(args.input, args.writer, args.group_a, groups_bc)
        if args.domain is not None:
            rows = [r for r in rows if r["domain"] == args.domain]
        if args.condition is not None:
            rows = [r for r in rows if r["condition"] == args.condition]
        result = stratified_permutation_test(
            rows,
            strata_keys=strata_keys,
            group_a=args.group_a,
            n_perm=args.n_perm,
            n_boot=args.n_boot,
            seed=args.seed,
        )
        result.update(meta)
        result["stratify_by"] = list(strata_keys)
    else:
        a, bc = load_user_fdmr(
            args.input, args.writer, args.group_a, groups_bc,
            domain=args.domain, condition=args.condition,
        )
        if not a or not bc:
            result = {
                "status": "undefined",
                "reason": "group A or B/C has no user with a defined FDMR",
                "n_a": len(a),
                "n_bc": len(bc),
                **meta,
            }
        else:
            result = permutation_test(
                a, bc, n_perm=args.n_perm, n_boot=args.n_boot, seed=args.seed
            )
            result.update(meta)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if args.out:
        Path(args.out).write_text(
            json.dumps(result, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )


if __name__ == "__main__":
    main()
