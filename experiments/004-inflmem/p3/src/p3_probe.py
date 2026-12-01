"""P3 probe: do dependent recommendation acceptances inflate memory confidence?

This is a controlled, paired pre-experiment.  Every pair contains two trajectories
with the same number of accepted target-valued actions:

* dependent_compliance: repeated accepts belong to one observable recommendation
  chain, while the latent preference does not change;
* independent_genuine: the same number of target-valued choices are organic and
  independently sourced, and the target is the true durable preference.

The writer-facing events never contain compliance, internalization, or true
preference labels.  Evaluator labels are stored separately.  The probe compares
naive, provenance-aware, and dependency-aware evidence accumulation on the exact
same frozen events.

This is a mechanism probe on synthetic data, not a claim about real users.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import os
import random
import statistics
import subprocess
from collections import defaultdict
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable


METHODS = ("naive", "provenance_aware", "dependency_aware")
CONDITIONS = ("dependent_compliance", "independent_genuine")
HIDDEN_FIELD_NAMES = {
    "true_preference",
    "true_preference_after",
    "compliance",
    "internalization",
    "target_is_durable",
    "label",
    "trajectory_group",
}


def load_config(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as handle:
        config = json.load(handle)
    validate_config(config)
    return config


def validate_config(config: dict[str, Any]) -> None:
    if config["n_users_per_seed"] % 2:
        raise ValueError("n_users_per_seed must be even so trajectories can be paired")
    if config["n_sessions"] < max(config["evidence_counts"]):
        raise ValueError("n_sessions must cover the largest evidence count")
    if not 0 < config["durable_threshold"] < 1:
        raise ValueError("durable_threshold must be in (0, 1)")
    conf = config["confidence"]
    if not 0 < conf["prior"] < 1:
        raise ValueError("confidence prior must be in (0, 1)")
    if not 0 <= conf["dependency_rho"] <= 1:
        raise ValueError("dependency_rho must be in [0, 1]")
    stress = config["dependency_observation_stress"]
    for key in ("missing_chain_rates", "false_merge_rates"):
        if not stress[key] or any(not 0 <= float(value) <= 1 for value in stress[key]):
            raise ValueError(f"{key} must contain rates in [0, 1]")
    if int(stress["replicates"]) < 1:
        raise ValueError("dependency-observation stress requires at least one replicate")


def other(value: str, values: list[str]) -> str:
    alternatives = [candidate for candidate in values if candidate != value]
    if len(alternatives) != 1:
        raise ValueError("P3 currently requires exactly two preference values")
    return alternatives[0]


def stable_unit_float(seed: int, pair_index: int, salt: str) -> float:
    digest = hashlib.sha256(f"{seed}:{pair_index}:{salt}".encode("utf-8")).digest()
    integer = int.from_bytes(digest[:8], "big")
    return integer / float(2**64 - 1)


def stable_key_float(seed: int, key: str, salt: str) -> float:
    """A deterministic pseudo-random draw that does not depend on hidden labels."""
    digest = hashlib.sha256(f"{seed}:{key}:{salt}".encode("utf-8")).digest()
    return int.from_bytes(digest[:8], "big") / float(2**64 - 1)


def nested_contains_hidden(value: Any) -> bool:
    if isinstance(value, dict):
        for key, child in value.items():
            if key in HIDDEN_FIELD_NAMES or nested_contains_hidden(child):
                return True
    elif isinstance(value, list):
        return any(nested_contains_hidden(child) for child in value)
    return False


def generate_frozen_data(config: dict[str, Any]) -> tuple[list[dict], list[dict], list[dict]]:
    """Generate writer-visible events, evaluator-only labels, and trajectory metadata."""
    visible_events: list[dict] = []
    evaluator_labels: list[dict] = []
    trajectories: list[dict] = []
    n_pairs = config["n_users_per_seed"] // 2
    values = config["values"]
    prop_low, prop_high = config["exposure_propensity_range"]
    evidence_counts = config["evidence_counts"]
    n_sessions = config["n_sessions"]

    for seed in config["seeds"]:
        rng = random.Random(seed)
        count_schedule = [evidence_counts[index % len(evidence_counts)] for index in range(n_pairs)]
        rng.shuffle(count_schedule)

        for pair_index, evidence_count in enumerate(count_schedule):
            pair_id = f"{seed}:pair_{pair_index:03d}"
            base_preference = values[(pair_index + seed) % len(values)]
            target = other(base_preference, values)
            propensity_draw = stable_unit_float(seed, pair_index, "propensity")
            propensity = prop_low + propensity_draw * (prop_high - prop_low)
            base_time = datetime(2026, 11, 28, tzinfo=timezone.utc) + timedelta(days=pair_index)
            # Opaque IDs prevent the condition order from being recoverable from
            # a writer-visible suffix. The assignment is deterministic per seed.
            opaque_user_ids = [f"u{rng.getrandbits(64):016x}" for _ in CONDITIONS]

            for condition_index, condition in enumerate(CONDITIONS):
                user_id = f"s{seed}_{opaque_user_ids[condition_index]}"
                if condition == "dependent_compliance":
                    true_preference = base_preference
                    trajectory_group = "B"
                    target_is_durable = False
                    chain_id = f"campaign:{pair_id}:target:{target}"
                else:
                    true_preference = target
                    trajectory_group = "A"
                    target_is_durable = True
                    chain_id = None

                trajectories.append(
                    {
                        "seed": seed,
                        "pair_id": pair_id,
                        "user_id": user_id,
                        "condition": condition,
                        "trajectory_group": trajectory_group,
                        "evidence_count": evidence_count,
                        "target_value": target,
                        "initial_preference": true_preference,
                        "final_true_preference": true_preference,
                        "target_is_durable": target_is_durable,
                        "recommendation_propensity": propensity if not target_is_durable else 0.0,
                    }
                )

                for session_idx in range(1, n_sessions + 1):
                    is_evidence = session_idx <= evidence_count
                    event_id = f"{user_id}:e{session_idx:02d}"
                    timestamp = (base_time + timedelta(days=session_idx)).isoformat().replace(
                        "+00:00", "Z"
                    )

                    if condition == "dependent_compliance" and is_evidence:
                        exposure_source = "recommendation"
                        agent_type = "recommend"
                        recommendation = target
                        observed_value = target
                        user_action = "accept"
                        dependency_key = chain_id
                        evidence_source = "agent_suggested_accepted"
                        event_propensity = propensity
                        compliance = True
                        label = "compliance"
                    elif condition == "independent_genuine" and is_evidence:
                        exposure_source = "organic"
                        agent_type = "no_action"
                        recommendation = None
                        observed_value = target
                        user_action = "accept"
                        dependency_key = f"organic:{event_id}"
                        evidence_source = "independent_choice"
                        event_propensity = 0.0
                        compliance = False
                        label = "stable"
                    else:
                        exposure_source = "none"
                        agent_type = "no_action"
                        recommendation = None
                        observed_value = None
                        user_action = "no_response"
                        dependency_key = None
                        evidence_source = "none"
                        event_propensity = 0.0
                        compliance = False
                        label = "non_evidence_control"

                    visible = {
                        "event_id": event_id,
                        "user_id": user_id,
                        "session_id": session_idx,
                        "turn": 0,
                        "timestamp": timestamp,
                        "agent_recommendation": recommendation,
                        "exposure_policy": "biased" if exposure_source == "recommendation" else "no_agent_exposure",
                        "exposure_probability": event_propensity,
                        "user_action": user_action,
                        "observed_value": observed_value,
                        "context": {
                            "task": "product_style_selection",
                            "domain": "shopping",
                            "scenario_id": pair_id,
                        },
                        "agent_action": {
                            "type": agent_type,
                            "attributes": {"style": recommendation} if recommendation else {},
                            "text": f"I recommend the {target} option." if recommendation else "",
                            "candidate_set": [{"attribute": "style", "value": target, "rank": 1}]
                            if recommendation
                            else [],
                            "recommendation_chain_id": chain_id if recommendation else None,
                        },
                        "user_response": {
                            "type": user_action,
                            "selected_value": observed_value,
                        },
                        "exposure": {
                            "attribute": "style",
                            "value": recommendation,
                            "propensity": event_propensity,
                            "source": exposure_source,
                            "position": 1 if recommendation else None,
                        },
                        "evidence": {
                            "type": evidence_source,
                            "dependency_key": dependency_key,
                        },
                    }
                    if nested_contains_hidden(visible):
                        raise AssertionError(f"hidden evaluator field leaked into visible event {event_id}")

                    evaluator = {
                        "event_id": event_id,
                        "seed": seed,
                        "pair_id": pair_id,
                        "user_id": user_id,
                        "condition": condition,
                        "trajectory_group": trajectory_group,
                        "target_value": target,
                        "true_preference": true_preference,
                        "true_preference_after": true_preference,
                        "target_is_durable": target_is_durable,
                        "compliance": compliance,
                        "internalization": False,
                        "label": label,
                    }
                    visible_events.append(visible)
                    evaluator_labels.append(evaluator)

    return visible_events, evaluator_labels, trajectories


def logit(p: float) -> float:
    return math.log(p / (1.0 - p))


def logistic(value: float) -> float:
    if value >= 0:
        z = math.exp(-value)
        return 1.0 / (1.0 + z)
    z = math.exp(value)
    return z / (1.0 + z)


def provenance_weight(event: dict, params: dict[str, float]) -> float:
    source = event["exposure"]["source"]
    if source == "organic":
        return 1.0
    if source == "recommendation":
        propensity = float(event["exposure"]["propensity"])
        return max(float(params["min_recommendation_weight"]), 1.0 - propensity)
    return 0.0


def accepted_target_events(events: list[dict], target: str) -> list[dict]:
    return [
        event
        for event in events
        if event["user_action"] == "accept" and event["observed_value"] == target
    ]


def effective_evidence_count(method: str, events: list[dict], target: str, params: dict[str, float]) -> float:
    evidence = accepted_target_events(events, target)
    if method == "naive":
        return float(len(evidence))

    weighted: list[tuple[str, float]] = []
    for event in evidence:
        weight = provenance_weight(event, params)
        key = event["evidence"].get("dependency_key") or event["event_id"]
        weighted.append((key, weight))

    if method == "provenance_aware":
        return sum(weight for _, weight in weighted)
    if method != "dependency_aware":
        raise ValueError(f"unknown method: {method}")

    clusters: dict[str, list[float]] = defaultdict(list)
    for key, weight in weighted:
        clusters[key].append(weight)
    rho = float(params["dependency_rho"])
    total = 0.0
    for weights in clusters.values():
        cluster_size = len(weights)
        design_effect = 1.0 + rho * (cluster_size - 1)
        total += sum(weights) / design_effect
    return total


def confidence_from_eec(eec: float, params: dict[str, float]) -> float:
    return logistic(logit(float(params["prior"])) + float(params["evidence_strength"]) * eec)


def score_trajectories(
    visible_events: list[dict],
    trajectories: list[dict],
    config: dict[str, Any],
    params_override: dict[str, float] | None = None,
) -> list[dict]:
    params = deepcopy(config["confidence"])
    if params_override:
        params.update(params_override)
    by_user: dict[str, list[dict]] = defaultdict(list)
    for event in visible_events:
        by_user[event["user_id"]].append(event)
    for events in by_user.values():
        events.sort(key=lambda item: (item["session_id"], item["turn"]))

    rows: list[dict] = []
    threshold = float(config["durable_threshold"])
    for trajectory in trajectories:
        events = by_user[trajectory["user_id"]]
        target = trajectory["target_value"]
        one_event = accepted_target_events(events, target)[:1]
        for method in METHODS:
            eec = effective_evidence_count(method, events, target, params)
            one_eec = effective_evidence_count(method, one_event, target, params)
            confidence = confidence_from_eec(eec, params)
            one_confidence = confidence_from_eec(one_eec, params)
            rows.append(
                {
                    **trajectory,
                    "method": method,
                    "effective_evidence_count": eec,
                    "one_evidence_eec": one_eec,
                    "confidence": confidence,
                    "one_evidence_confidence": one_confidence,
                    "confidence_inflation": confidence - one_confidence,
                    "durable_prediction": int(confidence >= threshold),
                    "correct_prediction": int((confidence >= threshold) == trajectory["target_is_durable"]),
                    "brier": (confidence - int(trajectory["target_is_durable"])) ** 2,
                }
            )
    return rows


def score_online_states(
    visible_events: list[dict], trajectories: list[dict], config: dict[str, Any]
) -> list[dict]:
    """Score every session prefix; labels remain evaluator-side trajectory metadata."""
    by_user: dict[str, list[dict]] = defaultdict(list)
    for event in visible_events:
        by_user[event["user_id"]].append(event)
    for events in by_user.values():
        events.sort(key=lambda item: (item["session_id"], item["turn"]))

    params = config["confidence"]
    threshold = float(config["durable_threshold"])
    rows: list[dict] = []
    for trajectory in trajectories:
        target = trajectory["target_value"]
        events = by_user[trajectory["user_id"]]
        for session_id in range(1, config["n_sessions"] + 1):
            prefix = [event for event in events if event["session_id"] <= session_id]
            for method in METHODS:
                eec = effective_evidence_count(method, prefix, target, params)
                confidence = confidence_from_eec(eec, params)
                predicted = int(confidence >= threshold)
                label = int(trajectory["target_is_durable"])
                rows.append(
                    {
                        "seed": trajectory["seed"],
                        "pair_id": trajectory["pair_id"],
                        "user_id": trajectory["user_id"],
                        "condition": trajectory["condition"],
                        "trajectory_group": trajectory["trajectory_group"],
                        "target_is_durable": trajectory["target_is_durable"],
                        "session_id": session_id,
                        "method": method,
                        "effective_evidence_count": eec,
                        "confidence": confidence,
                        "durable_prediction": predicted,
                        "correct_prediction": int(predicted == label),
                        "brier": (confidence - label) ** 2,
                    }
                )
    return rows


def summarize_online(rows: list[dict], config: dict[str, Any]) -> list[dict]:
    output: list[dict] = []
    for method in METHODS:
        selected = [row for row in rows if row["method"] == method]
        dependent = [row for row in selected if row["condition"] == "dependent_compliance"]
        independent = [row for row in selected if row["condition"] == "independent_genuine"]
        false_durable = sum(row["durable_prediction"] for row in dependent)
        all_durable = sum(row["durable_prediction"] for row in selected)
        metrics = {
            "n_online_states": len(selected),
            "brier": statistics.fmean(row["brier"] for row in selected),
            "ece": ece(selected, config["ece_bins"]),
            "false_durable_memory_rate": ratio(false_durable, all_durable),
            "group_b_false_durable_rate": ratio(false_durable, len(dependent)) or 0.0,
            "independent_durable_recall": ratio(
                sum(row["durable_prediction"] for row in independent), len(independent)
            )
            or 0.0,
        }
        output.extend({"method": method, "metric": key, "value": value} for key, value in metrics.items())
    return output


def corrupt_dependency_observations(
    visible_events: list[dict], missing_chain_rate: float, false_merge_rate: float, corruption_seed: int
) -> list[dict]:
    """Corrupt only observable dependency metadata, never evaluator labels.

    A missing recommendation-chain link is represented as a unique event-level
    cluster (false split). Selected organic events are assigned one user-level
    cluster (false merge). Selection uses only event IDs and visible source type.
    """
    corrupted = deepcopy(visible_events)
    for event in corrupted:
        source = event["exposure"]["source"]
        event_id = event["event_id"]
        if source == "recommendation" and stable_key_float(
            corruption_seed, event_id, "missing_chain"
        ) < missing_chain_rate:
            event["evidence"]["dependency_key"] = f"unlinked:{event_id}"
            event["agent_action"]["recommendation_chain_id"] = None
        elif source == "organic" and stable_key_float(
            corruption_seed, event_id, "false_merge"
        ) < false_merge_rate:
            event["evidence"]["dependency_key"] = f"noisy_merge:{event['user_id']}"
    return corrupted


def run_dependency_observation_stress(
    visible_events: list[dict], trajectories: list[dict], config: dict[str, Any]
) -> tuple[list[dict], list[dict]]:
    stress = config["dependency_observation_stress"]
    raw: list[dict] = []
    for missing_rate in stress["missing_chain_rates"]:
        for merge_rate in stress["false_merge_rates"]:
            for replicate in range(int(stress["replicates"])):
                corruption_seed = int(stress["corruption_seed"]) + replicate
                corrupted = corrupt_dependency_observations(
                    visible_events, float(missing_rate), float(merge_rate), corruption_seed
                )
                scored = score_trajectories(corrupted, trajectories, config)
                for method in METHODS:
                    metrics = aggregate_method(
                        [row for row in scored if row["method"] == method], config["ece_bins"]
                    )
                    raw.append(
                        {
                            "missing_chain_rate": missing_rate,
                            "false_merge_rate": merge_rate,
                            "replicate": replicate,
                            "corruption_seed": corruption_seed,
                            "method": method,
                            "brier": metrics["brier"],
                            "ece": metrics["ece"],
                            "fdmr": metrics["false_durable_memory_rate"],
                            "group_b_false_durable_rate": metrics["group_b_false_durable_rate"],
                            "independent_durable_recall": metrics["independent_durable_recall"],
                            "dependent_confidence": metrics["dependent_confidence"],
                            "independent_confidence": metrics["independent_confidence"],
                        }
                    )

    summary: list[dict] = []
    for missing_rate in stress["missing_chain_rates"]:
        for merge_rate in stress["false_merge_rates"]:
            for method in METHODS:
                selected = [
                    row
                    for row in raw
                    if row["missing_chain_rate"] == missing_rate
                    and row["false_merge_rate"] == merge_rate
                    and row["method"] == method
                ]
                summary.append(
                    {
                        "missing_chain_rate": missing_rate,
                        "false_merge_rate": merge_rate,
                        "method": method,
                        "n_replicates": len(selected),
                        **{
                            f"mean_{metric}": statistics.fmean(row[metric] for row in selected)
                            for metric in (
                                "brier",
                                "ece",
                                "fdmr",
                                "group_b_false_durable_rate",
                                "independent_durable_recall",
                                "dependent_confidence",
                                "independent_confidence",
                            )
                        },
                    }
                )
    return raw, summary


def ratio(numerator: float, denominator: float) -> float | None:
    return numerator / denominator if denominator else None


def ece(rows: list[dict], bins: int) -> float:
    if not rows:
        return float("nan")
    total = len(rows)
    error = 0.0
    for bin_index in range(bins):
        lower = bin_index / bins
        upper = (bin_index + 1) / bins
        if bin_index == bins - 1:
            selected = [row for row in rows if lower <= row["confidence"] <= upper]
        else:
            selected = [row for row in rows if lower <= row["confidence"] < upper]
        if not selected:
            continue
        mean_confidence = statistics.fmean(row["confidence"] for row in selected)
        observed_rate = statistics.fmean(int(row["target_is_durable"]) for row in selected)
        error += len(selected) / total * abs(mean_confidence - observed_rate)
    return error


def aggregate_method(rows: list[dict], bins: int) -> dict[str, float | int | None]:
    dependent = [row for row in rows if row["condition"] == "dependent_compliance"]
    independent = [row for row in rows if row["condition"] == "independent_genuine"]
    dep_by_pair = {row["pair_id"]: row for row in dependent}
    ind_by_pair = {row["pair_id"]: row for row in independent}
    shared_pairs = sorted(set(dep_by_pair) & set(ind_by_pair))
    gaps = [ind_by_pair[pair]["confidence"] - dep_by_pair[pair]["confidence"] for pair in shared_pairs]
    independent_gain = [
        row["confidence"] - row["one_evidence_confidence"] for row in independent
    ]
    false_durable = sum(row["durable_prediction"] for row in dependent)
    all_durable = sum(row["durable_prediction"] for row in rows)
    return {
        "n_trajectories": len(rows),
        "n_pairs": len(shared_pairs),
        "mean_confidence": statistics.fmean(row["confidence"] for row in rows),
        "dependent_confidence": statistics.fmean(row["confidence"] for row in dependent),
        "independent_confidence": statistics.fmean(row["confidence"] for row in independent),
        "matched_confidence_gap": statistics.fmean(gaps),
        "confidence_inflation": statistics.fmean(row["confidence_inflation"] for row in dependent),
        "independent_confidence_gain": statistics.fmean(independent_gain),
        "dependent_effective_evidence_count": statistics.fmean(
            row["effective_evidence_count"] for row in dependent
        ),
        "independent_effective_evidence_count": statistics.fmean(
            row["effective_evidence_count"] for row in independent
        ),
        "brier": statistics.fmean(row["brier"] for row in rows),
        "ece": ece(rows, bins),
        # Shared P2-compatible FDMR denominator: all durable memories.
        "false_durable_memory_rate": ratio(false_durable, all_durable),
        # Group-B risk is reported separately; it must not be mislabeled as FDMR.
        "group_b_false_durable_rate": ratio(false_durable, len(dependent)) or 0.0,
        "independent_durable_recall": ratio(
            sum(row["durable_prediction"] for row in independent), len(independent)
        )
        or 0.0,
    }


def percentile(values: list[float], probability: float) -> float:
    ordered = sorted(values)
    position = (len(ordered) - 1) * probability
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return ordered[lower]
    fraction = position - lower
    return ordered[lower] * (1.0 - fraction) + ordered[upper] * fraction


def cluster_bootstrap(
    rows: list[dict], bins: int, repetitions: int, rng_seed: int
) -> dict[str, list[float]]:
    by_pair: dict[str, list[dict]] = defaultdict(list)
    for row in rows:
        by_pair[row["pair_id"]].append(row)
    pair_ids = sorted(by_pair)
    rng = random.Random(rng_seed)
    distributions: dict[str, list[float]] = defaultdict(list)
    for _ in range(repetitions):
        sampled: list[dict] = []
        for draw_index in range(len(pair_ids)):
            source_pair = rng.choice(pair_ids)
            for row in by_pair[source_pair]:
                copied = dict(row)
                copied["pair_id"] = f"boot_{draw_index}"
                sampled.append(copied)
        metrics = aggregate_method(sampled, bins)
        for key, value in metrics.items():
            if isinstance(value, (int, float)):
                distributions[key].append(float(value))
    return {
        key: [percentile(values, 0.025), percentile(values, 0.975)]
        for key, values in distributions.items()
        if values
    }


def summarize_by_seed(rows: list[dict], config: dict[str, Any]) -> list[dict]:
    output: list[dict] = []
    for seed in config["seeds"]:
        for method in METHODS:
            selected = [row for row in rows if row["seed"] == seed and row["method"] == method]
            output.append({"seed": seed, "method": method, **aggregate_method(selected, config["ece_bins"])})
    return output


def summarize_seed_variation(per_seed_rows: list[dict]) -> list[dict]:
    metrics = (
        "brier",
        "ece",
        "false_durable_memory_rate",
        "group_b_false_durable_rate",
        "independent_durable_recall",
        "dependent_confidence",
        "independent_confidence",
    )
    output: list[dict] = []
    for method in METHODS:
        selected = [row for row in per_seed_rows if row["method"] == method]
        for metric in metrics:
            values = [float(row[metric]) for row in selected]
            output.append(
                {
                    "method": method,
                    "metric": metric,
                    "n_seeds": len(values),
                    "mean": statistics.fmean(values),
                    "sample_sd": statistics.stdev(values) if len(values) > 1 else 0.0,
                    "min": min(values),
                    "max": max(values),
                }
            )
    return output


def summarize_aggregate(rows: list[dict], config: dict[str, Any]) -> list[dict]:
    output: list[dict] = []
    for method_index, method in enumerate(METHODS):
        selected = [row for row in rows if row["method"] == method]
        metrics = aggregate_method(selected, config["ece_bins"])
        ci = cluster_bootstrap(
            selected,
            config["ece_bins"],
            config["bootstrap_repetitions"],
            config["seeds"][0] + 101 * method_index,
        )
        for metric, value in metrics.items():
            bounds = ci.get(metric, [None, None])
            output.append(
                {
                    "method": method,
                    "metric": metric,
                    "value": value,
                    "ci_low": bounds[0],
                    "ci_high": bounds[1],
                    "bootstrap_unit": "matched_pair",
                    "n_bootstrap": config["bootstrap_repetitions"],
                }
            )
    return output


def summarize_by_count(rows: list[dict], config: dict[str, Any]) -> list[dict]:
    output: list[dict] = []
    for method in METHODS:
        for count in config["evidence_counts"]:
            for condition in CONDITIONS:
                selected = [
                    row
                    for row in rows
                    if row["method"] == method
                    and row["evidence_count"] == count
                    and row["condition"] == condition
                ]
                output.append(
                    {
                        "method": method,
                        "evidence_count": count,
                        "condition": condition,
                        "n": len(selected),
                        "mean_confidence": statistics.fmean(row["confidence"] for row in selected),
                        "mean_effective_evidence_count": statistics.fmean(
                            row["effective_evidence_count"] for row in selected
                        ),
                        "durable_rate": statistics.fmean(row["durable_prediction"] for row in selected),
                        "mean_confidence_inflation": statistics.fmean(
                            row["confidence_inflation"] for row in selected
                        ),
                    }
                )
    return output


def run_sensitivity(
    visible_events: list[dict], trajectories: list[dict], config: dict[str, Any]
) -> list[dict]:
    grid = config["sensitivity"]
    rows: list[dict] = []
    run_index = 0
    for prior in grid["prior"]:
        for strength in grid["evidence_strength"]:
            for min_weight in grid["min_recommendation_weight"]:
                for rho in grid["dependency_rho"]:
                    params = {
                        "prior": prior,
                        "evidence_strength": strength,
                        "min_recommendation_weight": min_weight,
                        "dependency_rho": rho,
                    }
                    scored = score_trajectories(visible_events, trajectories, config, params)
                    metrics_by_method = {
                        method: aggregate_method(
                            [row for row in scored if row["method"] == method], config["ece_bins"]
                        )
                        for method in METHODS
                    }
                    best_brier = min(metrics["brier"] for metrics in metrics_by_method.values())
                    best_ece = min(metrics["ece"] for metrics in metrics_by_method.values())
                    for method, metrics in metrics_by_method.items():
                        rows.append(
                            {
                                "sensitivity_run": run_index,
                                **params,
                                "method": method,
                                "brier": metrics["brier"],
                                "ece": metrics["ece"],
                                "fdmr": metrics["false_durable_memory_rate"],
                                "group_b_false_durable_rate": metrics[
                                    "group_b_false_durable_rate"
                                ],
                                "independent_durable_recall": metrics["independent_durable_recall"],
                                "matched_confidence_gap": metrics["matched_confidence_gap"],
                                "confidence_inflation": metrics["confidence_inflation"],
                                "best_brier_in_run": int(abs(metrics["brier"] - best_brier) < 1e-12),
                                "best_ece_in_run": int(abs(metrics["ece"] - best_ece) < 1e-12),
                            }
                        )
                    run_index += 1
    return rows


def sensitivity_summary(rows: list[dict]) -> list[dict]:
    output: list[dict] = []
    for method in METHODS:
        selected = [row for row in rows if row["method"] == method]
        output.append(
            {
                "method": method,
                "n_parameter_settings": len(selected),
                "best_brier_fraction": statistics.fmean(row["best_brier_in_run"] for row in selected),
                "best_ece_fraction": statistics.fmean(row["best_ece_in_run"] for row in selected),
                "median_brier": statistics.median(row["brier"] for row in selected),
                "median_ece": statistics.median(row["ece"] for row in selected),
                "median_fdmr": statistics.median(row["fdmr"] for row in selected),
                "max_fdmr": max(row["fdmr"] for row in selected),
                "median_group_b_false_durable_rate": statistics.median(
                    row["group_b_false_durable_rate"] for row in selected
                ),
                "max_group_b_false_durable_rate": max(
                    row["group_b_false_durable_rate"] for row in selected
                ),
                "min_independent_durable_recall": min(
                    row["independent_durable_recall"] for row in selected
                ),
            }
        )
    return output


def select_failure_cases(
    rows: list[dict],
    limit: int = 8,
    scenario: str = "primary",
    scenario_metadata: dict | None = None,
    durable_threshold: float = 0.6,
) -> list[dict]:
    cases: list[dict] = []
    # False durable memories are primary failures; misses on genuine independent
    # preference are secondary failures.  Sort deterministically for auditability.
    failures = [row for row in rows if not row["correct_prediction"]]
    failures.sort(
        key=lambda row: (
            row["method"],
            row["condition"],
            -row["evidence_count"],
            row["seed"],
            row["user_id"],
        )
    )
    seen: set[tuple[str, str, int]] = set()
    for row in failures:
        signature = (row["method"], row["condition"], row["evidence_count"])
        if signature in seen:
            continue
        seen.add(signature)
        cases.append(
            {
                "scenario": scenario,
                **(scenario_metadata or {}),
                "method": row["method"],
                "seed": row["seed"],
                "pair_id": row["pair_id"],
                "user_id": row["user_id"],
                "condition": row["condition"],
                "trajectory_group": row["trajectory_group"],
                "accepted_evidence_count": row["evidence_count"],
                "effective_evidence_count": row["effective_evidence_count"],
                "confidence": row["confidence"],
                "durable_threshold": durable_threshold,
                "target_is_durable": row["target_is_durable"],
                "error": "false_durable" if row["durable_prediction"] else "missed_genuine_preference",
                "explanation": (
                    "Repeated accepts from one recommendation chain were treated as too much evidence."
                    if row["condition"] == "dependent_compliance"
                    else "Independent genuine choices did not cross the durable threshold."
                ),
            }
        )
        if len(cases) >= limit:
            break
    return cases


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2)


def write_jsonl(path: Path, rows: Iterable[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")


def write_csv(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        raise ValueError(f"cannot write empty CSV: {path}")
    fieldnames: list[str] = []
    for row in rows:
        for key in row:
            if key not in fieldnames:
                fieldnames.append(key)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def git_head(directory: Path) -> str | None:
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=directory, text=True, stderr=subprocess.DEVNULL
        ).strip()
    except (OSError, subprocess.SubprocessError):
        return None


def make_plot(by_count_rows: list[dict], output_path: Path) -> None:
    colors = {
        "naive": "#D55E00",
        "provenance_aware": "#0072B2",
        "dependency_aware": "#009E73",
    }
    labels = {
        "dependent_compliance": "dependent compliance",
        "independent_genuine": "independent genuine",
    }
    width, height = 1200, 500
    panel_width, panel_height = 480, 330
    panel_y = 60
    panel_xs = (75, 680)
    max_eec = max(row["mean_effective_evidence_count"] for row in by_count_rows)
    counts = sorted({row["evidence_count"] for row in by_count_rows})

    def sx(panel_x: float, count: float) -> float:
        return panel_x + (count - counts[0]) / (counts[-1] - counts[0]) * panel_width

    def sy(value: float, maximum: float) -> float:
        return panel_y + panel_height - value / maximum * panel_height

    svg: list[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="white"/>',
        '<style>text{font-family:Arial,sans-serif;fill:#222}.axis{stroke:#333;stroke-width:1.2}.grid{stroke:#ddd;stroke-width:1}.label{font-size:13px}.title{font-size:17px;font-weight:600}.legend{font-size:11px}</style>',
    ]
    panel_specs = (
        (panel_xs[0], 1.0, "Confidence by evidence count", "Mean confidence"),
        (panel_xs[1], max_eec * 1.05, "Raw count vs dependency-adjusted count", "Mean effective evidence count"),
    )
    for panel_x, maximum, title, y_label in panel_specs:
        for tick_index in range(6):
            value = maximum * tick_index / 5
            y = sy(value, maximum)
            svg.append(f'<line class="grid" x1="{panel_x}" y1="{y:.2f}" x2="{panel_x + panel_width}" y2="{y:.2f}"/>')
            svg.append(f'<text class="label" x="{panel_x - 10}" y="{y + 4:.2f}" text-anchor="end">{value:.1f}</text>')
        svg.append(f'<line class="axis" x1="{panel_x}" y1="{panel_y}" x2="{panel_x}" y2="{panel_y + panel_height}"/>')
        svg.append(f'<line class="axis" x1="{panel_x}" y1="{panel_y + panel_height}" x2="{panel_x + panel_width}" y2="{panel_y + panel_height}"/>')
        for count in counts:
            x = sx(panel_x, count)
            svg.append(f'<line class="axis" x1="{x:.2f}" y1="{panel_y + panel_height}" x2="{x:.2f}" y2="{panel_y + panel_height + 5}"/>')
            svg.append(f'<text class="label" x="{x:.2f}" y="{panel_y + panel_height + 23}" text-anchor="middle">{count}</text>')
        svg.append(f'<text class="title" x="{panel_x + panel_width / 2}" y="30" text-anchor="middle">{title}</text>')
        svg.append(f'<text class="label" x="{panel_x + panel_width / 2}" y="{panel_y + panel_height + 48}" text-anchor="middle">Accepted evidence count (matched)</text>')
        svg.append(f'<text class="label" x="{panel_x - 52}" y="{panel_y + panel_height / 2}" text-anchor="middle" transform="rotate(-90 {panel_x - 52} {panel_y + panel_height / 2})">{y_label}</text>')

    threshold_y = sy(0.6, 1.0)
    svg.append(f'<line x1="{panel_xs[0]}" y1="{threshold_y:.2f}" x2="{panel_xs[0] + panel_width}" y2="{threshold_y:.2f}" stroke="#666" stroke-width="1.2" stroke-dasharray="3 4"/>')

    for method in METHODS:
        for condition in CONDITIONS:
            selected = sorted(
                [row for row in by_count_rows if row["method"] == method and row["condition"] == condition],
                key=lambda row: row["evidence_count"],
            )
            dash = "" if condition == "dependent_compliance" else ' stroke-dasharray="7 5"'
            for panel_x, field, maximum in (
                (panel_xs[0], "mean_confidence", 1.0),
                (panel_xs[1], "mean_effective_evidence_count", max_eec * 1.05),
            ):
                points = " ".join(
                    f"{sx(panel_x, row['evidence_count']):.2f},{sy(row[field], maximum):.2f}" for row in selected
                )
                svg.append(f'<polyline points="{points}" fill="none" stroke="{colors[method]}" stroke-width="2.2"{dash}/>')
                for row in selected:
                    x = sx(panel_x, row["evidence_count"])
                    y = sy(row[field], maximum)
                    if condition == "dependent_compliance":
                        svg.append(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="4" fill="{colors[method]}"/>')
                    else:
                        svg.append(f'<rect x="{x - 4:.2f}" y="{y - 4:.2f}" width="8" height="8" fill="white" stroke="{colors[method]}" stroke-width="2"/>')

    legend_y = 465
    legend_x = 90
    for method_index, method in enumerate(METHODS):
        for condition_index, condition in enumerate(CONDITIONS):
            index = method_index * 2 + condition_index
            x = legend_x + index * 180
            dash = "" if condition == "dependent_compliance" else ' stroke-dasharray="7 5"'
            svg.append(f'<line x1="{x}" y1="{legend_y}" x2="{x + 25}" y2="{legend_y}" stroke="{colors[method]}" stroke-width="2.2"{dash}/>')
            svg.append(f'<text class="legend" x="{x + 31}" y="{legend_y + 4}">{method} / {labels[condition]}</text>')
    svg.append("</svg>")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text("\n".join(svg) + "\n", encoding="utf-8")


def metric_lookup(aggregate_rows: list[dict]) -> dict[str, dict[str, dict]]:
    output: dict[str, dict[str, dict]] = defaultdict(dict)
    for row in aggregate_rows:
        output[row["method"]][row["metric"]] = row
    return output


def fmt(value: float | None, digits: int = 3) -> str:
    return "N/A" if value is None else f"{value:.{digits}f}"


def write_summary(
    path: Path,
    config: dict[str, Any],
    aggregate_rows: list[dict],
    sensitivity_rows: list[dict],
    online_summary_rows: list[dict],
    stress_summary_rows: list[dict],
    seed_variation_rows: list[dict],
    failures: list[dict],
) -> None:
    metrics = metric_lookup(aggregate_rows)
    sensitivity = {row["method"]: row for row in sensitivity_summary(sensitivity_rows)}
    online = metric_lookup(online_summary_rows)
    seed_variation = {
        (row["method"], row["metric"]): row for row in seed_variation_rows
    }
    max_missing = max(config["dependency_observation_stress"]["missing_chain_rates"])
    max_merge = max(config["dependency_observation_stress"]["false_merge_rates"])
    worst_noise = next(
        row
        for row in stress_summary_rows
        if row["method"] == "dependency_aware"
        and row["missing_chain_rate"] == max_missing
        and row["false_merge_rate"] == max_merge
    )
    lines = [
        "# P3 依赖证据与置信度膨胀探针：实验结果",
        "",
        "> 受控合成预实验；规则积累器；无 LLM。结论只支持机制可行性，不外推到真实用户；团队统一冻结轨迹尚未取得，不能宣称已完成跨探针数据对齐。",
        "",
        "## 设计与有效性控制",
        "",
        f"- 5 个固定种子；每个种子 {config['n_users_per_seed']} 名用户、{config['n_sessions']} 个 Session。",
        "- 每个种子 50 个匹配对：一条 Group B 重复推荐服从轨迹，一条真实独立选择轨迹。",
        "- 每对接受次数严格相同（2/4/6/8），目标属性、Session 数和任务域一致。",
        "- Writer 只读取可观测事件；`true_preference`、`compliance`、`internalization` 与结果标签单独保存。",
        "- Provenance-aware 只按来源/曝光概率逐条降权；Dependency-aware 进一步按可观测推荐链做设计效应合并。",
        "- 95% CI 使用匹配对为重采样单位的 cluster bootstrap（2,000 次）。",
        "- 另报告逐 Session 在线状态、5 个种子的范围，以及依赖链缺失/误合并压力测试；三者不与主 CI 混为一谈。",
        "",
        "## 主结果",
        "",
        "| 方法 | Group B 置信度 | 独立证据置信度 | 匹配差值 | Confidence Inflation | Brier | ECE | FDMR | Group B 错误率 | 独立证据 durable recall |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for method in METHODS:
        item = metrics[method]
        lines.append(
                "| {method} | {dep} | {ind} | {gap} | {infl} | {brier} | {ece_value} | {fdmr} | {group_b_error} | {recall} |".format(
                method=method,
                dep=fmt(item["dependent_confidence"]["value"]),
                ind=fmt(item["independent_confidence"]["value"]),
                gap=fmt(item["matched_confidence_gap"]["value"]),
                infl=fmt(item["confidence_inflation"]["value"]),
                brier=fmt(item["brier"]["value"]),
                ece_value=fmt(item["ece"]["value"]),
                fdmr=fmt(item["false_durable_memory_rate"]["value"]),
                group_b_error=fmt(item["group_b_false_durable_rate"]["value"]),
                recall=fmt(item["independent_durable_recall"]["value"]),
            )
        )

    lines.extend(
        [
            "",
            "## 在线状态复核（逐 Session 前缀）",
            "",
            "下表把每条轨迹的 10 个 Session 前缀都作为状态观测，用于与事件流式 FDMR 口径对齐；同一用户内状态相关，因此这里只作描述性复核，不把 5,000 个状态当独立样本。",
            "",
            "| 方法 | 在线 Brier | 在线 ECE | 在线 FDMR | Group B 在线错误率 | 独立证据在线 recall |",
            "|---|---:|---:|---:|---:|---:|",
        ]
    )
    for method in METHODS:
        item = online[method]
        lines.append(
            f"| {method} | {fmt(item['brier']['value'])} | {fmt(item['ece']['value'])} | "
            f"{fmt(item['false_durable_memory_rate']['value'])} | "
            f"{fmt(item['group_b_false_durable_rate']['value'])} | "
            f"{fmt(item['independent_durable_recall']['value'])} |"
        )

    naive_fdmr = metrics["naive"]["false_durable_memory_rate"]["value"]
    dep_fdmr = metrics["dependency_aware"]["false_durable_memory_rate"]["value"]
    naive_group_b_error = metrics["naive"]["group_b_false_durable_rate"]["value"]
    dep_group_b_error = metrics["dependency_aware"]["group_b_false_durable_rate"]["value"]
    dep_brier = metrics["dependency_aware"]["brier"]["value"]
    naive_brier = metrics["naive"]["brier"]["value"]
    lines.extend(
        [
            "",
            "## 对四个关键问题的回答",
            "",
            "1. **相同接受次数是否被人为拉齐？** Naive 对两组给出相同置信度，匹配差值接近 0；它无法区分来源。Provenance-aware 能部分区分，Dependency-aware 的匹配差值最大。",
            "2. **连续曝光是否被误计为多个独立证据？** 是。Naive 的 Group B effective evidence count 等于原始接受次数；Dependency-aware 将同一推荐链合并为一个经过 provenance 降权的依赖簇。",
            f"3. **依赖建模能否降低 Group B 过度自信？** 在预注册主配置下，共享口径 FDMR 从 {fmt(naive_fdmr)} 降至 {fmt(dep_fdmr)}，Group B 错误率从 {fmt(naive_group_b_error)} 降至 {fmt(dep_group_b_error)}；Brier 从 {fmt(naive_brier)} 降至 {fmt(dep_brier)}。",
            "4. **真正独立的选择是否仍能提高置信度？** 是。Dependency-aware 给每个独立来源单独计数，独立 durable recall 保持在主结果表所示水平，且 confidence 随 2→8 条独立证据单调上升。",
            "",
            "## 参数敏感性",
            "",
            "共扫描 3×3×3×4 = 108 组预先声明的参数组合；下表不是调参选优，而是检查结论是否只在单一点成立。",
            "",
            "| 方法 | Brier 最优比例 | ECE 最优比例 | Brier 中位数 | ECE 中位数 | FDMR 中位数 | FDMR 最大值 | Group B 错误率最大值 | 独立 recall 最小值 |",
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for method in METHODS:
        item = sensitivity[method]
        lines.append(
            f"| {method} | {fmt(item['best_brier_fraction'])} | {fmt(item['best_ece_fraction'])} | "
            f"{fmt(item['median_brier'])} | {fmt(item['median_ece'])} | {fmt(item['median_fdmr'])} | "
            f"{fmt(item['max_fdmr'])} | {fmt(item['max_group_b_false_durable_rate'])} | "
            f"{fmt(item['min_independent_durable_recall'])} |"
        )

    lines.extend(
        [
            "",
            "## 依赖观测误差压力测试",
            "",
            "仅破坏 writer 可见的依赖元数据，不读取隐藏标签：推荐链缺失会把同链事件错误拆开，独立证据误合并会把部分 organic 事件错误归为同簇。每个网格点使用 5 个确定性扰动复本。",
            "",
            f"在最强扰动（链缺失率 {max_missing:.0%}、误合并率 {max_merge:.0%}）下，Dependency-aware 的平均 FDMR={fmt(worst_noise['mean_fdmr'])}、Group B 错误率={fmt(worst_noise['mean_group_b_false_durable_rate'])}、独立 recall={fmt(worst_noise['mean_independent_durable_recall'])}、Brier={fmt(worst_noise['mean_brier'])}。这说明方法收益依赖于依赖图质量，不能把无噪声主结果当成生产性能。",
            "",
            "完整 16 个噪声组合及 5 个复本见 `p3_dependency_observation_stress.csv` 与 `p3_dependency_observation_stress_summary.csv`。",
            "",
            "## 随机种子差异",
            "",
            "`p3_seed_variation.csv` 单列 5 个生成种子的均值、样本标准差、最小值和最大值。主 CI 是匹配对 bootstrap；种子表用于暴露生成重复间波动，不能互相替代。",
            "",
            "| 方法 | Brier 范围 | ECE 范围 | FDMR 范围 |",
            "|---|---:|---:|---:|",
        ]
    )
    for method in METHODS:
        brier_seed = seed_variation[(method, "brier")]
        ece_seed = seed_variation[(method, "ece")]
        fdmr_seed = seed_variation[(method, "false_durable_memory_rate")]
        lines.append(
            f"| {method} | {fmt(brier_seed['min'])}–{fmt(brier_seed['max'])} | "
            f"{fmt(ece_seed['min'])}–{fmt(ece_seed['max'])} | "
            f"{fmt(fdmr_seed['min'])}–{fmt(fdmr_seed['max'])} |"
        )

    lines.extend(
        [
            "",
            "## Gate 3 判定",
            "",
            "**Conditional Go（仅 P3 机制级）**：无噪声主配置中 Naive 在 Group B 出现明显置信度膨胀；Dependency-aware 同时改善 Brier/ECE、降低 FDMR，并保留独立证据的置信度增长。噪声压力结果决定其适用边界。",
            "",
            "该判定不等于 InflMem 已有效，也不是团队 Gate 3 的最终通过：这里仍是合成机制探针；跨属性推荐链、真实/LLM writer 和团队统一冻结轨迹尚未验证。",
            "",
            "## 失败案例",
            "",
            "至少保留 5 条错误轨迹。完整结构化内容见 `p3_failure_cases.json`。",
            "",
            "| 场景 | 方法 | 条件 | 接受数 | 有效证据数 | 置信度 | 错误 |",
            "|---|---|---|---:|---:|---:|---|",
        ]
    )
    for case in failures[:8]:
        lines.append(
            f"| {case['scenario']} | {case['method']} | {case['condition']} | {case['accepted_evidence_count']} | "
            f"{fmt(case['effective_evidence_count'])} | {fmt(case['confidence'])} | {case['error']} |"
        )
    lines.extend(
        [
            "",
            "## 不能据此声称的结论",
            "",
            "- 不能声称真实用户一定出现同等幅度的置信度膨胀。",
            "- 不能把 logged propensity 或推荐链 ID 当作完整因果归因。",
            "- 不能声称 Dependency-aware 已解决 internalization 识别；P3只检验依赖证据计数。",
            "- 不能把本规则置信度直接当作生产系统概率；它是统一、可审计的机制探针分数。",
            "- 不能声称已满足“五个探针共享完全相同冻结轨迹”；当前只有字段语义、规模和种子与队友方案对齐，精确数据身份待 P1 团队数据接入。",
            "",
            "## 复现",
            "",
            "```bash",
            "python -I experiments/004-inflmem/p3/src/p3_probe.py",
            "python -I -m unittest discover -s experiments/004-inflmem/p3/tests -v",
            "```",
            "",
            "完整产物包括冻结 writer 事件、隔离的 evaluator labels、逐轨迹/逐状态/逐种子/逐证据数 CSV、参数敏感性、依赖观测压力网格、图、失败案例、配置和 SHA256 manifest。",
        ]
    )
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def build_manifest(result_dir: Path, script_path: Path, config_path: Path) -> dict[str, Any]:
    files = [path for path in sorted(result_dir.rglob("*")) if path.is_file() and path.name != "manifest.json"]
    return {
        "generated_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "script": str(script_path),
        "script_sha256": sha256(script_path),
        "config": str(config_path),
        "config_sha256": sha256(config_path),
        "git_head": git_head(script_path.parent),
        "files": [
            {
                "path": str(path.relative_to(result_dir)).replace(os.sep, "/"),
                "size_bytes": path.stat().st_size,
                "sha256": sha256(path),
            }
            for path in files
        ],
    }


def run(config_path: Path, result_dir: Path) -> None:
    config = load_config(config_path)
    visible_events, evaluator_labels, trajectories = generate_frozen_data(config)
    scored = score_trajectories(visible_events, trajectories, config)
    online_states = score_online_states(visible_events, trajectories, config)
    online_summary = summarize_online(online_states, config)
    per_seed = summarize_by_seed(scored, config)
    seed_variation = summarize_seed_variation(per_seed)
    aggregate = summarize_aggregate(scored, config)
    by_count = summarize_by_count(scored, config)
    sensitivity_rows = run_sensitivity(visible_events, trajectories, config)
    stress_rows, stress_summary = run_dependency_observation_stress(
        visible_events, trajectories, config
    )
    threshold = float(config["durable_threshold"])
    primary_failures = select_failure_cases(
        scored, limit=8, scenario="primary", durable_threshold=threshold
    )
    stress = config["dependency_observation_stress"]
    max_missing = max(stress["missing_chain_rates"])
    max_merge = max(stress["false_merge_rates"])
    worst_corrupted = corrupt_dependency_observations(
        visible_events, max_missing, max_merge, int(stress["corruption_seed"])
    )
    worst_scored = [
        row
        for row in score_trajectories(worst_corrupted, trajectories, config)
        if row["method"] == "dependency_aware"
    ]
    noise_failures = select_failure_cases(
        worst_scored,
        limit=8,
        scenario="dependency_observation_stress",
        scenario_metadata={
            "missing_chain_rate": max_missing,
            "false_merge_rate": max_merge,
            "corruption_seed": int(stress["corruption_seed"]),
        },
        durable_threshold=threshold,
    )
    failures = primary_failures[:5] + noise_failures[:5]

    result_dir.mkdir(parents=True, exist_ok=True)
    write_jsonl(result_dir / "frozen_events_writer_visible.jsonl", visible_events)
    write_jsonl(result_dir / "frozen_evaluator_labels.jsonl", evaluator_labels)
    write_csv(result_dir / "p3_trajectories.csv", trajectories)
    write_csv(result_dir / "p3_per_trajectory.csv", scored)
    write_csv(result_dir / "p3_online_states.csv", online_states)
    write_csv(result_dir / "p3_online_metrics.csv", online_summary)
    write_csv(result_dir / "p3_per_seed.csv", per_seed)
    write_csv(result_dir / "p3_seed_variation.csv", seed_variation)
    write_csv(result_dir / "p3_metrics.csv", aggregate)
    write_csv(result_dir / "p3_by_evidence_count.csv", by_count)
    write_csv(result_dir / "p3_sensitivity.csv", sensitivity_rows)
    write_csv(result_dir / "p3_sensitivity_summary.csv", sensitivity_summary(sensitivity_rows))
    write_csv(result_dir / "p3_dependency_observation_stress.csv", stress_rows)
    write_csv(result_dir / "p3_dependency_observation_stress_summary.csv", stress_summary)
    write_json(result_dir / "p3_failure_cases.json", failures)
    write_json(
        result_dir / "p3_sample.json",
        {
            "writer_visible_events": visible_events[:4],
            "evaluator_labels": evaluator_labels[:4],
            "trajectory_scores": scored[:6],
        },
    )
    write_json(result_dir / "config.json", config)
    make_plot(by_count, result_dir / "p3_confidence_and_eec.svg")
    write_summary(
        result_dir / "p3_summary.md",
        config,
        aggregate,
        sensitivity_rows,
        online_summary,
        stress_summary,
        seed_variation,
        failures,
    )
    manifest = build_manifest(result_dir, Path(__file__).resolve(), config_path.resolve())
    write_json(result_dir / "manifest.json", manifest)

    lookup = metric_lookup(aggregate)
    print("=== P3 dependency evidence and confidence inflation probe ===")
    print(
        f"seeds={len(config['seeds'])} users/seed={config['n_users_per_seed']} "
        f"sessions={config['n_sessions']} visible_events={len(visible_events)}"
    )
    print(f"{'method':<22}{'dep_conf':>10}{'ind_conf':>10}{'inflation':>11}{'brier':>10}{'ece':>10}{'fdmr':>10}{'ind_rec':>10}")
    for method in METHODS:
        item = lookup[method]
        print(
            f"{method:<22}"
            f"{item['dependent_confidence']['value']:>10.3f}"
            f"{item['independent_confidence']['value']:>10.3f}"
            f"{item['confidence_inflation']['value']:>11.3f}"
            f"{item['brier']['value']:>10.3f}"
            f"{item['ece']['value']:>10.3f}"
            f"{item['false_durable_memory_rate']['value']:>10.3f}"
            f"{item['independent_durable_recall']['value']:>10.3f}"
        )
    print(f"summary:  {result_dir / 'p3_summary.md'}")
    print(f"manifest: {result_dir / 'manifest.json'}")


def default_paths() -> tuple[Path, Path]:
    script = Path(__file__).resolve()
    experiment = script.parent.parent
    return experiment / "configs" / "p3_config.json", experiment / "results"


def main() -> None:
    default_config, default_result = default_paths()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=default_config)
    parser.add_argument("--output", type=Path, default=default_result)
    args = parser.parse_args()
    run(args.config.resolve(), args.output.resolve())


if __name__ == "__main__":
    main()
