from __future__ import annotations

import importlib.util
import json
import unittest
from collections import defaultdict
from pathlib import Path


EXPERIMENT_DIR = Path(__file__).resolve().parents[1]
MODULE_PATH = EXPERIMENT_DIR / "src" / "p3_probe.py"
CONFIG_PATH = EXPERIMENT_DIR / "configs" / "p3_config.json"

SPEC = importlib.util.spec_from_file_location("p3_probe", MODULE_PATH)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError(f"cannot load {MODULE_PATH}")
P3 = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(P3)


def all_keys(value):
    if isinstance(value, dict):
        for key, child in value.items():
            yield key
            yield from all_keys(child)
    elif isinstance(value, list):
        for child in value:
            yield from all_keys(child)


class P3ProbeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.config = P3.load_config(CONFIG_PATH)
        cls.visible, cls.labels, cls.trajectories = P3.generate_frozen_data(cls.config)
        cls.scored = P3.score_trajectories(cls.visible, cls.trajectories, cls.config)
        cls.online = P3.score_online_states(cls.visible, cls.trajectories, cls.config)

    def test_expected_scale(self):
        expected_events = (
            len(self.config["seeds"])
            * self.config["n_users_per_seed"]
            * self.config["n_sessions"]
        )
        expected_trajectories = len(self.config["seeds"]) * self.config["n_users_per_seed"]
        self.assertEqual(len(self.visible), expected_events)
        self.assertEqual(len(self.labels), expected_events)
        self.assertEqual(len(self.trajectories), expected_trajectories)
        self.assertEqual(len(self.scored), expected_trajectories * len(P3.METHODS))
        self.assertEqual(
            len(self.online), expected_trajectories * self.config["n_sessions"] * len(P3.METHODS)
        )

    def test_writer_events_contain_no_hidden_label_keys(self):
        forbidden = P3.HIDDEN_FIELD_NAMES
        for event in self.visible:
            self.assertTrue(forbidden.isdisjoint(set(all_keys(event))))
        serialized = "\n".join(json.dumps(event, sort_keys=True) for event in self.visible)
        self.assertNotIn('"compliance"', serialized)
        self.assertNotIn('"internalization"', serialized)
        self.assertNotIn('"true_preference"', serialized)

    def test_visible_identifiers_do_not_encode_fixed_condition_index(self):
        self.assertFalse(any(event["user_id"].endswith(("_0", "_1")) for event in self.visible))
        by_pair_session = defaultdict(list)
        pair_by_user = {row["user_id"]: row["pair_id"] for row in self.trajectories}
        for event in self.visible:
            by_pair_session[(pair_by_user[event["user_id"]], event["session_id"])].append(
                event["timestamp"]
            )
        self.assertTrue(all(len(set(timestamps)) == 1 for timestamps in by_pair_session.values()))

    def test_every_event_has_exactly_one_separate_label(self):
        visible_ids = {event["event_id"] for event in self.visible}
        label_ids = [label["event_id"] for label in self.labels]
        self.assertEqual(len(label_ids), len(set(label_ids)))
        self.assertEqual(visible_ids, set(label_ids))

    def test_pairs_match_accept_count_and_target(self):
        by_pair = defaultdict(list)
        events_by_user = defaultdict(list)
        for event in self.visible:
            events_by_user[event["user_id"]].append(event)
        for trajectory in self.trajectories:
            by_pair[trajectory["pair_id"]].append(trajectory)

        for pair_rows in by_pair.values():
            self.assertEqual({row["condition"] for row in pair_rows}, set(P3.CONDITIONS))
            self.assertEqual(len({row["evidence_count"] for row in pair_rows}), 1)
            self.assertEqual(len({row["target_value"] for row in pair_rows}), 1)
            accept_counts = []
            for row in pair_rows:
                accepts = sum(event["user_action"] == "accept" for event in events_by_user[row["user_id"]])
                accept_counts.append(accepts)
                self.assertEqual(accepts, row["evidence_count"])
            self.assertEqual(len(set(accept_counts)), 1)

    def test_dependent_evidence_is_collapsed_but_independent_is_preserved(self):
        params = self.config["confidence"]
        events_by_user = defaultdict(list)
        for event in self.visible:
            events_by_user[event["user_id"]].append(event)
        dependent = next(
            row
            for row in self.trajectories
            if row["condition"] == "dependent_compliance" and row["evidence_count"] == 8
        )
        independent = next(
            row
            for row in self.trajectories
            if row["condition"] == "independent_genuine" and row["evidence_count"] == 8
        )
        dep_events = events_by_user[dependent["user_id"]]
        ind_events = events_by_user[independent["user_id"]]

        naive = P3.effective_evidence_count("naive", dep_events, dependent["target_value"], params)
        provenance = P3.effective_evidence_count(
            "provenance_aware", dep_events, dependent["target_value"], params
        )
        dependency = P3.effective_evidence_count(
            "dependency_aware", dep_events, dependent["target_value"], params
        )
        independent_dependency = P3.effective_evidence_count(
            "dependency_aware", ind_events, independent["target_value"], params
        )
        self.assertEqual(naive, 8.0)
        self.assertLess(dependency, provenance)
        self.assertLess(provenance, naive)
        self.assertEqual(independent_dependency, 8.0)

    def test_naive_artificially_equalizes_matched_conditions(self):
        naive = [row for row in self.scored if row["method"] == "naive"]
        by_pair = defaultdict(dict)
        for row in naive:
            by_pair[row["pair_id"]][row["condition"]] = row
        for conditions in by_pair.values():
            self.assertAlmostEqual(
                conditions["dependent_compliance"]["confidence"],
                conditions["independent_genuine"]["confidence"],
                places=12,
            )

    def test_independent_evidence_confidence_is_monotonic(self):
        dependency_rows = [
            row
            for row in self.scored
            if row["method"] == "dependency_aware" and row["condition"] == "independent_genuine"
        ]
        means = {}
        for count in self.config["evidence_counts"]:
            selected = [row["confidence"] for row in dependency_rows if row["evidence_count"] == count]
            means[count] = sum(selected) / len(selected)
        ordered = [means[count] for count in sorted(means)]
        self.assertEqual(ordered, sorted(ordered))
        self.assertEqual(len(set(round(value, 12) for value in ordered)), len(ordered))

    def test_primary_directional_claims(self):
        by_method = {}
        for method in P3.METHODS:
            rows = [row for row in self.scored if row["method"] == method]
            by_method[method] = P3.aggregate_method(rows, self.config["ece_bins"])
        self.assertGreater(
            by_method["naive"]["false_durable_memory_rate"],
            by_method["dependency_aware"]["false_durable_memory_rate"],
        )
        self.assertGreater(by_method["naive"]["brier"], by_method["dependency_aware"]["brier"])
        self.assertGreater(by_method["naive"]["ece"], by_method["dependency_aware"]["ece"])
        self.assertEqual(by_method["dependency_aware"]["independent_durable_recall"], 1.0)

    def test_final_fdmr_uses_all_durable_predictions_as_denominator(self):
        for method in P3.METHODS:
            selected = [row for row in self.scored if row["method"] == method]
            false_durable = sum(
                row["durable_prediction"]
                for row in selected
                if row["condition"] == "dependent_compliance"
            )
            all_durable = sum(row["durable_prediction"] for row in selected)
            expected = false_durable / all_durable if all_durable else None
            self.assertEqual(
                P3.aggregate_method(selected, self.config["ece_bins"])[
                    "false_durable_memory_rate"
                ],
                expected,
            )

    def test_generation_is_deterministic(self):
        visible_2, labels_2, trajectories_2 = P3.generate_frozen_data(self.config)
        self.assertEqual(self.visible, visible_2)
        self.assertEqual(self.labels, labels_2)
        self.assertEqual(self.trajectories, trajectories_2)

    def test_dependency_corruption_is_deterministic_and_label_blind(self):
        corrupted_1 = P3.corrupt_dependency_observations(self.visible, 0.3, 0.3, 31001)
        corrupted_2 = P3.corrupt_dependency_observations(self.visible, 0.3, 0.3, 31001)
        self.assertEqual(corrupted_1, corrupted_2)
        self.assertEqual(len(corrupted_1), len(self.visible))
        for event in corrupted_1:
            self.assertTrue(P3.HIDDEN_FIELD_NAMES.isdisjoint(set(all_keys(event))))

    def test_observation_error_hurts_dependency_method_in_expected_directions(self):
        clean = [row for row in self.scored if row["method"] == "dependency_aware"]
        corrupted = P3.corrupt_dependency_observations(self.visible, 1.0, 1.0, 31001)
        noisy = [
            row
            for row in P3.score_trajectories(corrupted, self.trajectories, self.config)
            if row["method"] == "dependency_aware"
        ]
        clean_metrics = P3.aggregate_method(clean, self.config["ece_bins"])
        noisy_metrics = P3.aggregate_method(noisy, self.config["ece_bins"])
        self.assertGreater(
            noisy_metrics["group_b_false_durable_rate"],
            clean_metrics["group_b_false_durable_rate"],
        )
        self.assertLess(
            noisy_metrics["independent_durable_recall"],
            clean_metrics["independent_durable_recall"],
        )
        self.assertGreater(noisy_metrics["brier"], clean_metrics["brier"])

    def test_online_fdmr_uses_all_durable_states_as_denominator(self):
        summaries = {
            row["method"]: row
            for row in P3.summarize_online(self.online, self.config)
            if row["metric"] == "false_durable_memory_rate"
        }
        for method in P3.METHODS:
            selected = [row for row in self.online if row["method"] == method]
            false_durable = sum(
                row["durable_prediction"]
                for row in selected
                if row["condition"] == "dependent_compliance"
            )
            all_durable = sum(row["durable_prediction"] for row in selected)
            expected = false_durable / all_durable if all_durable else 0.0
            self.assertAlmostEqual(summaries[method]["value"], expected)

    def test_ece_is_bounded(self):
        for method in P3.METHODS:
            rows = [row for row in self.scored if row["method"] == method]
            value = P3.ece(rows, self.config["ece_bins"])
            self.assertGreaterEqual(value, 0.0)
            self.assertLessEqual(value, 1.0)


if __name__ == "__main__":
    unittest.main()
