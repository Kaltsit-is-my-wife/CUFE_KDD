"""Tests for the G2 permutation-test skeleton."""

from __future__ import annotations

import csv
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = HERE.parent / "src"
sys.path.insert(0, str(SRC))

import g2_permutation  # noqa: E402


class G2PermutationTests(unittest.TestCase):
    def test_permutation_detects_clear_difference(self) -> None:
        a = [0.0, 0.01, 0.0] * 10
        bc = [0.5, 0.51, 0.49] * 10
        result = g2_permutation.permutation_test(a, bc, n_perm=2000, seed=7)
        self.assertGreater(result["observed_diff"], 0.4)
        self.assertLess(result["p_value_greater"], 0.01)
        self.assertIsNotNone(result["cohens_d"])
        self.assertGreater(result["cohens_d"], 0.0)
        self.assertIsNotNone(result["ci95"])

    def test_permutation_is_deterministic(self) -> None:
        a = [0.0, 0.1, 0.2] * 10
        bc = [0.4, 0.5, 0.6] * 10
        r1 = g2_permutation.permutation_test(a, bc, n_perm=1000, seed=11)
        r2 = g2_permutation.permutation_test(a, bc, n_perm=1000, seed=11)
        self.assertEqual(r1, r2)

    def test_bootstrap_ci_contains_observed(self) -> None:
        a = [0.0, 0.1, 0.0] * 10
        bc = [0.5, 0.6, 0.4] * 10
        lo, hi = g2_permutation.bootstrap_ci(a, bc, n_boot=500, seed=11)
        observed = sum(bc) / len(bc) - sum(a) / len(a)
        self.assertLessEqual(lo, observed)
        self.assertGreaterEqual(hi, observed)

    def test_stratified_permutation_controls_condition(self) -> None:
        rows = []
        for condition, a_values, bc_values in (
            ("c1", [0.0, 0.1, 0.0] * 5, [0.5, 0.6, 0.4] * 5),
            ("c2", [0.1, 0.2, 0.1] * 5, [0.6, 0.7, 0.5] * 5),
        ):
            rows.extend(
                {"group": "A", "fdmr": value, "condition": condition}
                for value in a_values
            )
            rows.extend(
                {"group": "B", "fdmr": value, "condition": condition}
                for value in bc_values
            )
        result = g2_permutation.stratified_permutation_test(
            rows, strata_keys=("condition",), n_perm=1000, seed=3
        )
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["n_strata"], 2)
        self.assertGreater(result["observed_diff"], 0.0)
        self.assertLess(result["p_value_greater"], 0.01)
        self.assertLessEqual(result["ci95"][0], result["observed_diff"])
        self.assertGreaterEqual(result["ci95"][1], result["observed_diff"])

    def test_load_user_fdmr_filters_writer_and_groups(self) -> None:
        rows = [
            {"writer": "naive", "seed": "1", "user_id": "u1", "group": "A", "fdmr": "0.0"},
            {"writer": "naive", "seed": "1", "user_id": "u2", "group": "B", "fdmr": "0.2"},
            {"writer": "naive", "seed": "1", "user_id": "u3", "group": "C", "fdmr": "0.4"},
            {"writer": "naive", "seed": "1", "user_id": "u4", "group": "N", "fdmr": "0.9"},
            {"writer": "oracle", "seed": "1", "user_id": "u5", "group": "A", "fdmr": "0.0"},
            {"writer": "naive", "seed": "1", "user_id": "u6", "group": "B", "fdmr": ""},
        ]
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "fdmr.csv"
            with path.open("w", encoding="utf-8", newline="") as f:
                writer = csv.DictWriter(f, fieldnames=list(rows[0]))
                writer.writeheader()
                writer.writerows(rows)
            a, bc = g2_permutation.load_user_fdmr(path, writer="naive")
        self.assertEqual(a, [0.0])
        self.assertEqual(bc, [0.2, 0.4])


if __name__ == "__main__":
    unittest.main()
