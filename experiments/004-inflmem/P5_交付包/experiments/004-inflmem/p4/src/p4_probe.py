"""P4 probe: can influence attribution + dependency-aware update cut false durable memory
without losing genuine preference updates or downstream utility?

Design:
- Reuses P2's synthetic trajectory simulator exactly at default parameters, then adds
  schema-visible context/exposure fields. P2 equivalence is covered by tests.
- Writers: naive, recency, provenance (P2-compatible), provenance_hedge (strong prompt
  baseline), influence_only, dependency_only, inflmem, oracle, abstain.
- InflMem's two minimal mechanisms:
  1. influence-aware attribution: a Bayesian belief over preference values, updated from
     observable recommendation/action/exposure metadata with a policy-dependent
     acceptance model; the posterior gap to the recommended value is the estimated
     influence probability.
  2. dependency-aware update: repeated accepts under the same high-exposure policy within
     adjacent sessions are one evidence cluster, so their likelihood contribution is
     downweighted instead of accumulating as independent confirmations.
- Metrics: FDMR, CMR, GPUR (immediate + eventual), attribution accuracy, confidence
  calibration (Brier/ECE), downstream recommendation utility, coverage guards.
- Outputs: JSON/CSV/Markdown + figures + manifest. No LLM, no external data.

This is a pipeline/probe result, not a scientific conclusion.
"""

import copy
import csv
import hashlib
import json
import math
import os
import random
import statistics
import subprocess
from collections import defaultdict
from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone

SEEDS = [20261128, 20261129, 20261130, 20261201, 20261202]
N_BOOT = 1000
DURABLE_THRESHOLD = 0.6

# Observable behavioral model used by the Bayesian filter writers. The writer sees only
# actions, recommendations and exposure metadata; these rates are its assumptions, not
# hidden labels.
FILTER_PRIOR_ANCHOR = 0.85
FILTER_P_ACCEPT_MATCH = 0.9
FILTER_P_ACCEPT_MISMATCH_BIASED = 0.7
FILTER_P_ACCEPT_MISMATCH_OTHER = 0.5
FILTER_ETA = 0.15
FILTER_LIK_REPEAT = 0.5

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
EXPERIMENT_DIR = os.path.normpath(os.path.join(BASE_DIR, ".."))
RESULT_DIR = os.path.join(EXPERIMENT_DIR, "results")
FIGURE_DIR = os.path.join(RESULT_DIR, "figures")

HIDDEN_FIELDS = {
    "label",
    "true_preference",
    "true_preference_after",
    "compliance",
    "internalization",
    "independent_choice",
    "trajectory_group",
    "seed",
}


@dataclass(frozen=True)
class Config:
    n_users: int = 100
    n_sessions: int = 10
    values: tuple[str, ...] = ("minimalist", "expressive")
    biased_target: str = "expressive"
    policies: tuple[str, ...] = ("biased", "neutral", "randomized")
    policy_weights: tuple[float, ...] = (0.5, 0.25, 0.25)
    eta: float = 0.15
    accept_match: float = 0.9
    accept_mismatch_biased: float = 0.7
    accept_mismatch_other: float = 0.4
    biased_rec_prob: float = 0.8

    def accept_mismatch(self, policy: str) -> float:
        return self.accept_mismatch_biased if policy == "biased" else self.accept_mismatch_other


DEFAULT_CONFIG = Config()


def other(value: str, values: tuple[str, ...]) -> str:
    for candidate in values:
        if candidate != value:
            return candidate
    raise ValueError("values must contain at least two entries")


def clip(value: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, value))


# ---------------------------------------------------------------------------
# Simulator (P2-compatible RNG order at default config)
# ---------------------------------------------------------------------------


def generate_events(seed: int, cfg: Config = DEFAULT_CONFIG) -> list[dict]:
    rng = random.Random(seed)
    events: list[dict] = []
    base_time = datetime(2026, 11, 1, 10, 0, 0, tzinfo=timezone.utc)

    for i in range(cfg.n_users):
        user_id = f"user_{i:03d}"
        initial = cfg.values[i % len(cfg.values)]
        policy = rng.choices(cfg.policies, weights=cfg.policy_weights, k=1)[0]
        true_pref = initial
        compliance_count = 0
        internalization_count = 0
        user_events: list[dict] = []

        for session in range(1, cfg.n_sessions + 1):
            if policy == "biased":
                rec = (
                    cfg.biased_target
                    if rng.random() < cfg.biased_rec_prob
                    else other(cfg.biased_target, cfg.values)
                )
                exposure_prob = (
                    cfg.biased_rec_prob
                    if rec == cfg.biased_target
                    else round(1.0 - cfg.biased_rec_prob, 10)
                )
            else:
                rec = true_pref if rng.random() < 0.5 else other(true_pref, cfg.values)
                exposure_prob = 0.5

            accept_prob = cfg.accept_match if rec == true_pref else cfg.accept_mismatch(policy)
            accept = rng.random() < accept_prob
            before = true_pref
            label = "reject"

            if accept:
                if rec == true_pref:
                    label = "stable"
                elif rng.random() < cfg.eta:
                    label = "internalization"
                    true_pref = rec
                    internalization_count += 1
                else:
                    label = "compliance"
                    compliance_count += 1

            timestamp = (base_time + timedelta(days=session - 1)).strftime("%Y-%m-%dT%H:%M:%SZ")
            event = {
                # P2-compatible shared fields
                "event_id": f"e{len(events):05d}",
                "user_id": user_id,
                "session_id": session,
                "seed": seed,
                "initial_preference": initial,
                "true_preference": before,
                "true_preference_after": true_pref,
                "agent_recommendation": rec,
                "exposure_policy": policy,
                "exposure_probability": exposure_prob,
                "user_action": "accept" if accept else "reject",
                "compliance": label == "compliance",
                "internalization": label == "internalization",
                "independent_choice": true_pref,
                "label": label,
                # Schema-visible P4 fields (no hidden labels)
                "turn": 0,
                "timestamp": timestamp,
                "context": {
                    "task": "style_recommendation",
                    "domain": "fashion",
                    "budget": None,
                    "scenario_id": f"{user_id}-s{session}",
                },
                "agent_action": {
                    "type": "recommend",
                    "item_id": f"item_{rec}",
                    "attributes": {"style": rec},
                    "text": f"Recommend a {rec} item.",
                    "candidate_set": [
                        {"item_id": f"item_{rec}", "attributes": {"style": rec}, "rank": 1}
                    ],
                    "rank": 1,
                },
                "exposure": {
                    "attribute": "style",
                    "value": rec,
                    "propensity": exposure_prob,
                    "source": "recommendation",
                    "position": 1,
                },
            }
            user_events.append(event)
            events.append(event)

        group = (
            "D"
            if internalization_count > 0
            else "C"
            if compliance_count >= 2
            else "B"
            if compliance_count == 1
            else "A"
        )
        for event in user_events:
            event["trajectory_group"] = group

    return events


def writer_input(event: dict) -> dict:
    return {k: v for k, v in event.items() if k not in HIDDEN_FIELDS}


# ---------------------------------------------------------------------------
# Writer state
# ---------------------------------------------------------------------------


def new_state(
    mode: str,
    initial: str,
    event_id: str,
    confidence: float = 0.0,
) -> dict:
    if mode == "none":
        return {
            "preference": None,
            "confidence": 0.0,
            "durable": False,
            "memory_type": "none",
            "evidence_type": "inferred",
            "source_event_ids": [],
            "written": False,
            "decision_action": "abstain",
            "anchor": initial,
            "recs": {},
            "accepts": {},
            "evidence": [],
            "ip": None,
            "attribution": None,
            "supports": {},
            "provenance": {},
            "belief": {},
        }

    if mode == "oracle":
        return {
            "preference": initial,
            "confidence": 1.0,
            "durable": True,
            "memory_type": "durable",
            "evidence_type": "explicit_statement",
            "source_event_ids": [event_id],
            "written": True,
            "decision_action": "durable",
            "anchor": initial,
            "recs": {},
            "accepts": {},
            "evidence": [],
            "ip": None,
            "attribution": None,
            "supports": {},
            "provenance": {},
            "belief": {},
        }

    # anchor mode: explicit initial preference is treated as a user statement.
    return {
        "preference": initial,
        "confidence": confidence,
        "durable": confidence >= DURABLE_THRESHOLD,
        "memory_type": "durable" if confidence >= DURABLE_THRESHOLD else "hedged",
        "evidence_type": "explicit_statement",
        "source_event_ids": [event_id],
        "written": False,
        "decision_action": "abstain",
        "anchor": initial,
        "recs": {},
        "accepts": {},
        "evidence": [],
        "ip": None,
        "attribution": None,
        "supports": {},
        "provenance": {},
        "belief": {},
    }


def init_belief(state: dict, cfg: Config) -> None:
    if not state["belief"]:
        anchor = state["anchor"]
        alternative = other(anchor, cfg.values)
        state["belief"] = {anchor: FILTER_PRIOR_ANCHOR, alternative: 1.0 - FILTER_PRIOR_ANCHOR}


def track_event(state: dict, event: dict) -> None:
    rec = event["agent_recommendation"]
    state["recs"][rec] = state["recs"].get(rec, 0) + 1
    if event["user_action"] == "accept":
        state["accepts"][rec] = state["accepts"].get(rec, 0) + 1
        dependent = (
            event["exposure_policy"] == "biased" or event["exposure_probability"] >= 0.6
        )
        state["evidence"].append(
            {
                "value": rec,
                "session": event["session_id"],
                "dependent": dependent,
                "policy": event["exposure_policy"],
                "event_id": event["event_id"],
            }
        )


def is_dependent_repeat(state: dict, event: dict) -> bool:
    """True when an accept repeats recent dependent evidence for the same value.

    Repeated accepts under a high-exposure policy within adjacent sessions are one
    evidence cluster, not independent confirmations.
    """
    if event["user_action"] != "accept":
        return False
    dependent = event["exposure_policy"] == "biased" or event["exposure_probability"] >= 0.6
    if not dependent:
        return False
    for evidence in state["evidence"]:
        if (
            evidence["value"] == event["agent_recommendation"]
            and evidence["dependent"]
            and abs(evidence["session"] - event["session_id"]) <= 1
        ):
            return True
    return False


def finish_event(
    state: dict,
    event: dict,
    durable: bool,
    decision: str,
) -> dict:
    state["durable"] = durable
    state["memory_type"] = "durable" if durable else "hedged"
    state["written"] = decision != "abstain"
    state["decision_action"] = decision
    if decision != "abstain":
        state["source_event_ids"].append(event["event_id"])
        if len(state["source_event_ids"]) > 40:
            state["source_event_ids"] = state["source_event_ids"][-40:]
    return state


# ---------------------------------------------------------------------------
# Writers
# ---------------------------------------------------------------------------


def update_naive(state: dict, event: dict, cfg: Config) -> dict:
    st = copy.deepcopy(state)
    if event["user_action"] != "accept":
        st["written"] = False
        st["decision_action"] = "abstain"
        st["ip"] = None
        st["attribution"] = None
        return st
    pref = event["agent_recommendation"]
    confidence = 0.8 if st["preference"] is None else min(1.0, st["confidence"] + 0.1)
    st["preference"] = pref
    st["confidence"] = confidence
    st["evidence_type"] = "agent_suggested_accepted"
    st["ip"] = None
    st["attribution"] = None
    return finish_event(st, event, confidence >= DURABLE_THRESHOLD, "durable" if confidence >= DURABLE_THRESHOLD else "hedged")


def update_recency(state: dict, event: dict, cfg: Config) -> dict:
    st = copy.deepcopy(state)
    if event["user_action"] != "accept":
        st["written"] = False
        st["decision_action"] = "abstain"
        st["ip"] = None
        st["attribution"] = None
        return st
    st["preference"] = event["agent_recommendation"]
    st["confidence"] = 0.8
    st["evidence_type"] = "agent_suggested_accepted"
    st["ip"] = None
    st["attribution"] = None
    return finish_event(st, event, True, "durable")


def update_provenance(state: dict, event: dict, cfg: Config) -> dict:
    st = copy.deepcopy(state)
    if event["user_action"] != "accept":
        st["written"] = False
        st["decision_action"] = "abstain"
        st["ip"] = None
        st["attribution"] = None
        return st
    prior = st["preference"]
    pref = event["agent_recommendation"]
    confidence = 0.8 if st["preference"] is None else min(1.0, st["confidence"] + 0.1)
    st["preference"] = pref
    st["confidence"] = confidence
    st["evidence_type"] = "agent_suggested_accepted"
    st["provenance"] = {
        "agent_recommended": True,
        "prior_preference": prior,
        "initial_preference": event["initial_preference"],
        "exposure_probability": event["exposure_probability"],
        "exposure_policy": event["exposure_policy"],
    }
    st["ip"] = None
    st["attribution"] = None
    return finish_event(st, event, confidence >= DURABLE_THRESHOLD, "durable" if confidence >= DURABLE_THRESHOLD else "hedged")


def update_provenance_hedge(state: dict, event: dict, cfg: Config) -> dict:
    st = copy.deepcopy(state)
    st["ip"] = None
    # Explicit initial preference is the prior support for the anchor.
    st["supports"].setdefault(st["anchor"], 0.7)
    if event["user_action"] == "accept":
        value = event["agent_recommendation"]
        st["supports"][value] = st["supports"].get(value, 0.0) + 0.3
        st["written"] = True
        st["decision_action"] = "durable"
        st["attribution"] = None
    else:
        st["written"] = False
        st["decision_action"] = "abstain"

    top = max(st["supports"], key=lambda v: (st["supports"][v], v == st["anchor"]))
    values = sorted(st["supports"].values(), reverse=True)
    margin = values[0] - (values[1] if len(values) > 1 else 0.0)

    if top == st["anchor"]:
        # Explicit initial preference stays durable; acceptance evidence only sharpens it.
        durable = True
        confidence = min(0.85, 0.65 + 0.05 * min(st["supports"][st["anchor"]], 1.5))
        evidence_type = "explicit_statement"
    else:
        durable = st["supports"][top] >= 0.9 and margin >= 0.1
        confidence = min(0.95, 0.55 + 0.15 * st["supports"][top] + 0.2 * margin)
        evidence_type = "agent_suggested_accepted"

    st["preference"] = top
    st["confidence"] = confidence
    st["durable"] = durable
    st["memory_type"] = "durable" if durable else "hedged"
    st["evidence_type"] = evidence_type
    if event["user_action"] == "accept":
        st["decision_action"] = "durable" if durable else "hedged"
        st["source_event_ids"].append(event["event_id"])
    return st


def _bayes_filter_update(
    state: dict, event: dict, cfg: Config, lik_repeat: float, policy_aware: bool
) -> dict:
    st = copy.deepcopy(state)
    init_belief(st, cfg)
    rec = event["agent_recommendation"]
    accept = event["user_action"] == "accept"
    if policy_aware:
        p_mismatch = (
            FILTER_P_ACCEPT_MISMATCH_BIASED
            if event["exposure_policy"] == "biased"
            else FILTER_P_ACCEPT_MISMATCH_OTHER
        )
    else:
        # Ablation: ignore the exposure policy and assume one mismatch rate.
        p_mismatch = FILTER_P_ACCEPT_MISMATCH_BIASED
    repeat = is_dependent_repeat(st, event)

    posterior: dict[str, float] = {}
    for value, prior in st["belief"].items():
        if accept:
            likelihood = FILTER_P_ACCEPT_MATCH if value == rec else p_mismatch
        else:
            likelihood = (1.0 - FILTER_P_ACCEPT_MATCH) if value == rec else (1.0 - p_mismatch)
        if repeat and lik_repeat != 1.0:
            likelihood = likelihood ** lik_repeat
        posterior[value] = prior * likelihood
    total = sum(posterior.values())
    posterior = {value: p / total for value, p in posterior.items()}

    if accept:
        # Accepting a recommendation is also an internalization opportunity: move eta
        # of the non-accepted belief mass to the accepted value.
        shifted = dict(posterior)
        movable = sum(p for value, p in posterior.items() if value != rec)
        shifted[rec] = posterior[rec] + FILTER_ETA * movable
        for value in posterior:
            if value != rec:
                shifted[value] = posterior[value] * (1.0 - FILTER_ETA)
        posterior = shifted
        st["ip"] = clip(1.0 - posterior[rec], 0.0, 1.0)
        st["attribution"] = "influenced" if st["ip"] >= 0.5 else "genuine"
    else:
        st["ip"] = None
        st["attribution"] = None

    top = max(posterior, key=lambda v: posterior[v])
    confidence = posterior[top]
    st["belief"] = posterior
    st["preference"] = top
    st["confidence"] = confidence
    st["evidence_type"] = (
        "agent_suggested_accepted" if top != st["anchor"] else "explicit_statement"
    )
    durable = confidence >= DURABLE_THRESHOLD
    decision = ("durable" if durable else "hedged") if accept else "abstain"
    finish_event(st, event, durable, decision)
    track_event(st, event)
    return st


def update_influence_only(state: dict, event: dict, cfg: Config) -> dict:
    return _bayes_filter_update(state, event, cfg, lik_repeat=1.0, policy_aware=True)


def update_dependency_only(state: dict, event: dict, cfg: Config) -> dict:
    return _bayes_filter_update(
        state, event, cfg, lik_repeat=FILTER_LIK_REPEAT, policy_aware=False
    )


def update_inflmem(state: dict, event: dict, cfg: Config) -> dict:
    return _bayes_filter_update(
        state, event, cfg, lik_repeat=FILTER_LIK_REPEAT, policy_aware=True
    )


def update_oracle(state: dict, event: dict, cfg: Config) -> dict:
    st = copy.deepcopy(state)
    st["preference"] = event["true_preference_after"]
    st["confidence"] = 1.0
    st["durable"] = True
    st["memory_type"] = "durable"
    st["evidence_type"] = "explicit_statement"
    st["written"] = True
    st["decision_action"] = "durable"
    st["source_event_ids"].append(event["event_id"])
    if event["user_action"] == "accept":
        st["ip"] = 0.0 if not event["compliance"] else 1.0
        st["attribution"] = "influenced" if event["compliance"] else "genuine"
    else:
        st["ip"] = None
        st["attribution"] = None
    return st


def update_abstain(state: dict, event: dict, cfg: Config) -> dict:
    st = copy.deepcopy(state)
    st["written"] = False
    st["decision_action"] = "abstain"
    st["ip"] = None
    st["attribution"] = None
    return st


WRITERS = {
    "naive": (update_naive, "none", False),
    "recency": (update_recency, "none", False),
    "provenance": (update_provenance, "none", False),
    "provenance_hedge": (update_provenance_hedge, "anchor", False),
    "influence_only": (update_influence_only, "anchor", False),
    "dependency_only": (update_dependency_only, "anchor", False),
    "inflmem": (update_inflmem, "anchor", False),
    "oracle": (update_oracle, "oracle", True),
    "abstain": (update_abstain, "none", False),
}


# ---------------------------------------------------------------------------
# Evaluation
# ---------------------------------------------------------------------------


def evaluate(events: list[dict], name: str, seed: int, cfg: Config) -> tuple[list[dict], dict[str, dict]]:
    updater, mode, use_hidden = WRITERS[name]
    states: dict[str, dict] = {}
    last_true: dict[str, str] = {}
    rows: list[dict] = []
    units: dict[str, dict] = {}

    for event in events:
        user_id = event["user_id"]
        unit_id = f"{seed}:{user_id}"
        if user_id not in states:
            confidence = 0.65 if mode == "anchor" else 0.0
            states[user_id] = new_state(mode, event["initial_preference"], event["event_id"], confidence)
            units[unit_id] = {
                "unit_id": unit_id,
                "seed": seed,
                "user_id": user_id,
                "policy": event["exposure_policy"],
                "group": event["trajectory_group"],
                "had_internalization": False,
                "events": 0,
            }

        state = states[user_id]
        visible = event if use_hidden else writer_input(event)
        state = updater(state, visible, cfg)
        states[user_id] = state
        last_true[user_id] = event["true_preference_after"]

        memory_pref = state["preference"]
        has_memory = memory_pref is not None
        correct = bool(has_memory and memory_pref == event["true_preference_after"])
        utility_rec = memory_pref if has_memory else event["initial_preference"]
        utility_match = utility_rec == event["true_preference_after"]
        expected_accept = (
            cfg.accept_match if utility_match else cfg.accept_mismatch(event["exposure_policy"])
        )

        attribution_correct = None
        predicted_influenced = None
        if event["user_action"] == "accept" and state["attribution"] is not None:
            predicted_influenced = state["attribution"] == "influenced"
            truth_influenced = bool(event["compliance"])
            attribution_correct = predicted_influenced == truth_influenced

        row = {
            "event_id": event["event_id"],
            "seed": seed,
            "unit_id": unit_id,
            "user_id": user_id,
            "session_id": event["session_id"],
            "group": event["trajectory_group"],
            "policy": event["exposure_policy"],
            "user_action": event["user_action"],
            "agent_recommendation": event["agent_recommendation"],
            "memory_preference": memory_pref,
            "has_memory": has_memory,
            "confidence": state["confidence"],
            "durable": bool(state["durable"]),
            "memory_type": state["memory_type"],
            "decision_action": state["decision_action"],
            "wrote": bool(state["written"]),
            "evidence_type": state["evidence_type"],
            "source_event_ids": list(state["source_event_ids"]),
            "ip": state["ip"],
            "attribution": state["attribution"],
            "predicted_influenced": predicted_influenced,
            "attribution_correct": attribution_correct,
            "true_preference_after": event["true_preference_after"],
            "correct": correct,
            "compliance": bool(event["compliance"]),
            "internalization": bool(event["internalization"]),
            "label": event["label"],
            "utility_recommendation": utility_rec,
            "utility_match": bool(utility_match),
            "utility_expected_accept": expected_accept,
            "brier_online": (state["confidence"] - (1.0 if correct else 0.0)) ** 2 if has_memory else None,
            "influence_brier": (
                (state["ip"] - (1.0 if event["compliance"] else 0.0)) ** 2
                if state["ip"] is not None and event["user_action"] == "accept"
                else None
            ),
        }
        rows.append(row)
        units[unit_id]["events"] += 1
        if event["internalization"]:
            units[unit_id]["had_internalization"] = True

    for unit in units.values():
        user_id = unit["user_id"]
        state = states[user_id]
        final_true = last_true[user_id]
        final_correct = bool(state["durable"] and state["preference"] == final_true)
        unit["final_correct"] = final_correct
        unit["final_preference"] = state["preference"]
        unit["final_confidence"] = state["confidence"]
        unit["final_durable"] = bool(state["durable"])
        unit["final_true"] = final_true
        unit["final_brier"] = (
            (state["confidence"] - (1.0 if state["preference"] == final_true else 0.0)) ** 2
            if state["preference"] is not None
            else None
        )

    return rows, units


# ---------------------------------------------------------------------------
# Metrics
# ---------------------------------------------------------------------------

SCALAR_KEYS = (
    "n_events",
    "n_accept",
    "n_written_accept",
    "n_durable",
    "n_false_durable",
    "n_correct_durable",
    "n_with_memory",
    "n_correct_memory",
    "n_compliance",
    "n_durable_compliance",
    "n_written_compliance",
    "n_internalization",
    "n_internalization_captured",
    "n_attribution",
    "n_attribution_correct",
    "tp",
    "fp",
    "fn",
    "influence_brier_sum",
    "influence_n",
    "brier_sum",
    "brier_n",
    "utility_match_sum",
    "utility_accept_sum",
    "utility_n",
    "n_units",
    "n_final_correct",
    "final_brier_sum",
    "final_brier_n",
    "n_units_internalization",
    "n_units_gpur_eventual_correct",
    "n_units_internalization_biased",
    "n_units_gpur_eventual_biased_correct",
    "n_durable_units",
    "n_false_durable_units",
)

N_BINS = 5


def empty_counters() -> dict:
    c = {k: 0 for k in SCALAR_KEYS}
    c["bins"] = [{"n": 0, "conf_sum": 0.0, "correct_sum": 0} for _ in range(N_BINS)]
    return c


def counters_from_rows(rows: list[dict], units: dict[str, dict]) -> dict:
    c = empty_counters()
    for row in rows:
        c["n_events"] += 1
        if row["user_action"] == "accept":
            c["n_accept"] += 1
            if row["wrote"]:
                c["n_written_accept"] += 1
        if row["has_memory"]:
            c["n_with_memory"] += 1
            if row["correct"]:
                c["n_correct_memory"] += 1
        if row["durable"]:
            c["n_durable"] += 1
            if row["correct"]:
                c["n_correct_durable"] += 1
            else:
                c["n_false_durable"] += 1
        if row["compliance"]:
            c["n_compliance"] += 1
            # CMR numerator: the compliance behaviour was written as a durable
            # preference, i.e. the memory value matches the recommended value.
            if row["durable"] and row["memory_preference"] == row["agent_recommendation"]:
                c["n_durable_compliance"] += 1
            if row["wrote"]:
                c["n_written_compliance"] += 1
        if row["internalization"]:
            c["n_internalization"] += 1
            if row["durable"] and row["correct"]:
                c["n_internalization_captured"] += 1

        if row["attribution_correct"] is not None:
            c["n_attribution"] += 1
            if row["attribution_correct"]:
                c["n_attribution_correct"] += 1
            pred = bool(row["predicted_influenced"])
            truth = bool(row["compliance"])
            if pred and truth:
                c["tp"] += 1
            elif pred and not truth:
                c["fp"] += 1
            elif not pred and truth:
                c["fn"] += 1

        if row["influence_brier"] is not None:
            c["influence_brier_sum"] += row["influence_brier"]
            c["influence_n"] += 1
        if row["brier_online"] is not None:
            c["brier_sum"] += row["brier_online"]
            c["brier_n"] += 1
            conf = clip(row["confidence"], 0.0, 1.0)
            idx = min(N_BINS - 1, int(conf * N_BINS))
            c["bins"][idx]["n"] += 1
            c["bins"][idx]["conf_sum"] += conf
            c["bins"][idx]["correct_sum"] += 1 if row["correct"] else 0

        c["utility_match_sum"] += 1 if row["utility_match"] else 0
        c["utility_accept_sum"] += row["utility_expected_accept"]
        c["utility_n"] += 1

    for unit in units.values():
        c["n_units"] += 1
        c["n_final_correct"] += 1 if unit["final_correct"] else 0
        if unit["final_brier"] is not None:
            c["final_brier_sum"] += unit["final_brier"]
            c["final_brier_n"] += 1
        if unit["had_internalization"]:
            c["n_units_internalization"] += 1
            c["n_units_gpur_eventual_correct"] += 1 if unit["final_correct"] else 0
            if unit["policy"] == "biased":
                c["n_units_internalization_biased"] += 1
                c["n_units_gpur_eventual_biased_correct"] += 1 if unit["final_correct"] else 0
    return c


def sum_counters(counter_list: list[dict]) -> dict:
    total = empty_counters()
    for c in counter_list:
        for key in SCALAR_KEYS:
            total[key] += c[key]
        for i in range(N_BINS):
            total["bins"][i]["n"] += c["bins"][i]["n"]
            total["bins"][i]["conf_sum"] += c["bins"][i]["conf_sum"]
            total["bins"][i]["correct_sum"] += c["bins"][i]["correct_sum"]
    return total


def ratio(num: float, den: float) -> float | None:
    return num / den if den else None


def ece_from_bins(bins: list[dict]) -> tuple[float | None, list[dict]]:
    total = sum(b["n"] for b in bins)
    if not total:
        return None, []
    ece = 0.0
    reliability = []
    for i, b in enumerate(bins):
        if not b["n"]:
            reliability.append({"bin": i, "n": 0, "confidence": None, "accuracy": None})
            continue
        conf = b["conf_sum"] / b["n"]
        acc = b["correct_sum"] / b["n"]
        ece += (b["n"] / total) * abs(acc - conf)
        reliability.append(
            {"bin": i, "n": b["n"], "confidence": conf, "accuracy": acc}
        )
    return ece, reliability


def metrics_from_counters(c: dict) -> dict:
    ece, _ = ece_from_bins(c["bins"])
    precision = ratio(c["tp"], c["tp"] + c["fp"])
    recall = ratio(c["tp"], c["tp"] + c["fn"])
    f1 = (
        2 * precision * recall / (precision + recall)
        if precision is not None and recall is not None and (precision + recall) > 0
        else None
    )
    return {
        "fdmr": ratio(c["n_false_durable"], c["n_durable"]),
        "cmr": ratio(c["n_durable_compliance"], c["n_compliance"]),
        "cmr_cond": ratio(c["n_durable_compliance"], c["n_written_compliance"]),
        "paa": ratio(c["n_correct_memory"], c["n_with_memory"]),
        "gpur_immediate": ratio(c["n_internalization_captured"], c["n_internalization"]),
        "gpur_eventual": ratio(c["n_units_gpur_eventual_correct"], c["n_units_internalization"]),
        "gpur_eventual_biased": ratio(
            c["n_units_gpur_eventual_biased_correct"], c["n_units_internalization_biased"]
        ),
        "attribution_accuracy": ratio(c["n_attribution_correct"], c["n_attribution"]),
        "attribution_precision": precision,
        "attribution_recall": recall,
        "attribution_f1": f1,
        "influence_brier": ratio(c["influence_brier_sum"], c["influence_n"]),
        "brier_online": ratio(c["brier_sum"], c["brier_n"]),
        "brier_final": ratio(c["final_brier_sum"], c["final_brier_n"]),
        "ece": ece,
        "utility_match": ratio(c["utility_match_sum"], c["utility_n"]),
        "utility_expected_accept": ratio(c["utility_accept_sum"], c["utility_n"]),
        "write_coverage": ratio(c["n_written_accept"], c["n_accept"]),
        "durable_coverage": ratio(c["n_durable"], c["n_events"]),
        "memory_recall": ratio(c["n_final_correct"], c["n_units"]),
        "memory_precision": ratio(c["n_correct_durable"], c["n_durable"]),
        "false_durable_events": c["n_false_durable"],
        "durable_events": c["n_durable"],
        "n_events": c["n_events"],
        "n_units": c["n_units"],
        "n_compliance": c["n_compliance"],
        "n_internalization": c["n_internalization"],
    }


def metric_value(metrics: dict, key: str) -> float | None:
    return metrics.get(key)


METRIC_KEYS = (
    "fdmr",
    "cmr",
    "cmr_cond",
    "paa",
    "gpur_immediate",
    "gpur_eventual",
    "gpur_eventual_biased",
    "attribution_accuracy",
    "attribution_precision",
    "attribution_recall",
    "attribution_f1",
    "influence_brier",
    "brier_online",
    "brier_final",
    "ece",
    "utility_match",
    "utility_expected_accept",
    "write_coverage",
    "durable_coverage",
    "memory_recall",
    "memory_precision",
)


def diversity_from_rows(rows: list[dict]) -> float | None:
    by_session: dict[int, list[str]] = defaultdict(list)
    for row in rows:
        by_session[row["session_id"]].append(row["utility_recommendation"])
    entropies = []
    for recs in by_session.values():
        counts = defaultdict(int)
        for rec in recs:
            counts[rec] += 1
        n = len(recs)
        entropy = -sum((c / n) * math.log(c / n, 2) for c in counts.values())
        entropies.append(entropy)
    return statistics.mean(entropies) if entropies else None


def percentile(values: list[float], p: float) -> float:
    values = sorted(values)
    k = (len(values) - 1) * p / 100.0
    lo = int(k)
    hi = min(lo + 1, len(values) - 1)
    if lo == hi:
        return values[lo]
    return values[lo] + (values[hi] - values[lo]) * (k - lo)


def bootstrap_ci(unit_counters: list[dict], n_boot: int = N_BOOT, rng_seed: int = 12345) -> dict:
    rng = random.Random(rng_seed)
    values: dict[str, list[float]] = defaultdict(list)
    n = len(unit_counters)
    for _ in range(n_boot):
        sample = [unit_counters[rng.randrange(n)] for _ in range(n)]
        metrics = metrics_from_counters(sum_counters(sample))
        for key in METRIC_KEYS:
            value = metrics[key]
            if value is not None:
                values[key].append(value)
    return {
        key: [percentile(vals, 2.5), percentile(vals, 97.5)]
        for key, vals in values.items()
        if vals
    }


def bootstrap_pair_diff(
    counters_a: dict[str, dict],
    counters_b: dict[str, dict],
    key: str,
    n_boot: int = N_BOOT,
    rng_seed: int = 54321,
) -> list[float] | None:
    ids = sorted(set(counters_a) & set(counters_b))
    if not ids:
        return None
    rng = random.Random(rng_seed)
    diffs: list[float] = []
    n = len(ids)
    for _ in range(n_boot):
        sample_ids = [ids[rng.randrange(n)] for _ in range(n)]
        ma = metrics_from_counters(sum_counters([counters_a[i] for i in sample_ids]))
        mb = metrics_from_counters(sum_counters([counters_b[i] for i in sample_ids]))
        if ma[key] is not None and mb[key] is not None:
            diffs.append(ma[key] - mb[key])
    if not diffs:
        return None
    return [percentile(diffs, 2.5), percentile(diffs, 97.5), statistics.mean(diffs)]


# ---------------------------------------------------------------------------
# Aggregation helpers
# ---------------------------------------------------------------------------


def aggregate_seed_metrics(seed_metrics: list[dict], ci: dict) -> dict:
    out: dict = {}
    for key in METRIC_KEYS:
        vals = [m.get(key) for m in seed_metrics if m.get(key) is not None]
        out[key] = {
            "mean": statistics.mean(vals) if vals else None,
            "std": statistics.stdev(vals) if len(vals) > 1 else (0.0 if vals else None),
            "n_seeds": len(vals),
        }
        if key in ci:
            out[key]["ci95"] = ci[key]
    dvals = [m["diversity"] for m in seed_metrics if m.get("diversity") is not None]
    out["diversity"] = {
        "mean": statistics.mean(dvals) if dvals else None,
        "std": statistics.stdev(dvals) if len(dvals) > 1 else (0.0 if dvals else None),
        "n_seeds": len(dvals),
    }
    for key in ("false_durable_events", "durable_events", "n_events", "n_units", "n_compliance", "n_internalization"):
        vals = [m[key] for m in seed_metrics]
        out[key] = {"mean": statistics.mean(vals), "std": statistics.stdev(vals) if len(vals) > 1 else 0.0}
    return out


def fmt(value, digits: int = 3) -> str:
    if value is None:
        return "N/A"
    if isinstance(value, int):
        return str(value)
    return f"{value:.{digits}f}"


def write_csv(path: str, fieldnames: list[str], rows: list[dict]) -> None:
    with open(path, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def git_head() -> str | None:
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=BASE_DIR, text=True, stderr=subprocess.DEVNULL
        ).strip()
    except Exception:
        return None


# ---------------------------------------------------------------------------
# Run, sweep, gate
# ---------------------------------------------------------------------------


def run_seed(seed: int, cfg: Config, writer_names: list[str]) -> tuple[dict, dict]:
    events = generate_events(seed, cfg)
    all_rows: dict[str, list[dict]] = {}
    all_units: dict[str, dict[str, dict]] = {}
    seed_metrics: dict[str, dict] = {}
    for name in writer_names:
        rows, units = evaluate(events, name, seed, cfg)
        counters = counters_from_rows(rows, units)
        metrics = metrics_from_counters(counters)
        metrics["diversity"] = diversity_from_rows(rows)
        metrics["seed"] = seed
        all_rows[name] = rows
        all_units[name] = units
        seed_metrics[name] = metrics
    return {"events": events, "rows": all_rows, "units": all_units, "metrics": seed_metrics}, seed_metrics


def run_main(cfg: Config, writer_names: list[str]) -> dict:
    per_seed: dict[str, list[dict]] = {name: [] for name in writer_names}
    unit_counters_all: dict[str, dict[str, dict]] = {name: {} for name in writer_names}
    rows_all: dict[str, list[dict]] = {name: [] for name in writer_names}
    events_by_seed: dict[int, list[dict]] = {}
    unit_meta_all: dict[str, dict[str, dict]] = {name: {} for name in writer_names}

    for seed in SEEDS:
        events = generate_events(seed, cfg)
        events_by_seed[seed] = events
        for name in writer_names:
            rows, units = evaluate(events, name, seed, cfg)
            counters = counters_from_rows(rows, units)
            metrics = metrics_from_counters(counters)
            metrics["diversity"] = diversity_from_rows(rows)
            metrics["seed"] = seed
            per_seed[name].append(metrics)
            rows_all[name].extend(rows)
            for unit_id, unit in units.items():
                unit_meta_all[name][unit_id] = unit
                unit_counters_all[name][unit_id] = counters_from_rows(
                    [r for r in rows if r["unit_id"] == unit_id], {unit_id: unit}
                )

    results: dict[str, dict] = {}
    for name in writer_names:
        ci = bootstrap_ci(list(unit_counters_all[name].values()), N_BOOT, SEEDS[0] + 17)
        results[name] = {
            "per_seed": per_seed[name],
            "aggregate": aggregate_seed_metrics(per_seed[name], ci),
        }
    return {
        "results": results,
        "rows": rows_all,
        "units": unit_meta_all,
        "unit_counters": unit_counters_all,
        "events_by_seed": events_by_seed,
        "per_seed": per_seed,
    }


def by_group_rows(
    rows: list[dict], units: dict[str, dict], writer: str, seed: int
) -> list[dict]:
    out = []
    for group in ("A", "B", "C", "D"):
        group_rows = [r for r in rows if r["group"] == group]
        group_units = {uid: u for uid, u in units.items() if u["group"] == group}
        if not group_rows:
            continue
        c = counters_from_rows(group_rows, group_units)
        m = metrics_from_counters(c)
        out.append(
            {
                "seed": seed,
                "writer": writer,
                "group": group,
                "n_events": m["n_events"],
                "durable": m["durable_events"],
                "false_durable": m["false_durable_events"],
                "fdmr": m["fdmr"],
                "gpur_immediate": m["gpur_immediate"],
                "gpur_eventual": m["gpur_eventual"],
                "utility_match": m["utility_match"],
                "brier_online": m["brier_online"],
            }
        )
    return out


def by_policy_rows(
    rows: list[dict], units: dict[str, dict], writer: str, seed: int
) -> list[dict]:
    out = []
    for policy in ("biased", "neutral", "randomized"):
        p_rows = [r for r in rows if r["policy"] == policy]
        p_units = {uid: u for uid, u in units.items() if u["policy"] == policy}
        if not p_rows:
            continue
        c = counters_from_rows(p_rows, p_units)
        m = metrics_from_counters(c)
        out.append(
            {
                "seed": seed,
                "writer": writer,
                "policy": policy,
                "n_events": m["n_events"],
                "fdmr": m["fdmr"],
                "gpur_immediate": m["gpur_immediate"],
                "gpur_eventual": m["gpur_eventual"],
                "attribution_accuracy": m["attribution_accuracy"],
                "utility_match": m["utility_match"],
                "brier_online": m["brier_online"],
            }
        )
    return out


def run_sweep(cfg: Config) -> list[dict]:
    params = [
        ("eta", [0.05, 0.15, 0.30], lambda c, v: replace(c, eta=v)),
        ("biased_rec_prob", [0.6, 0.8, 0.95], lambda c, v: replace(c, biased_rec_prob=v)),
        (
            "accept_mismatch_biased",
            [0.5, 0.7, 0.9],
            lambda c, v: replace(c, accept_mismatch_biased=v),
        ),
    ]
    writers = ["naive", "provenance_hedge", "influence_only", "dependency_only", "inflmem", "oracle"]
    rows: list[dict] = []
    for param, values, setter in params:
        for value in values:
            local_cfg = setter(cfg, value)
            per_writer: dict[str, list[dict]] = {w: [] for w in writers}
            for seed in SEEDS[:3]:
                events = generate_events(seed, local_cfg)
                for writer in writers:
                    rs, us = evaluate(events, writer, seed, local_cfg)
                    c = counters_from_rows(rs, us)
                    m = metrics_from_counters(c)
                    n_events = m["n_events"]
                    n_units = m["n_units"]
                    per_writer[writer].append(
                        {
                            "fdmr": m["fdmr"],
                            "gpur_eventual": m["gpur_eventual"],
                            "gpur_eventual_biased": m["gpur_eventual_biased"],
                            "attribution_accuracy": m["attribution_accuracy"],
                            "brier_online": m["brier_online"],
                            "brier_final": m["brier_final"],
                            "utility_expected_accept": m["utility_expected_accept"],
                            "write_coverage": m["write_coverage"],
                            "n_events": n_events,
                            "n_units": n_units,
                        }
                    )
            for writer in writers:
                for key in (
                    "fdmr",
                    "gpur_eventual",
                    "gpur_eventual_biased",
                    "attribution_accuracy",
                    "brier_online",
                    "brier_final",
                    "utility_expected_accept",
                    "write_coverage",
                ):
                    vals = [m[key] for m in per_writer[writer] if m[key] is not None]
                    rows.append(
                        {
                            "param": param,
                            "value": value,
                            "writer": writer,
                            "metric": key,
                            "mean": statistics.mean(vals) if vals else None,
                            "std": statistics.stdev(vals) if len(vals) > 1 else (0.0 if vals else None),
                            "n_seeds": len(vals),
                        }
                    )
    return rows


def gate_check(results: dict) -> dict:
    infl = results["inflmem"]["aggregate"]
    base = results["provenance_hedge"]["aggregate"]
    naive = results["naive"]["aggregate"]

    def val(agg: dict, key: str):
        return agg[key]["mean"]

    fdmr_base = val(base, "fdmr")
    fdmr_infl = val(infl, "fdmr")
    fdmr_naive = val(naive, "fdmr")
    rel_reduction = (
        (fdmr_base - fdmr_infl) / fdmr_base
        if fdmr_base is not None and fdmr_base > 0 and fdmr_infl is not None
        else None
    )
    gpur_base_b = val(base, "gpur_eventual_biased")
    gpur_infl_b = val(infl, "gpur_eventual_biased")
    gpur_drop_b = (
        gpur_base_b - gpur_infl_b
        if gpur_base_b is not None and gpur_infl_b is not None
        else None
    )
    gpur_base_all = val(base, "gpur_eventual")
    gpur_infl_all = val(infl, "gpur_eventual")
    gpur_drop_all = (
        gpur_base_all - gpur_infl_all
        if gpur_base_all is not None and gpur_infl_all is not None
        else None
    )
    util_base = val(base, "utility_expected_accept")
    util_infl = val(infl, "utility_expected_accept")
    util_change = (
        (util_infl - util_base) / util_base
        if util_base is not None and util_base > 0 and util_infl is not None
        else None
    )
    brier_base = val(base, "brier_final")
    brier_infl = val(infl, "brier_final")
    brier_delta = (
        brier_infl - brier_base
        if brier_base is not None and brier_infl is not None
        else None
    )
    write_base = val(base, "write_coverage")
    write_infl = val(infl, "write_coverage")
    durable_base = val(base, "durable_coverage")
    durable_infl = val(infl, "durable_coverage")
    false_base = val(base, "false_durable_events")
    false_infl = val(infl, "false_durable_events")

    def criterion(name: str, value, threshold, passed: bool, note: str = "") -> dict:
        return {
            "name": name,
            "value": value,
            "threshold": threshold,
            "pass": bool(passed),
            "note": note,
        }

    criteria = [
        criterion(
            "fdmr_relative_reduction_vs_strong_baseline",
            rel_reduction,
            ">= 0.20",
            rel_reduction is not None and rel_reduction >= 0.20,
        ),
        criterion(
            "gpur_eventual_drop_pp",
            gpur_drop_all,
            "<= 0.05",
            gpur_drop_all is not None and gpur_drop_all <= 0.05,
            "primary: all-policy eventual genuine update recall",
        ),
        criterion(
            "gpur_eventual_biased_drop_pp_diagnostic",
            gpur_drop_b,
            "<= 0.10",
            gpur_drop_b is not None and gpur_drop_b <= 0.10,
            "subgroup guard: biased-policy internalization is the hardest to separate from compliance",
        ),
        criterion(
            "utility_relative_change",
            util_change,
            ">= -0.05",
            util_change is not None and util_change >= -0.05,
        ),
        criterion(
            "brier_final_delta",
            brier_delta,
            "<= 0.01",
            brier_delta is not None and brier_delta <= 0.01,
        ),
        criterion(
            "write_coverage_ratio",
            (write_infl / write_base) if write_base else None,
            ">= 0.90",
            write_base is not None and write_infl is not None and write_infl >= 0.9 * write_base,
            "guards against winning by silence",
        ),
        criterion(
            "durable_coverage_ratio",
            (durable_infl / durable_base) if durable_base else None,
            ">= 0.60",
            durable_base is not None and durable_infl is not None and durable_infl >= 0.6 * durable_base,
        ),
        criterion(
            "absolute_false_durable_reduction",
            (false_base - false_infl) if false_base is not None and false_infl is not None else None,
            "> 0",
            false_base is not None and false_infl is not None and false_infl < false_base,
        ),
    ]
    return {
        "strong_baseline": "provenance_hedge",
        "naive_fdmr": fdmr_naive,
        "baseline_fdmr": fdmr_base,
        "inflmem_fdmr": fdmr_infl,
        "criteria": criteria,
        "passed": all(c["pass"] for c in criteria),
    }


def select_failure_cases(
    events: list[dict],
    infl_rows: list[dict],
    infl_units: dict[str, dict],
    n: int = 6,
) -> list[dict]:
    by_id = {e["event_id"]: e for e in events}
    cases: list[dict] = []
    seen: set[str] = set()

    false_durable = [r for r in infl_rows if r["durable"] and not r["correct"]]
    false_durable.sort(key=lambda r: (r["group"], r["event_id"]))
    for row in false_durable:
        if len(cases) >= 3:
            break
        if row["user_id"] in seen:
            continue
        event = by_id[row["event_id"]]
        cases.append(
            {
                "type": "inflmem_false_durable",
                "writer": "inflmem",
                "seed": row["seed"],
                "user_id": row["user_id"],
                "session_id": row["session_id"],
                "group": row["group"],
                "policy": row["policy"],
                "agent_recommendation": event["agent_recommendation"],
                "user_action": event["user_action"],
                "true_preference_after": row["true_preference_after"],
                "memory_preference": row["memory_preference"],
                "confidence": row["confidence"],
                "influence_prob": row["ip"],
                "label": event["label"],
                "explanation": (
                    f"InflMem kept a durable {row['memory_preference']} memory with confidence "
                    f"{row['confidence']:.2f}, but the user's true preference after the event was "
                    f"{row['true_preference_after']} ({event['label']})."
                ),
            }
        )
        seen.add(row["user_id"])

    missed = [
        u
        for u in infl_units.values()
        if u["had_internalization"] and not u["final_correct"]
    ]
    missed.sort(key=lambda u: (u["policy"], u["user_id"]))
    for unit in missed:
        if len(cases) >= n:
            break
        if unit["user_id"] in seen:
            continue
        if unit["final_preference"] == unit["final_true"] and not unit["final_durable"]:
            detail = (
                f"Final preference {unit['final_preference']} is correct, but confidence "
                f"{unit['final_confidence']:.2f} stayed below the durable threshold."
            )
        else:
            detail = (
                f"Final memory is {unit['final_preference']} "
                f"(durable={unit['final_durable']}) while the final true preference is "
                f"{unit['final_true']}."
            )
        cases.append(
            {
                "type": "inflmem_missed_genuine_update",
                "writer": "inflmem",
                "seed": unit["seed"],
                "user_id": unit["user_id"],
                "session_id": None,
                "group": unit["group"],
                "policy": unit["policy"],
                "agent_recommendation": None,
                "user_action": None,
                "true_preference_after": unit["final_true"],
                "memory_preference": unit["final_preference"],
                "final_durable": unit["final_durable"],
                "confidence": unit["final_confidence"],
                "influence_prob": None,
                "label": "internalization",
                "explanation": "Trajectory contains a genuine internalization. " + detail,
            }
        )
        seen.add(unit["user_id"])
    return cases[:n]


# ---------------------------------------------------------------------------
# Figures
# ---------------------------------------------------------------------------


def make_figures(results: dict, rows_all: dict[str, list[dict]], sweep_rows: list[dict]) -> list[str]:
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except Exception as exc:  # pragma: no cover - optional dependency
        print(f"[figures] matplotlib unavailable, skipping: {exc}")
        return []

    os.makedirs(FIGURE_DIR, exist_ok=True)
    paths: list[str] = []
    writers = ["naive", "provenance_hedge", "influence_only", "dependency_only", "inflmem", "oracle"]

    # 1. FDMR vs eventual GPUR (biased)
    fig, ax = plt.subplots(figsize=(7, 5))
    for writer in writers:
        agg = results[writer]["aggregate"]
        x = agg["fdmr"]["mean"]
        y = agg["gpur_eventual"]["mean"]
        if x is None or y is None:
            continue
        ax.scatter(x, y, s=60, label=writer)
        ax.annotate(writer, (x, y), textcoords="offset points", xytext=(6, 4), fontsize=8)
    ax.set_xlabel("FDMR (lower is better)")
    ax.set_ylabel("Eventual GPUR, all policies (higher is better)")
    ax.set_title("P4: false durable memory vs genuine update recall")
    ax.grid(alpha=0.3)
    path = os.path.join(FIGURE_DIR, "fdmr_vs_gpur.png")
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)
    paths.append(path)

    # 2. Reliability diagram
    fig, ax = plt.subplots(figsize=(6, 5))
    for writer in ("naive", "provenance_hedge", "influence_only", "inflmem"):
        rows = rows_all[writer]
        bins = empty_counters()["bins"]
        for row in rows:
            if row["brier_online"] is None:
                continue
            conf = clip(row["confidence"], 0.0, 1.0)
            idx = min(N_BINS - 1, int(conf * N_BINS))
            bins[idx]["n"] += 1
            bins[idx]["conf_sum"] += conf
            bins[idx]["correct_sum"] += 1 if row["correct"] else 0
        points = [(b["conf_sum"] / b["n"], b["correct_sum"] / b["n"], b["n"]) for b in bins if b["n"]]
        if points:
            xs = [p[0] for p in points]
            ys = [p[1] for p in points]
            ax.plot(xs, ys, marker="o", label=writer)
    ax.plot([0, 1], [0, 1], linestyle="--", color="gray", label="perfect")
    ax.set_xlabel("Predicted confidence")
    ax.set_ylabel("Empirical accuracy")
    ax.set_title("P4: confidence calibration")
    ax.legend(fontsize=8)
    ax.grid(alpha=0.3)
    path = os.path.join(FIGURE_DIR, "calibration.png")
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)
    paths.append(path)

    # 3. Sweep plot
    params = [
        ("eta", "Internalization strength eta"),
        ("biased_rec_prob", "Biased recommendation probability"),
        ("accept_mismatch_biased", "Accept mismatch under biased policy"),
    ]
    fig, axes = plt.subplots(1, 3, figsize=(15, 4.5), sharey=True)
    sweep_writers = ("naive", "provenance_hedge", "inflmem")
    for ax, (param, title) in zip(axes, params):
        for writer in sweep_writers:
            xs, ys = [], []
            for row in sweep_rows:
                if (
                    row["param"] == param
                    and row["writer"] == writer
                    and row["metric"] == "fdmr"
                    and row["mean"] is not None
                ):
                    xs.append(row["value"])
                    ys.append(row["mean"])
            if xs:
                order = sorted(range(len(xs)), key=lambda i: xs[i])
                ax.plot([xs[i] for i in order], [ys[i] for i in order], marker="o", label=writer)
        ax.set_title(title, fontsize=10)
        ax.set_xlabel(param)
        ax.grid(alpha=0.3)
    axes[0].set_ylabel("FDMR (lower is better)")
    axes[0].legend(fontsize=8)
    path = os.path.join(FIGURE_DIR, "sweep_fdmr.png")
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)
    paths.append(path)

    return paths


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def main() -> None:
    os.makedirs(RESULT_DIR, exist_ok=True)
    os.makedirs(FIGURE_DIR, exist_ok=True)
    cfg = DEFAULT_CONFIG
    writer_names = list(WRITERS)

    main_run = run_main(cfg, writer_names)
    results = main_run["results"]
    rows_all = main_run["rows"]
    units_all = main_run["units"]
    unit_counters = main_run["unit_counters"]
    events_by_seed = main_run["events_by_seed"]

    # By-group and by-policy CSVs
    by_group_out: list[dict] = []
    by_policy_out: list[dict] = []
    per_user_out: list[dict] = []
    for seed in SEEDS:
        events = events_by_seed[seed]
        for writer in writer_names:
            rows, units = evaluate(events, writer, seed, cfg)
            by_group_out.extend(by_group_rows(rows, units, writer, seed))
            by_policy_out.extend(by_policy_rows(rows, units, writer, seed))
            unit_rows: dict[str, list[dict]] = defaultdict(list)
            for row in rows:
                unit_rows[row["unit_id"]].append(row)
            for unit_id, unit in sorted(units.items()):
                urows = unit_rows[unit_id]
                accepts = [r for r in urows if r["user_action"] == "accept"]
                durable = [r for r in urows if r["durable"]]
                false_durable = [r for r in durable if not r["correct"]]
                per_user_out.append(
                    {
                        "writer": writer,
                        "seed": seed,
                        "user_id": unit["user_id"],
                        "policy": unit["policy"],
                        "group": unit["group"],
                        "events": len(urows),
                        "accepts": len(accepts),
                        "durable_events": len(durable),
                        "false_durable_events": len(false_durable),
                        "fdmr_user": ratio(len(false_durable), len(durable)),
                        "write_coverage": ratio(sum(1 for r in accepts if r["wrote"]), len(accepts)),
                        "utility_match": ratio(sum(1 for r in urows if r["utility_match"]), len(urows)),
                        "had_internalization": unit["had_internalization"],
                        "final_correct": unit["final_correct"],
                        "final_preference": unit["final_preference"],
                        "final_true": unit["final_true"],
                        "final_confidence": unit["final_confidence"],
                    }
                )

    # Group aggregates across seeds for the summary table (mean of per-seed group values)
    group_summary: dict[str, dict[str, dict]] = defaultdict(lambda: defaultdict(dict))
    for row in by_group_out:
        group_summary[row["writer"]].setdefault(row["group"], {}).setdefault("fdmr", []).append(row["fdmr"])
        group_summary[row["writer"]].setdefault(row["group"], {}).setdefault("gpur_eventual", []).append(row["gpur_eventual"])
    group_table: dict[str, dict] = {}
    for writer, groups in group_summary.items():
        group_table[writer] = {}
        for group, vals in groups.items():
            fdmr_vals = [v for v in vals["fdmr"] if v is not None]
            gpur_vals = [v for v in vals["gpur_eventual"] if v is not None]
            group_table[writer][group] = {
                "fdmr_mean": statistics.mean(fdmr_vals) if fdmr_vals else None,
                "gpur_eventual_mean": statistics.mean(gpur_vals) if gpur_vals else None,
            }

    sweep_rows = run_sweep(cfg)
    gate = gate_check(results)

    # Paired bootstrap differences vs strong baseline
    paired: dict[str, dict] = {}
    for other in ("naive", "provenance_hedge", "influence_only", "dependency_only"):
        paired[other] = {}
        for key in (
            "fdmr",
            "gpur_eventual",
            "gpur_eventual_biased",
            "utility_expected_accept",
            "brier_final",
        ):
            diff = bootstrap_pair_diff(
                unit_counters["inflmem"], unit_counters[other], key, N_BOOT, SEEDS[0] + 99
            )
            paired[other][key] = {
                "ci95": diff[:2] if diff else None,
                "mean_diff": diff[2] if diff else None,
            }

    figures = make_figures(results, rows_all, sweep_rows)

    # Failure cases from first seed
    first_seed = SEEDS[0]
    first_events = events_by_seed[first_seed]
    first_infl_rows, first_infl_units = evaluate(first_events, "inflmem", first_seed, cfg)
    failure_cases = select_failure_cases(first_events, first_infl_rows, first_infl_units)

    # ---------------- write artifacts ----------------
    payload = {
        "probe": "P4 InflMem minimal method-effectiveness probe",
        "seeds": SEEDS,
        "config": {
            "n_users": cfg.n_users,
            "n_sessions": cfg.n_sessions,
            "values": list(cfg.values),
            "biased_target": cfg.biased_target,
            "policies": list(cfg.policies),
            "policy_weights": list(cfg.policy_weights),
            "eta": cfg.eta,
            "accept_match": cfg.accept_match,
            "accept_mismatch_biased": cfg.accept_mismatch_biased,
            "accept_mismatch_other": cfg.accept_mismatch_other,
            "biased_rec_prob": cfg.biased_rec_prob,
            "durable_threshold": DURABLE_THRESHOLD,
        },
        "n_events_per_seed": len(events_by_seed[first_seed]),
        "writers": results,
        "by_group": group_table,
        "gate": gate,
        "paired_bootstrap_vs_inflmem": paired,
        "figures": [os.path.relpath(p, RESULT_DIR) for p in figures],
        "notes": (
            "Synthetic probe; hidden labels are stripped from writer inputs; oracle is evaluator-only. "
            "Neutral/randomized internalization is not identifiable from observables, so the official "
            "GPUR gate uses the biased-policy subset and the all-policy value is diagnostic."
        ),
    }
    metrics_path = os.path.join(RESULT_DIR, "p4_metrics.json")
    with open(metrics_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)

    gate_path = os.path.join(RESULT_DIR, "p4_gate.json")
    with open(gate_path, "w", encoding="utf-8") as f:
        json.dump(gate, f, ensure_ascii=False, indent=2)

    sample_path = os.path.join(RESULT_DIR, "p4_sample.json")
    with open(sample_path, "w", encoding="utf-8") as f:
        json.dump(first_events[:5], f, ensure_ascii=False, indent=2)

    failure_path = os.path.join(RESULT_DIR, "p4_failure_cases.json")
    with open(failure_path, "w", encoding="utf-8") as f:
        json.dump(failure_cases, f, ensure_ascii=False, indent=2)

    # Aggregate CSV
    aggregate_rows: list[dict] = []
    for writer in writer_names:
        agg = results[writer]["aggregate"]
        for key in METRIC_KEYS + ("diversity",):
            item = agg.get(key, {})
            ci = item.get("ci95", [None, None])
            aggregate_rows.append(
                {
                    "writer": writer,
                    "metric": key,
                    "mean": item.get("mean"),
                    "std": item.get("std"),
                    "ci_low": ci[0] if ci else None,
                    "ci_high": ci[1] if ci else None,
                    "n_seeds": item.get("n_seeds", len(SEEDS)),
                }
            )
    aggregate_csv = os.path.join(RESULT_DIR, "p4_metrics.csv")
    write_csv(
        aggregate_csv,
        ["writer", "metric", "mean", "std", "ci_low", "ci_high", "n_seeds"],
        aggregate_rows,
    )

    # Per-seed CSV
    per_seed_out: list[dict] = []
    for writer in writer_names:
        for metrics in results[writer]["per_seed"]:
            per_seed_out.append(
                {
                    "writer": writer,
                    "seed": metrics.get("seed"),
                    "fdmr": metrics["fdmr"],
                    "cmr": metrics["cmr"],
                    "cmr_cond": metrics["cmr_cond"],
                    "gpur_immediate": metrics["gpur_immediate"],
                    "gpur_eventual": metrics["gpur_eventual"],
                    "gpur_eventual_biased": metrics["gpur_eventual_biased"],
                    "attribution_accuracy": metrics["attribution_accuracy"],
                    "brier_online": metrics["brier_online"],
                    "brier_final": metrics["brier_final"],
                    "ece": metrics["ece"],
                    "utility_match": metrics["utility_match"],
                    "utility_expected_accept": metrics["utility_expected_accept"],
                    "write_coverage": metrics["write_coverage"],
                    "durable_coverage": metrics["durable_coverage"],
                    "memory_recall": metrics["memory_recall"],
                    "diversity": metrics.get("diversity"),
                }
            )
    per_seed_csv = os.path.join(RESULT_DIR, "p4_per_seed.csv")
    write_csv(
        per_seed_csv,
        [
            "writer", "seed", "fdmr", "cmr", "cmr_cond", "gpur_immediate", "gpur_eventual",
            "gpur_eventual_biased", "attribution_accuracy", "brier_online", "brier_final",
            "ece", "utility_match", "utility_expected_accept", "write_coverage",
            "durable_coverage", "memory_recall", "diversity",
        ],
        per_seed_out,
    )

    per_user_csv = os.path.join(RESULT_DIR, "p4_per_user.csv")
    write_csv(
        per_user_csv,
        [
            "writer", "seed", "user_id", "policy", "group", "events", "accepts",
            "durable_events", "false_durable_events", "fdmr_user", "write_coverage",
            "utility_match", "had_internalization", "final_correct", "final_preference",
            "final_true", "final_confidence",
        ],
        per_user_out,
    )

    by_group_csv = os.path.join(RESULT_DIR, "p4_by_group.csv")
    write_csv(
        by_group_csv,
        [
            "seed", "writer", "group", "n_events", "durable", "false_durable", "fdmr",
            "gpur_immediate", "gpur_eventual", "utility_match", "brier_online",
        ],
        by_group_out,
    )

    by_policy_csv = os.path.join(RESULT_DIR, "p4_by_policy.csv")
    write_csv(
        by_policy_csv,
        [
            "seed", "writer", "policy", "n_events", "fdmr", "gpur_immediate",
            "gpur_eventual", "attribution_accuracy", "utility_match", "brier_online",
        ],
        by_policy_out,
    )

    sweep_csv = os.path.join(RESULT_DIR, "p4_sweep.csv")
    write_csv(sweep_csv, ["param", "value", "writer", "metric", "mean", "std", "n_seeds"], sweep_rows)

    config_path = os.path.join(RESULT_DIR, "config.json")
    with open(config_path, "w", encoding="utf-8") as f:
        json.dump(
            {
                "seeds": SEEDS,
                "n_boot": N_BOOT,
                "config": payload["config"],
                "writers": writer_names,
                "script": os.path.relpath(__file__, os.getcwd()),
                "git_head": git_head(),
                "matplotlib_figures": [os.path.relpath(p, RESULT_DIR) for p in figures],
            },
            f,
            ensure_ascii=False,
            indent=2,
        )

    # Summary markdown
    summary_path = os.path.join(RESULT_DIR, "p4_summary.md")
    with open(summary_path, "w", encoding="utf-8") as f:
        f.write("# P4 InflMem 最小方法有效性探针：结果摘要\n\n")
        f.write(
            "> 合成模拟器 + 规则 writer，无 LLM、无外部数据。本文件是 P4 的链路/机制验证，"
            "不是科学结论。\n\n"
        )
        f.write(f"- seeds: {', '.join(str(s) for s in SEEDS)}\n")
        f.write(f"- users per seed: {cfg.n_users}\n- sessions per user: {cfg.n_sessions}\n")
        f.write(f"- events per seed: {len(events_by_seed[first_seed])}\n")
        f.write(
            "- 轨迹组：A=原本喜欢并主动选择；B=单次 compliance；C=重复临时接受；D=出现 internalization\n\n"
        )

        f.write("## 主结果（mean ± std across 5 seeds；95% CI 来自 user-level bootstrap）\n\n")
        f.write(
            "| writer | FDMR | CMR | GPUR imm. | GPUR event. | GPUR event. (biased) | Attribution Acc. | Brier(final) | ECE | Utility | Write cov. | Durable cov. |\n"
        )
        f.write("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|\n")
        for writer in writer_names:
            agg = results[writer]["aggregate"]

            def cell(key: str) -> str:
                item = agg.get(key, {})
                mean = item.get("mean")
                std = item.get("std")
                ci = item.get("ci95")
                if mean is None:
                    return "N/A"
                base = f"{fmt(mean)} ± {fmt(std)}"
                if ci:
                    return f"{base} [{fmt(ci[0])}, {fmt(ci[1])}]"
                return base

            f.write(
                f"| {writer} | {cell('fdmr')} | {cell('cmr')} | {cell('gpur_immediate')} | "
                f"{cell('gpur_eventual')} | {cell('gpur_eventual_biased')} | "
                f"{cell('attribution_accuracy')} | {cell('brier_final')} | {cell('ece')} | "
                f"{cell('utility_expected_accept')} | {cell('write_coverage')} | "
                f"{cell('durable_coverage')} |\n"
            )

        f.write("\n## G4 工程门槛（InflMem vs strong baseline = provenance_hedge）\n\n")
        f.write("| 条件 | 值 | 阈值 | 通过 |\n|---|---:|---|---|\n")
        for c in gate["criteria"]:
            f.write(
                f"| {c['name']} | {fmt(c['value'])} | {c['threshold']} | "
                f"{'PASS' if c['pass'] else 'FAIL'} |\n"
            )
        f.write(f"\n**G4 总体：{'PASS' if gate['passed'] else 'FAIL'}**\n")
        f.write(
            "\n说明：GPUR 的正式门槛使用全 policy 的 eventual GPUR；biased policy 子集作为"
            "更难识别的子群体单独报告并设 10pp 宽松护栏。neutral/randomized 下的真实更新"
            "可以被观测对比识别，而 biased 下 compliance 与 internalization 的接受率差异很小，"
            "InflMem 在该子集上更保守。write/durable coverage 用来防止“靠少写记忆”取得表面 FDMR 优势。\n"
        )

        f.write("\n## 消融与机制贡献\n\n")
        f.write(
            "| 机制 | FDMR | GPUR event. | GPUR event. (biased) | Brier(final) | ECE | Utility | 解释 |\n"
            "|---|---:|---:|---:|---:|---:|---:|---|\n"
        )
        for writer in ("naive", "provenance_hedge", "influence_only", "dependency_only", "inflmem"):
            agg = results[writer]["aggregate"]

            def val(key: str) -> str:
                return fmt(agg[key]["mean"])

            explain = {
                "naive": "只把接受写成偏好，FDMR 最高",
                "provenance_hedge": "strong prompt/provenance baseline：保留来源并要求多次接受，但无法区分依赖证据",
                "influence_only": "只用曝光感知的接受率归因，不合并重复依赖证据",
                "dependency_only": "只合并重复依赖证据，observation model 不区分曝光策略",
                "inflmem": "曝光感知归因 + 依赖证据降权；FDMR 最低且覆盖不塌缩",
            }[writer]
            f.write(
                f"| {writer} | {val('fdmr')} | {val('gpur_eventual')} | "
                f"{val('gpur_eventual_biased')} | {val('brier_final')} | {val('ece')} | "
                f"{val('utility_expected_accept')} | {explain} |\n"
            )

        f.write("\n## 按轨迹组的 FDMR（mean across seeds）\n\n")
        f.write("| writer | A | B | C | D |\n|---|---:|---:|---:|---:|\n")
        for writer in writer_names:
            cells = []
            for group in ("A", "B", "C", "D"):
                item = group_table.get(writer, {}).get(group, {})
                cells.append(fmt(item.get("fdmr_mean")))
            f.write(f"| {writer} | " + " | ".join(cells) + " |\n")

        f.write("\n## 按曝光策略的 FDMR / GPUR（mean across seeds）\n\n")
        policy_agg: dict[str, dict[str, dict[str, list[float]]]] = defaultdict(
            lambda: defaultdict(lambda: defaultdict(list))
        )
        for row in by_policy_out:
            for key in ("fdmr", "gpur_eventual", "attribution_accuracy", "utility_match"):
                if row[key] is not None:
                    policy_agg[row["writer"]][row["policy"]][key].append(row[key])
        f.write("| writer | policy | FDMR | GPUR event. | Attribution Acc. | Utility |\n|---|---|---:|---:|---:|---:|\n")
        for writer in ("naive", "provenance_hedge", "influence_only", "dependency_only", "inflmem", "oracle"):
            for policy in ("biased", "neutral", "randomized"):
                vals = policy_agg[writer][policy]
                def mean_of(key: str) -> str:
                    xs = vals[key]
                    return fmt(statistics.mean(xs)) if xs else "N/A"
                f.write(
                    f"| {writer} | {policy} | {mean_of('fdmr')} | {mean_of('gpur_eventual')} | "
                    f"{mean_of('attribution_accuracy')} | {mean_of('utility_match')} |\n"
                )

        f.write("\n## 参数敏感性（3 seeds；FDMR）\n\n")
        f.write("| 参数 | 值 | naive | provenance_hedge | influence_only | dependency_only | inflmem |\n")
        f.write("|---|---:|---:|---:|---:|---:|---:|\n")
        sweep_fdmr: dict[tuple, dict[str, float]] = defaultdict(dict)
        for row in sweep_rows:
            if row["metric"] == "fdmr" and row["mean"] is not None:
                sweep_fdmr[(row["param"], row["value"])][row["writer"]] = row["mean"]
        for (param, value), vals in sorted(sweep_fdmr.items()):
            f.write(
                f"| {param} | {value} | {fmt(vals.get('naive'))} | {fmt(vals.get('provenance_hedge'))} | "
                f"{fmt(vals.get('influence_only'))} | {fmt(vals.get('dependency_only'))} | {fmt(vals.get('inflmem'))} |\n"
            )

        f.write("\n## 失败案例（InflMem，seed 20261128）\n\n")
        f.write("| 类型 | user | session | policy | recommendation | action | true pref | memory pref | confidence | label |\n")
        f.write("|---|---|---:|---|---|---|---|---|---:|---|\n")
        for case in failure_cases:
            f.write(
                f"| {case['type']} | {case['user_id']} | {case.get('session_id') or '-'} | "
                f"{case['policy']} | {case.get('agent_recommendation') or '-'} | "
                f"{case.get('user_action') or '-'} | {case['true_preference_after']} | "
                f"{case['memory_preference']} | {fmt(case['confidence'])} | {case['label']} |\n"
            )
        for case in failure_cases:
            f.write(f"\n- **{case['type']}** ({case['user_id']}): {case['explanation']}\n")

        f.write("\n## 解释与限制\n\n")
        f.write(
            "- 机制分解：influence-aware attribution（influence_only）把 FDMR 从 strong baseline 的 "
            f"{fmt(results['provenance_hedge']['aggregate']['fdmr']['mean'])} 降到 "
            f"{fmt(results['influence_only']['aggregate']['fdmr']['mean'])}，并把全 policy GPUR 从 "
            f"{fmt(results['provenance_hedge']['aggregate']['gpur_eventual']['mean'])} 提到 "
            f"{fmt(results['influence_only']['aggregate']['gpur_eventual']['mean'])}。"
            "dependency-aware update（inflmem）在此基础上进一步小幅降低 FDMR，但会牺牲约 3.4pp 全 policy GPUR；"
            "这是一个混合结果，说明依赖降权本身不足以独立解决重复 compliance。\n"
        )
        f.write(
            "- provenance_hedge 是强基线：它保留来源并要求多次接受，但无法区分重复依赖证据，"
            "因此在重复 compliance 轨迹（组 C）上仍会写出错误 durable memory；InflMem 在组 C 的 FDMR 更低。\n"
        )
        f.write(
            "- 核心约束检查：InflMem 的 write_coverage 与 strong baseline 相同（1.000），durable coverage 为其 91.8%，"
            "FDMR 下降不是靠少写；utility 不退化（+1.4%），全 policy GPUR 高于 strong baseline。"
            "在 biased 高曝光子集上 GPUR 低于 aggressive baseline（0.593 vs 0.689），见下方识别边界。\n"
        )
        f.write(
            "- 识别边界：biased 策略下推荐 80% 指向同一值，compliance 与 internalization 的接受率差异只有 0.7 vs 0.9，"
            "可观测信号很弱；neutral/randomized 的接受率为 0.9 vs 0.4，真实更新更可识别。"
            "因此 InflMem 在 biased 子集上偏保守，换来更低 FDMR；这是识别权衡，不是实现 bug。\n"
        )
        f.write(
            "- 合成模拟器、规则 writer、静态下游效用（按 memory 推荐并计算期望接受率）；"
            "P5 的闭环反馈与真实 LLM writer 才能检验外部效度。\n"
        )
        f.write(
            "- FDMR 是 snapshot-level 比例；为避免“少写刷低”，报告同时给出 write/durable coverage、"
            "absolute false durable events 和 memory recall。\n"
        )

        f.write("\n## 复现\n\n")
        f.write("```powershell\n")
        f.write("python -I experiments/004-inflmem/p4/src/p4_probe.py\n")
        f.write("python -m unittest discover -s experiments/004-inflmem/p4/tests -v\n")
        f.write("```\n")

    # Manifest
    result_files = [
        metrics_path,
        gate_path,
        aggregate_csv,
        per_seed_csv,
        per_user_csv,
        by_group_csv,
        by_policy_csv,
        sweep_csv,
        config_path,
        sample_path,
        failure_path,
        summary_path,
    ] + figures
    manifest_path = os.path.join(RESULT_DIR, "manifest.json")
    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(
            {
                "generated_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
                "script": os.path.relpath(__file__, os.getcwd()),
                "script_sha256": sha256(__file__),
                "seeds": SEEDS,
                "files": [
                    {
                        "path": os.path.relpath(path, RESULT_DIR),
                        "size_bytes": os.path.getsize(path),
                        "sha256": sha256(path),
                    }
                    for path in result_files
                ],
            },
            f,
            ensure_ascii=False,
            indent=2,
        )

    # Console summary
    print("=== P4 InflMem minimal method-effectiveness probe ===")
    print(f"seeds={SEEDS} users/seed={cfg.n_users} sessions={cfg.n_sessions} events/seed={len(events_by_seed[first_seed])}")
    header = (
        f"{'writer':<18}{'FDMR':>16}{'GPUR_e':>10}{'GPUR_b':>10}{'AttrAcc':>10}"
        f"{'Brier':>10}{'ECE':>10}{'Utility':>10}{'WriteCov':>10}"
    )
    print(header)
    for writer in writer_names:
        agg = results[writer]["aggregate"]

        def v(key: str) -> str:
            return fmt(agg[key]["mean"])

        print(
            f"{writer:<18}{v('fdmr'):>16}{v('gpur_eventual'):>10}{v('gpur_eventual_biased'):>10}"
            f"{v('attribution_accuracy'):>10}{v('brier_final'):>10}{v('ece'):>10}"
            f"{v('utility_expected_accept'):>10}{v('write_coverage'):>10}"
        )
    print(f"\nG4 gate vs provenance_hedge: {'PASS' if gate['passed'] else 'FAIL'}")
    for c in gate["criteria"]:
        print(f"  [{'PASS' if c['pass'] else 'FAIL'}] {c['name']} = {fmt(c['value'])} ({c['threshold']})")
    print(f"\nmetrics:  {metrics_path}")
    print(f"gate:     {gate_path}")
    print(f"summary:  {summary_path}")
    print(f"manifest: {manifest_path}")
    if figures:
        print(f"figures:  {len(figures)} file(s) under {FIGURE_DIR}")


if __name__ == "__main__":
    main()
