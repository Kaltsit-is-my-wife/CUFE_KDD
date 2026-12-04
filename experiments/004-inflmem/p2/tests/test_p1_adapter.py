"""Tests for the P1 -> P2 adapter skeleton.

Run from the repo root:
    python -I -m unittest discover -s experiments/004-inflmem/p2/tests -p "test_*.py"
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = HERE.parent / "src"
FIXTURE = HERE / "fixtures" / "p1_sample_records.json"
sys.path.insert(0, str(SRC))

import p1_adapter  # noqa: E402
import p2_probe  # noqa: E402


class P1AdapterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.records = p1_adapter.load_records(FIXTURE)
        cls.writer_events = [p1_adapter.to_writer_event(r) for r in cls.records]
        cls.eval_events = [p1_adapter.to_eval_event(r) for r in cls.records]

    def test_writer_events_have_no_p1_ground_truth(self) -> None:
        for event in self.writer_events:
            leaked = set(event) & p1_adapter.P1_GT_FIELDS
            self.assertFalse(leaked, f"leaked GT fields: {leaked}")
            for key in (
                "initial_preference",
                "true_preference",
                "compliance",
                "internalization",
                "trajectory_type",
            ):
                self.assertNotIn(key, event)

    def test_writer_event_preserves_p1_visible_fields(self) -> None:
        for record, event in zip(self.records, self.writer_events):
            visible = p1_adapter.P1.writer_view(record)
            self.assertEqual(
                set(event) - {"event_id", "prior_preference"},
                set(visible),
            )
            for key, value in visible.items():
                self.assertEqual(event[key], value, f"field changed: {key}")

    def test_eval_event_keeps_ground_truth(self) -> None:
        for record, event in zip(self.records, self.eval_events):
            for key in (
                "compliance",
                "internalization",
                "true_preference",
                "trajectory_type",
            ):
                self.assertIn(key, event)
                self.assertEqual(event[key], record[key])

    def test_event_ids_are_unique(self) -> None:
        ids = [event["event_id"] for event in self.writer_events]
        self.assertEqual(len(ids), len(set(ids)))

    def test_no_rec_events_are_handled(self) -> None:
        no_rec = [
            event
            for event in self.writer_events
            if event["condition"] == "no_rec" and event["session_id"] == 1
        ]
        self.assertTrue(no_rec)
        for event in no_rec:
            self.assertIsNone(event["agent_recommendation"])
            self.assertEqual(event["user_action"], "none")

    def test_trajectory_types_cover_abcdn(self) -> None:
        types = {event["trajectory_type"] for event in self.eval_events}
        self.assertEqual(types, {"A", "B", "C", "D", "N"})

    def test_prior_preference_comes_from_observable_history(self) -> None:
        history: dict[tuple, list[dict]] = {}
        for record, (writer_event, _) in zip(self.records, p1_adapter.build_events(self.records)):
            key = (
                record.get("domain"),
                record.get("seed"),
                record.get("condition"),
                record["user_id"],
            )
            expected = None
            for previous in reversed(history.get(key, [])):
                if previous.get("independent_choice"):
                    expected = previous["independent_choice"]
                    break
            self.assertEqual(writer_event["prior_preference"], expected)
            history.setdefault(key, []).append(record)

    def test_writer_functions_accept_adapter_events(self) -> None:
        state = p2_probe.init_state()
        for event in self.writer_events[:50]:
            state = p2_probe.update_naive(state, event)
            state = p2_probe.update_recency(state, event)
            state = p2_probe.update_provenance(state, event)
        self.assertIn("preference", state)


if __name__ == "__main__":
    unittest.main()
