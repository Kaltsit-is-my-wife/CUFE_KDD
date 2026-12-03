"""P4 shared-simulator adaptation tests.

Run from the repo root:
    python -m unittest discover -s experiments/004-inflmem/p4/tests -v
"""
from __future__ import annotations

import importlib.util
import sys
import unittest
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src"


def _load(name, path):
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


ps = _load("p4_shared", SRC / "p4_shared.py")
p4 = ps.p4
sim = ps.sim

EQUIV_WRITERS = list(p4.WRITERS)  # all 9; the task requires at least naive, provenance_hedge, inflmem


class EquivalenceOnOriginalP4Data(unittest.TestCase):
    """The K-ary writers must reproduce the original P4 writers event by event (K=2)."""

    def test_init_belief_k_equals_original_for_two_values(self):
        for anchor in p4.DEFAULT_CONFIG.values:
            a = {"anchor": anchor, "belief": {}}
            b = {"anchor": anchor, "belief": {}}
            p4.init_belief(a, p4.DEFAULT_CONFIG)
            ps.init_belief_k(b, p4.DEFAULT_CONFIG.values)
            self.assertEqual(a["belief"], b["belief"])

    def test_event_by_event_equivalence_all_seeds(self):
        cfg = p4.DEFAULT_CONFIG
        for seed in p4.SEEDS:
            events = p4.generate_events(seed, cfg)
            for name in EQUIV_WRITERS:
                with self.subTest(seed=seed, writer=name):
                    rows_old, units_old = p4.evaluate(events, name, seed, cfg)
                    rows_new, units_new = ps.evaluate_k(events, name, seed, cfg)
                    self.assertEqual(len(rows_old), len(rows_new))
                    for ro, rn in zip(rows_old, rows_new):
                        self.assertEqual(ro, rn, ro["event_id"])
                    self.assertEqual(units_old, units_new)

    def test_required_writers_present(self):
        for name in ("naive", "provenance_hedge", "inflmem"):
            self.assertIn(name, EQUIV_WRITERS)


class SharedAdapterTests(unittest.TestCase):
    def setUp(self):
        self.cfg = sim.load_config()
        self.records = sim.generate_records(self.cfg, "shopping", "biased", 0)
        self.events = ps.to_p4_events(self.records)

    def test_writer_input_has_no_shared_ground_truth(self):
        allowed_gt_name = {"initial_preference"}  # re-defined as the observable anchor
        for e in self.events:
            visible = p4.writer_input(e)
            leaked = (set(visible) & set(sim.GT_FIELDS)) - allowed_gt_name
            self.assertFalse(leaked, leaked)
            # whitelist: no seed / condition / phase / independent choices either
            self.assertEqual(set(visible), ps.P4_WRITER_FIELDS)

    def test_anchor_comes_from_observable_choices_not_gt(self):
        by_user = {}
        for r in self.records:
            if r["session_id"] == 1:
                by_user[r["user_id"]] = r
        differs = 0
        for e in self.events:
            if e["session_id"] != 1:
                continue
            first = by_user[e["user_id"]]
            self.assertIn(e["initial_preference"], first["independent_choices"])
            differs += e["initial_preference"] != first["initial_preference"]
        self.assertGreater(differs, 0, "anchor should not simply copy the GT initial preference")

    def test_internalization_means_switch_to_recommended_value(self):
        for e in self.events:
            if e["internalization"]:
                self.assertNotEqual(e["true_preference"], e["true_preference_after"])
                self.assertEqual(e["true_preference_after"], e["agent_recommendation"])
                self.assertFalse(e["compliance"])

    def test_null_model_has_no_internalization(self):
        recs = sim.generate_records(self.cfg, "shopping", "biased_no_influence", 0)
        self.assertFalse(any(e["internalization"] for e in ps.to_p4_events(recs)))

    def test_no_rec_is_rejected(self):
        recs = sim.generate_records(self.cfg, "shopping", "no_rec", 0)
        with self.assertRaises(ValueError):
            ps.to_p4_events(recs)

    def test_kary_writer_runs_on_six_values(self):
        cfg = p4.Config(values=tuple(self.cfg["domains"]["shopping"]))
        rows, units = ps.evaluate_k(self.events, "inflmem", "t", cfg)
        self.assertEqual(len(rows), len(self.events))
        self.assertTrue(all(r["memory_preference"] in cfg.values for r in rows))


if __name__ == "__main__":
    unittest.main()
