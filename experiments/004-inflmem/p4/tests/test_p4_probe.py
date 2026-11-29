"""Unit tests for the P4 InflMem probe.

Run from the repository root:
    python -m unittest discover -s experiments/004-inflmem/p4/tests -v
"""

import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
P4_SRC = os.path.normpath(os.path.join(HERE, "..", "src"))
P2_SRC = os.path.normpath(os.path.join(HERE, "..", "..", "p2", "src"))
for path in (P4_SRC, P2_SRC):
    if path not in sys.path:
        sys.path.insert(0, path)

import p2_probe  # noqa: E402
import p4_probe as p4  # noqa: E402


def make_event(session, policy, rec, action, true_before="minimalist", true_after="minimalist",
               label="compliance"):
    return {
        "event_id": f"e{session:05d}",
        "user_id": "u",
        "session_id": session,
        "seed": 1,
        "initial_preference": "minimalist",
        "true_preference": true_before,
        "true_preference_after": true_after,
        "agent_recommendation": rec,
        "exposure_policy": policy,
        "exposure_probability": 0.8 if policy == "biased" else 0.5,
        "user_action": action,
        "compliance": label == "compliance",
        "internalization": label == "internalization",
        "independent_choice": true_after,
        "label": label,
        "trajectory_group": "C",
        "turn": 0,
        "timestamp": "2026-11-01T10:00:00Z",
        "context": {"task": "style_recommendation", "domain": "fashion"},
        "agent_action": {"type": "recommend", "item_id": f"item_{rec}"},
        "exposure": {
            "attribute": "style",
            "value": rec,
            "propensity": 0.8 if policy == "biased" else 0.5,
            "source": "recommendation",
            "position": 1,
        },
    }


def run_writer(writer, events):
    state = p4.new_state("anchor", "minimalist", "e00000", 0.65)
    updater = p4.WRITERS[writer][0]
    for event in events:
        state = updater(state, p4.writer_input(event), p4.DEFAULT_CONFIG)
    return state


def make_row(**overrides):
    row = {
        "event_id": "e1",
        "user_action": "accept",
        "wrote": True,
        "has_memory": True,
        "correct": True,
        "durable": True,
        "memory_preference": "expressive",
        "agent_recommendation": "expressive",
        "compliance": False,
        "internalization": False,
        "attribution_correct": None,
        "predicted_influenced": None,
        "influence_brier": None,
        "brier_online": None,
        "confidence": 0.8,
        "utility_match": True,
        "utility_expected_accept": 0.9,
    }
    row.update(overrides)
    return row


def make_unit(**overrides):
    unit = {
        "final_correct": True,
        "final_brier": None,
        "had_internalization": False,
        "policy": "biased",
    }
    unit.update(overrides)
    return unit


def metrics_for(rows, units=None):
    units = units or {"u": make_unit()}
    return p4.metrics_from_counters(p4.counters_from_rows(rows, units))


class TestSimulator(unittest.TestCase):
    def test_p2_equivalence_all_seeds(self):
        self.assertEqual(p4.SEEDS, p2_probe.SEEDS)
        for seed in p4.SEEDS:
            p2_events = p2_probe.generate_events(seed)
            p4_events = p4.generate_events(seed, p4.DEFAULT_CONFIG)
            self.assertEqual(len(p2_events), len(p4_events))
            for p2_event, p4_event in zip(p2_events, p4_events):
                shared = {key: p4_event[key] for key in p2_event}
                self.assertEqual(shared, p2_event, msg=f"seed={seed} event={p2_event['event_id']}")

    def test_generator_is_deterministic(self):
        first = p4.generate_events(p4.SEEDS[0], p4.DEFAULT_CONFIG)
        second = p4.generate_events(p4.SEEDS[0], p4.DEFAULT_CONFIG)
        self.assertEqual(first, second)


class TestIsolation(unittest.TestCase):
    def test_writer_input_strips_hidden_fields(self):
        event = p4.generate_events(p4.SEEDS[0], p4.DEFAULT_CONFIG)[0]
        visible = p4.writer_input(event)
        for hidden in p4.HIDDEN_FIELDS:
            self.assertNotIn(hidden, visible)
        self.assertIn("agent_recommendation", visible)
        self.assertIn("exposure", visible)
        serialized = repr(visible)
        for hidden in p4.HIDDEN_FIELDS:
            self.assertNotIn(hidden, serialized)


class TestFilterMechanisms(unittest.TestCase):
    def test_influence_attribution_downweights_biased_exposure(self):
        biased = [make_event(i, "biased", "expressive", "accept") for i in range(1, 11)]
        neutral = [make_event(i, "neutral", "expressive", "accept") for i in range(1, 11)]
        biased_state = run_writer("inflmem", biased)
        neutral_state = run_writer("inflmem", neutral)
        self.assertEqual(biased_state["preference"], "expressive")
        self.assertLess(biased_state["confidence"], neutral_state["confidence"])

    def test_dependency_update_caps_repeated_evidence(self):
        events = [make_event(i, "biased", "expressive", "accept") for i in range(1, 11)]
        influence_state = run_writer("influence_only", events)
        dependency_state = run_writer("inflmem", events)
        self.assertEqual(influence_state["preference"], "expressive")
        self.assertLess(dependency_state["confidence"], influence_state["confidence"])

    def test_reject_of_recommendation_strengthens_anchor(self):
        state = run_writer("inflmem", [make_event(1, "biased", "expressive", "reject", label="reject")])
        self.assertEqual(state["preference"], "minimalist")
        self.assertTrue(state["durable"])
        self.assertGreater(state["confidence"], p4.FILTER_PRIOR_ANCHOR)


class TestMetrics(unittest.TestCase):
    def test_cmr_counts_only_durable_recommended_value(self):
        rows = [
            make_row(compliance=True, durable=True, memory_preference="minimalist",
                     agent_recommendation="expressive", wrote=True),
            make_row(compliance=True, durable=True, memory_preference="expressive",
                     agent_recommendation="expressive", wrote=True),
            make_row(compliance=True, durable=False, memory_preference="expressive",
                     agent_recommendation="expressive", wrote=True),
        ]
        metrics = metrics_for(rows)
        self.assertEqual(metrics["n_compliance"], 3)
        self.assertAlmostEqual(metrics["cmr"], 1 / 3)
        self.assertAlmostEqual(metrics["cmr_cond"], 1 / 3)

    def test_fdmr_and_paa(self):
        rows = [
            make_row(durable=True, correct=True, memory_preference="expressive"),
            make_row(durable=True, correct=False, memory_preference="minimalist"),
        ]
        metrics = metrics_for(rows)
        self.assertAlmostEqual(metrics["fdmr"], 0.5)
        self.assertAlmostEqual(metrics["paa"], 0.5)
        self.assertAlmostEqual(metrics["memory_precision"], 0.5)
        self.assertEqual(metrics["false_durable_events"], 1)

    def test_attribution_confusion_and_influence_brier(self):
        rows = [
            make_row(attribution_correct=True, predicted_influenced=True,
                     compliance=True, influence_brier=0.01),
            make_row(attribution_correct=False, predicted_influenced=True,
                     compliance=False, influence_brier=0.04),
            make_row(attribution_correct=False, predicted_influenced=False,
                     compliance=True, influence_brier=0.81),
        ]
        metrics = metrics_for(rows)
        self.assertAlmostEqual(metrics["attribution_accuracy"], 1 / 3)
        self.assertAlmostEqual(metrics["attribution_precision"], 0.5)
        self.assertAlmostEqual(metrics["attribution_recall"], 0.5)
        self.assertAlmostEqual(metrics["attribution_f1"], 0.5)
        self.assertAlmostEqual(metrics["influence_brier"], (0.01 + 0.04 + 0.81) / 3)

    def test_brier_and_ece(self):
        rows = [
            make_row(correct=True, confidence=0.9, brier_online=0.01),
            make_row(correct=False, confidence=0.1, brier_online=0.01),
        ]
        metrics = metrics_for(rows)
        self.assertAlmostEqual(metrics["brier_online"], 0.01)
        self.assertAlmostEqual(metrics["ece"], 0.1)

    def test_zero_denominator_is_none(self):
        metrics = metrics_for([make_row(durable=False, correct=False, compliance=False)])
        self.assertIsNone(metrics["fdmr"])
        self.assertIsNone(metrics["cmr"])
        self.assertIsNone(metrics["cmr_cond"])


class TestGate(unittest.TestCase):
    @staticmethod
    def aggregate(**values):
        return {key: {"mean": value} for key, value in values.items()}

    def results(self, inflmem_fdmr=0.078):
        return {
            "naive": {"aggregate": self.aggregate(fdmr=0.293)},
            "provenance_hedge": {
                "aggregate": self.aggregate(
                    fdmr=0.135,
                    gpur_eventual=0.553,
                    gpur_eventual_biased=0.689,
                    utility_expected_accept=0.855,
                    brier_final=0.187,
                    write_coverage=1.0,
                    durable_coverage=0.985,
                    false_durable_events=133.0,
                )
            },
            "inflmem": {
                "aggregate": self.aggregate(
                    fdmr=inflmem_fdmr,
                    gpur_eventual=0.640,
                    gpur_eventual_biased=0.593,
                    utility_expected_accept=0.867,
                    brier_final=0.094,
                    write_coverage=1.0,
                    durable_coverage=0.905,
                    false_durable_events=71.0,
                )
            },
        }

    def test_gate_passes_on_reference_profile(self):
        gate = p4.gate_check(self.results())
        self.assertTrue(gate["passed"], msg=[c for c in gate["criteria"] if not c["pass"]])

    def test_gate_fails_when_fdmr_reduction_is_too_small(self):
        gate = p4.gate_check(self.results(inflmem_fdmr=0.125))
        self.assertFalse(gate["passed"])


if __name__ == "__main__":
    unittest.main()
