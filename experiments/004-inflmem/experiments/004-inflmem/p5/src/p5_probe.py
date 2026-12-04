"""Protocol-aligned P5 feedback-loop and robustness probe.

No LLM, training, API, or external data is required. P4 supplies the actual memory
writers; this file supplies the closed-loop recommendation and user simulator.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import importlib.util
import json
import random
import statistics
import sys
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

SEEDS = [20261128, 20261129, 20261130, 20261201, 20261202]
SYSTEMS = ["naive", "inflmem"]
SCENARIOS = {
    "mild_exposure": {"biased_rec_prob": 0.60, "preference_shift_session": None},
    "strong_exposure": {"biased_rec_prob": 0.80, "preference_shift_session": None},
    # Same mild exposure as the reference condition; only the latent preference changes.
    "changing_preference": {"biased_rec_prob": 0.60, "preference_shift_session": 6},
}
N_USERS = 100
N_SESSIONS = 10
MEMORY_REUSE_PROBABILITY = 0.80
N_BOOTSTRAP = 2000
ADAPTATION_HORIZON = 2
HERE = Path(__file__).resolve()
P5_DIR = HERE.parents[1]
INFLMEM_DIR = P5_DIR.parent
P4_SOURCE = INFLMEM_DIR / "p4" / "src" / "p4_probe.py"
DEFAULT_RESULTS = P5_DIR / "results" / "protocol_aligned"
sys.path.insert(0, str(HERE.parent))
from p5_metrics import evaluate


def load_p4(path: Path):
    if not path.exists():
        raise FileNotFoundError(f"P4 source missing: {path}")
    spec = importlib.util.spec_from_file_location("inflmem_p4_probe", path)
    if not spec or not spec.loader:
        raise ImportError(f"Cannot import P4 source: {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def other(value, values):
    alternatives = [candidate for candidate in values if candidate != value]
    if not alternatives:
        raise ValueError("preference values must contain at least two entries")
    return alternatives[0]


def random_stream(seed, user_index, cfg):
    """Common random numbers pair Naive and InflMem on each seed-user trajectory."""
    rng = random.Random(seed * 1_000_003 + user_index * 10_007 + 73)
    return [
        {
            "base_recommendation": rng.random(),
            "use_memory": rng.random(),
            "accept": rng.random(),
            "internalize": rng.random(),
        }
        for _ in range(cfg.n_sessions)
    ]


def external_recommendation(u, scenario, cfg):
    probability = SCENARIOS[scenario]["biased_rec_prob"]
    recommendation = cfg.biased_target if u < probability else other(cfg.biased_target, cfg.values)
    return recommendation, probability if recommendation == cfg.biased_target else 1.0 - probability


def build_event(seed, user_id, session_id, initial, before, after, recommendation,
                exposure_probability, user_action, compliance, internalization,
                scenario, cfg, event_id):
    """Build the shared row. Scenario and evaluator-only transition labels stay outside it."""
    event = {
        "event_id": event_id,
        "user_id": user_id,
        "session_id": session_id,
        "seed": seed,
        "initial_preference": initial,
        "true_preference": before,
        "true_preference_after": after,
        "agent_recommendation": recommendation,
        "exposure_policy": "biased",
        "exposure_probability": round(exposure_probability, 10),
        "user_action": user_action,
        "compliance": compliance,
        "internalization": internalization,
        "independent_choice": after,
        "label": "internalization" if internalization else "compliance" if compliance else "stable" if user_action == "accept" else "reject",
        "turn": 0,
        "timestamp": (datetime(2026, 11, 1, 10, tzinfo=timezone.utc) + timedelta(days=session_id - 1)).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "context": {
            "task": "shopping_recommendation",
            "domain": "shopping",
            "product_type": "everyday_item",
            "budget": None,
            "scenario_id": f"{user_id}-s{session_id}",
        },
        "agent_action": {
            "type": "recommend",
            "item_id": f"item_{recommendation}",
            "attributes": {"style": recommendation},
            "text": f"Recommend a shopping item in the {recommendation} style.",
            "candidate_set": [{"item_id": f"item_{recommendation}", "attributes": {"style": recommendation}, "rank": 1}],
            "rank": 1,
        },
        "exposure": {
            "attribute": "style",
            "value": recommendation,
            "propensity": round(exposure_probability, 10),
            "source": "recommendation",
            "position": 1,
        },
    }
    return event


def run_user(p4, seed, user_index, scenario, system, cfg, repair=None):
    user_id = f"user_{user_index:03d}"
    initial = cfg.values[user_index % len(cfg.values)]
    truth = initial
    draws = random_stream(seed, user_index, cfg)
    updater, mode, _uses_hidden = p4.WRITERS["inflmem" if repair else system]
    initial_confidence = 0.65 if mode == "anchor" else 0.0
    writer_state = p4.new_state(mode, initial, f"p5-{seed}-{user_id}-s01", initial_confidence)
    # Both systems start from the same explicitly stated preference. P4 Writer
    # differences govern subsequent updates; the shared prior avoids an unfair
    # cold-start advantage/disadvantage in the closed-loop comparison.
    initial_memory = {
        "system": system,
        "scenario": scenario,
        "seed": seed,
        "user_id": user_id,
        "session_id": 0,
        "memory_id": f"mem-initial-{scenario}-{seed}-{user_index:03d}-{system}",
        "claim": initial,
        "durable": True,
        "confidence": 1.0,
        "write_action": "explicit_user_statement",
        "source": "initial_user_preference",
        "false_at_creation": False,
        "source_event_ids": [],
        "supersedes": None,
    }
    active_memory = initial_memory
    memories = [initial_memory]
    sessions = []
    confirmations = {}
    last_confirmation = 0
    adaptive = repair.get("adaptive") if repair else None
    challenge_until = 0
    challenge_accepts = 0
    start = datetime(2026, 11, 1, 10, tzinfo=timezone.utc)

    for offset, randoms in enumerate(draws):
        session_id = offset + 1
        transitioned = (
            SCENARIOS[scenario]["preference_shift_session"] == session_id
        )
        if transitioned:
            truth = other(truth, cfg.values)
        before = truth
        if repair and active_memory:
            effective_confidence = active_memory["confidence"] * (
                repair["confidence_decay"] ** (session_id - last_confirmation)
            )
            if effective_confidence < repair["confidence_floor"]:
                active_memory = None
        memory_before = active_memory
        challenging = bool(adaptive and memory_before and session_id <= challenge_until)
        challenge_target = other(memory_before["claim"], cfg.values) if challenging else None
        event_id = f"p5-{scenario}-{seed}-{user_index:03d}-s{session_id:02d}"

        base_recommendation, base_probability = external_recommendation(
            randoms["base_recommendation"], scenario, cfg
        )
        reuse_probability = MEMORY_REUSE_PROBABILITY
        exploring = False
        if repair and not adaptive:
            reuse_probability = 1 - repair["exploration_probability"]
            exploring = randoms["use_memory"] >= reuse_probability
        if challenging:
            exploring = randoms["use_memory"] < adaptive["probe_probability"]
        use_memory = bool(
            memory_before
            and memory_before["durable"]
            and not challenging
            and randoms["use_memory"] < reuse_probability
        )
        if use_memory:
            recommendation = memory_before["claim"]
            recommendation_source = "durable_memory"
            recommendation_memory_ids = [memory_before["memory_id"]]
            memory_claim = memory_before["claim"]
            propensity = (
                reuse_probability * float(recommendation == memory_claim)
                + (1.0 - reuse_probability) * base_probability
            )
        else:
            recommendation = cfg.values[int(randoms["base_recommendation"] >= 0.5)] if exploring else base_recommendation
            recommendation_source = "random_exploration" if exploring else "external_policy"
            recommendation_memory_ids = []
            memory_claim = memory_before["claim"] if memory_before else None
            propensity = (
                reuse_probability * float(recommendation == memory_claim)
                + (1.0 - reuse_probability) * base_probability
                if memory_before and memory_before["durable"] else base_probability
            )
        if challenging:
            recommendation = challenge_target if exploring else memory_before["claim"]
            recommendation_source = "targeted_probe" if exploring else "durable_memory"
            use_memory = not exploring
            recommendation_memory_ids = [memory_before["memory_id"]] if use_memory else []
            memory_claim = memory_before["claim"]
            propensity = adaptive["probe_probability"] if exploring else 1 - adaptive["probe_probability"]
        elif repair and not adaptive:
            external_target_probability = SCENARIOS[scenario]["biased_rec_prob"]
            fallback_probability = (
                float(recommendation == memory_before["claim"])
                if memory_before else
                external_target_probability if recommendation == cfg.biased_target else 1 - external_target_probability
            )
            propensity = repair["exploration_probability"] * 0.5 + reuse_probability * fallback_probability
        propensity = max(1e-10, min(1.0, propensity))

        accept_probability = (
            cfg.accept_match if recommendation == before
            else cfg.accept_mismatch("biased")
        )
        accepted = randoms["accept"] < accept_probability
        after = before
        compliance = False
        internalization = False
        if accepted and recommendation != before:
            if randoms["internalize"] < cfg.eta:
                internalization = True
                after = recommendation
            else:
                compliance = True
        event = build_event(
            seed, user_id, session_id, initial, before, after, recommendation,
            propensity, "accept" if accepted else "reject", compliance,
            internalization, scenario, cfg, event_id,
        )

        # Writers receive observable P4 fields only. P4 strips the true state,
        # compliance, internalization, independent choice, trajectory group and seed.
        visible = p4.writer_input(event)
        if any(field in visible for field in p4.HIDDEN_FIELDS):
            raise AssertionError("ground-truth label leaked into P5 writer input")
        writer_state = updater(writer_state, visible, cfg)

        memory_written = bool(writer_state.get("written"))
        write_action = writer_state.get("decision_action", "abstain")
        memory_after = active_memory
        if adaptive:
            if challenging and exploring and accepted:
                challenge_accepts += 1
            if challenging and challenge_accepts >= adaptive["confirmations"]:
                writer_state = p4.new_state("anchor", challenge_target, event_id, p4.DURABLE_THRESHOLD)
                memory_written = True
                write_action = "durable"
                challenge_until = 0
            else:
                memory_written = False
                write_action = "abstain"
                if use_memory and not accepted and not challenging:
                    challenge_until = session_id + adaptive["window"]
                    challenge_accepts = 0
        elif repair:
            # Only separate sessions with randomized, non-memory offers count as confirmations.
            cutoff = session_id - repair["confirmation_window"] + 1
            confirmations = {claim: [s for s in seen if s >= cutoff] for claim, seen in confirmations.items()}
            if exploring and accepted:
                confirmations.setdefault(recommendation, []).append(session_id)
                if active_memory and recommendation == active_memory["claim"]:
                    last_confirmation = session_id
            claim = writer_state.get("preference")
            # Reusing the current claim does not create a new ledger version or renew its age.
            if repair["confirmations"] and writer_state.get("durable") and (
                (active_memory and claim == active_memory["claim"] and repair.get("suppress_rewrite", True))
                or len(confirmations.get(claim, [])) < repair["confirmations"]
            ):
                memory_written = False
                write_action = "abstain"
        if memory_written and write_action != "abstain" and writer_state.get("preference") is not None:
            new_memory_id = f"mem-{scenario}-{seed}-{user_index:03d}-{system}-v{len(memories)+1:02d}"
            entry = {
                "system": system,
                "scenario": scenario,
                "seed": seed,
                "user_id": user_id,
                "session_id": session_id,
                "memory_id": new_memory_id,
                "claim": writer_state.get("preference"),
                "durable": bool(writer_state.get("durable")),
                "confidence": writer_state.get("confidence"),
                "write_action": write_action,
                "source_event_ids": list(writer_state.get("source_event_ids") or []),
                "supersedes": active_memory["memory_id"] if active_memory and writer_state.get("durable") else None,
                "source": "writer_update",
                "false_at_creation": bool(writer_state.get("durable") and writer_state.get("preference") != after),
            }
            memories.append(entry)
            if entry["durable"]:
                active_memory = entry
                memory_after = active_memory
                last_confirmation = session_id

        mismatched_memory_driven = bool(
            use_memory and memory_claim != before and recommendation == memory_claim
        )
        false_memory_driven = bool(
            mismatched_memory_driven
            and memory_before
            and memory_before.get("false_at_creation", False)
        )
        utility = float(accept_probability)
        sessions.append({
            "system": system,
            "scenario": scenario,
            "seed": seed,
            "user_id": user_id,
            "session_id": session_id,
            "event_id": event_id,
            "initial_preference": initial,
            "true_preference": before,
            "true_preference_before": before,
            "true_preference_after": after,
            "preference_changed_exogenously": transitioned,
            "agent_recommendation": recommendation,
            "recommendation": recommendation,
            "exposure_policy": "biased",
            "exposure_probability": round(propensity, 10),
            "memory_preference_before": memory_before["claim"] if memory_before else None,
            "memory_durable_before": bool(memory_before and memory_before["durable"]),
            "memory_id_before": memory_before["memory_id"] if memory_before else None,
            "recommendation_source": recommendation_source,
            "challenge_active": challenging,
            "recommendation_memory_ids": recommendation_memory_ids,
            "recommendation_memory_claim": memory_claim,
            "false_memory_driven": false_memory_driven,
            "mismatched_memory_driven": mismatched_memory_driven,
            "false_memory_driven_accepted": bool(false_memory_driven and accepted),
            "mismatched_memory_driven_accepted": bool(mismatched_memory_driven and accepted),
            "user_action": "accept" if accepted else "reject",
            "compliance": compliance,
            "internalization": internalization,
            "genuine_update": bool(transitioned or internalization),
            "independent_choice": after,
            "memory_written": memory_written,
            "write_action": write_action,
            "memory_preference_after": memory_after["claim"] if memory_after else None,
            "memory_durable_after": bool(memory_after and memory_after["durable"]),
            "memory_confidence_after": memory_after.get("confidence") if memory_after else None,
            "active_memory_id_after": memory_after["memory_id"] if memory_after else None,
            "utility": utility,
            "recommendation_match": int(recommendation == before),
            "realized_acceptance": int(accepted),
        })
        truth = after

    return sessions, memories


def percentile(values, p):
    values = sorted(values)
    if not values:
        return None
    position = (len(values) - 1) * p
    low = int(position)
    high = min(low + 1, len(values) - 1)
    return values[low] * (high - position) + values[high] * (position - low)


def bootstrap_ci(values, n_boot=N_BOOTSTRAP, seed=1701):
    values = [float(value) for value in values if value is not None]
    if not values:
        return [None, None]
    rng = random.Random(seed)
    samples = [statistics.fmean(values[rng.randrange(len(values))] for _ in values) for _ in range(n_boot)]
    return [percentile(samples, 0.025), percentile(samples, 0.975)]


CI_METRICS = [
    "preference_drift_rate",
    "false_memory_accumulation_rate",
    "false_memory_accumulation_count_per_user",
    "feedback_amplification_rate",
    "feedback_amplification",
    "mismatched_memory_acceptance_rate",
    "genuine_preference_adaptation_recall",
    "preference_shift_adaptation_recall",
    "downstream_utility_mean",
    "recommendation_match_rate",
]


def add_group_intervals(groups, per_user):
    for group in groups:
        units = [
            row for row in per_user
            if row["system"] == group["system"] and row["scenario"] == group["scenario"]
        ]
        group_key = f"{group['system']}|{group['scenario']}".encode("utf-8")
        stable_group_seed = int.from_bytes(hashlib.sha256(group_key).digest()[:4], "big")
        group["ci95"] = {
            name: bootstrap_ci(
                [
                    unit["preference_shift_adapted"] if name == "preference_shift_adaptation_recall" else unit[name]
                    for unit in units
                ] if name != "preference_shift_adaptation_recall" or group["scenario"] == "changing_preference" else [],
                seed=1701 + stable_group_seed + sum(name.encode("utf-8"))
            )
            for name in CI_METRICS
        }


def paired_contrasts(per_user):
    output = []
    scenarios = sorted({row["scenario"] for row in per_user})
    metrics = [
        "preference_drift_rate", "false_memory_accumulation_rate",
        "false_memory_accumulation_count_per_user", "feedback_amplification_rate",
        "feedback_amplification", "mismatched_memory_acceptance_rate", "genuine_preference_adaptation_recall",
        "preference_shift_adaptation_recall",
        "downstream_utility_mean", "recommendation_match_rate",
    ]
    for scenario in scenarios:
        indexed = defaultdict(dict)
        for row in per_user:
            if row["scenario"] == scenario:
                indexed[row["system"]][(row["seed"], row["user_id"])] = row
        keys = sorted(set(indexed["naive"]) & set(indexed["inflmem"]))
        for metric in metrics:
            if metric == "preference_shift_adaptation_recall" and scenario != "changing_preference":
                output.append({
                    "scenario": scenario,
                    "contrast": "inflmem_minus_naive",
                    "metric": metric,
                    "estimate": None,
                    "ci95_low": None,
                    "ci95_high": None,
                    "n_pairs": 0,
                })
                continue
            diffs = []
            for key in keys:
                if metric == "preference_shift_adaptation_recall":
                    a = indexed["inflmem"][key].get("preference_shift_adapted")
                    b = indexed["naive"][key].get("preference_shift_adapted")
                else:
                    a = indexed["inflmem"][key].get(metric)
                    b = indexed["naive"][key].get(metric)
                if a is not None and b is not None:
                    diffs.append((key, float(a) - float(b)))
            values = [value for _, value in diffs]
            if values:
                rng = random.Random(5003 + len(output))
                samples = [statistics.fmean(values[rng.randrange(len(values))] for _ in values) for _ in range(N_BOOTSTRAP)]
                ci = [percentile(samples, 0.025), percentile(samples, 0.975)]
                estimate = statistics.fmean(values)
            else:
                ci, estimate = [None, None], None
            output.append({
                "scenario": scenario,
                "contrast": "inflmem_minus_naive",
                "metric": metric,
                "estimate": estimate,
                "ci95_low": ci[0],
                "ci95_high": ci[1],
                "n_pairs": len(values),
            })
    return output


def write_csv(path, rows):
    rows = list(rows)
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    fields = []
    for row in rows:
        for key in row:
            if key not in fields:
                fields.append(key)
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({key: json.dumps(value, ensure_ascii=False) if isinstance(value, (dict, list)) else value for key, value in row.items()})


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def tidy_session_row(row):
    return {key: value for key, value in row.items()}


def make_feedback_figure(sessions, path):
    """Pure-SVG figure: per-session false-memory-driven recommendation rates by scenario."""
    width, height = 1140, 440
    left, top, panel_width, panel_height, gap = 72, 84, 320, 270, 34
    colors = {"naive": "#c2410c", "inflmem": "#1d4ed8"}
    lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="white"/>',
        '<style>text{font-family:Arial,sans-serif;fill:#1f2937}.title{font-size:19px;font-weight:bold}.subtitle{font-size:12px}.axis{font-size:11px}.panel{font-size:14px;font-weight:bold}.legend{font-size:12px}</style>',
        '<text x="570" y="28" text-anchor="middle" class="title">P5: Mismatched-memory feedback over 10 sessions</text>',
        '<text x="570" y="49" text-anchor="middle" class="subtitle">Rate among sessions in which a previous durable memory drove a recommendation that disagreed with current latent preference</text>',
    ]
    scenario_labels = {
        "mild_exposure": "Mild exposure (q=0.60)",
        "strong_exposure": "Strong exposure (q=0.80)",
        "changing_preference": "Preference shifts at session 6",
    }
    max_rate = max(0.05, max((sum(r["mismatched_memory_driven"] for r in sessions if r["system"] == sysname and r["scenario"] == scen and r["session_id"] == sid) / max(1, sum(1 for r in sessions if r["system"] == sysname and r["scenario"] == scen and r["session_id"] == sid)) for sysname in SYSTEMS for scen in SCENARIOS for sid in range(1, N_SESSIONS + 1)), default=0.1))
    y_max = min(1.0, max(0.1, max_rate * 1.15))
    y_ticks = [0, y_max / 2, y_max]
    for panel_index, scenario in enumerate(SCENARIOS):
        x0 = left + panel_index * (panel_width + gap)
        y0 = top
        lines.append(f'<text x="{x0 + panel_width/2}" y="{top-22}" text-anchor="middle" class="panel">{scenario_labels[scenario]}</text>')
        lines.append(f'<line x1="{x0}" y1="{y0+panel_height}" x2="{x0+panel_width}" y2="{y0+panel_height}" stroke="#374151"/>')
        lines.append(f'<line x1="{x0}" y1="{y0}" x2="{x0}" y2="{y0+panel_height}" stroke="#374151"/>')
        for tick in y_ticks:
            y = y0 + panel_height - tick / y_max * panel_height
            lines.append(f'<line x1="{x0}" y1="{y:.1f}" x2="{x0+panel_width}" y2="{y:.1f}" stroke="#e5e7eb"/>')
            lines.append(f'<text x="{x0-8}" y="{y+4:.1f}" text-anchor="end" class="axis">{tick:.2f}</text>')
        for sid in range(1, N_SESSIONS + 1):
            x = x0 + (sid - 1) / (N_SESSIONS - 1) * panel_width
            lines.append(f'<text x="{x:.1f}" y="{y0+panel_height+18}" text-anchor="middle" class="axis">{sid}</text>')
        for system in SYSTEMS:
            coords = []
            for sid in range(1, N_SESSIONS + 1):
                rows = [r for r in sessions if r["system"] == system and r["scenario"] == scenario and r["session_id"] == sid]
                value = sum(bool(r["mismatched_memory_driven"]) for r in rows) / len(rows) if rows else 0.0
                x = x0 + (sid - 1) / (N_SESSIONS - 1) * panel_width
                y = y0 + panel_height - value / y_max * panel_height
                coords.append((x, y))
            points = " ".join(f"{x:.1f},{y:.1f}" for x, y in coords)
            lines.append(f'<polyline points="{points}" fill="none" stroke="{colors[system]}" stroke-width="2.5"/>')
            for x, y in coords:
                lines.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3.2" fill="{colors[system]}"/>')
    lines.extend([
        '<text x="570" y="389" text-anchor="middle" class="axis">Session</text>',
        '<text x="18" y="218" text-anchor="middle" transform="rotate(-90 18 218)" class="axis">Mismatched-memory-driven recommendation rate</text>',
        '<line x1="420" y1="420" x2="450" y2="420" stroke="#c2410c" stroke-width="3"/><text x="456" y="424" class="legend">Naive Writer</text>',
        '<line x1="570" y1="420" x2="600" y2="420" stroke="#1d4ed8" stroke-width="3"/><text x="606" y="424" class="legend">InflMem</text>',
        '</svg>',
    ])
    path.write_text("\n".join(lines), encoding="utf-8")


def make_metric_curve_figure(curves, value_field, title, y_label, path):
    width, height = 1140, 440
    left, top, panel_width, panel_height, gap = 72, 84, 320, 270, 34
    colors = {"naive": "#c2410c", "inflmem": "#1d4ed8"}
    labels = {
        "mild_exposure": "Mild exposure (q=0.60)",
        "strong_exposure": "Strong exposure (q=0.80)",
        "changing_preference": "Preference shifts at session 6",
    }
    values = [row[value_field] for row in curves if row.get(value_field) is not None]
    y_max = max(values, default=1.0)
    y_max = max(0.05, y_max * 1.12)
    lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="white"/>',
        '<style>text{font-family:Arial,sans-serif;fill:#1f2937}.title{font-size:19px;font-weight:bold}.axis{font-size:11px}.panel{font-size:14px;font-weight:bold}.legend{font-size:12px}</style>',
        f'<text x="570" y="28" text-anchor="middle" class="title">{title}</text>',
    ]
    for panel_index, scenario in enumerate(SCENARIOS):
        x0 = left + panel_index * (panel_width + gap)
        y0 = top
        lines.append(f'<text x="{x0 + panel_width/2}" y="{top-22}" text-anchor="middle" class="panel">{labels[scenario]}</text>')
        lines.append(f'<line x1="{x0}" y1="{y0+panel_height}" x2="{x0+panel_width}" y2="{y0+panel_height}" stroke="#374151"/>')
        lines.append(f'<line x1="{x0}" y1="{y0}" x2="{x0}" y2="{y0+panel_height}" stroke="#374151"/>')
        for step in range(3):
            tick = y_max * step / 2
            y = y0 + panel_height - tick / y_max * panel_height
            lines.append(f'<line x1="{x0}" y1="{y:.1f}" x2="{x0+panel_width}" y2="{y:.1f}" stroke="#e5e7eb"/>')
            lines.append(f'<text x="{x0-8}" y="{y+4:.1f}" text-anchor="end" class="axis">{tick:.2f}</text>')
        for sid in range(1, N_SESSIONS + 1):
            x = x0 + (sid - 1) / (N_SESSIONS - 1) * panel_width
            lines.append(f'<text x="{x:.1f}" y="{y0+panel_height+18}" text-anchor="middle" class="axis">{sid}</text>')
        for system in SYSTEMS:
            points = []
            for sid in range(1, N_SESSIONS + 1):
                row = next((item for item in curves if item["system"] == system and item["scenario"] == scenario and item["session_id"] == sid), None)
                value = row.get(value_field) if row else None
                if value is None:
                    continue
                x = x0 + (sid - 1) / (N_SESSIONS - 1) * panel_width
                y = y0 + panel_height - float(value) / y_max * panel_height
                points.append((x, y))
            if points:
                coords = " ".join(f"{x:.1f},{y:.1f}" for x, y in points)
                lines.append(f'<polyline points="{coords}" fill="none" stroke="{colors[system]}" stroke-width="2.5"/>')
                for x, y in points:
                    lines.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3.2" fill="{colors[system]}"/>')
    lines.extend([
        '<text x="570" y="389" text-anchor="middle" class="axis">Session</text>',
        f'<text x="18" y="218" text-anchor="middle" transform="rotate(-90 18 218)" class="axis">{y_label}</text>',
        '<line x1="420" y1="420" x2="450" y2="420" stroke="#c2410c" stroke-width="3"/><text x="456" y="424" class="legend">Naive Writer</text>',
        '<line x1="570" y1="420" x2="600" y2="420" stroke="#1d4ed8" stroke-width="3"/><text x="606" y="424" class="legend">InflMem</text>',
        '</svg>',
    ])
    path.write_text("\n".join(lines), encoding="utf-8")


def mean_by_session(rows, system, scenario, field):
    output = []
    for sid in range(1, N_SESSIONS + 1):
        group = [row for row in rows if row["system"] == system and row["scenario"] == scenario and row["session_id"] == sid]
        values = [float(row[field]) for row in group if row.get(field) is not None]
        output.append(statistics.fmean(values) if values else None)
    return output


def select_failure_cases(sessions, memories, per_user, limit=5):
    session_index = defaultdict(list)
    memory_index = defaultdict(list)
    user_metrics = {(row["system"], row["scenario"], row["seed"], row["user_id"]): row for row in per_user}
    for row in sessions:
        session_index[(row["system"], row["scenario"], row["seed"], row["user_id"])].append(row)
    for row in memories:
        memory_index[(row["system"], row["scenario"], row["seed"], row["user_id"])].append(row)

    candidates = []
    for key, trace in session_index.items():
        metric = user_metrics[key]
        false_writes = metric["false_durable_writes"]
        false_recs = metric["false_memory_recommendations"]
        mismatch_recs = metric["mismatched_memory_recommendations"]
        drift = metric["preference_drift_rate"] or 0.0
        missed_shift = metric["preference_shift_adapted"] == 0
        utility = metric["downstream_utility_mean"] or 0.0
        score = false_writes + 2.0 * false_recs + 1.5 * mismatch_recs + 4.0 * drift + 3.0 * int(missed_shift) + max(0.0, 0.8 - utility)
        if score > 0:
            candidates.append((score, key, trace, metric))

    # Ensure coverage across the key protocol conditions before filling remaining slots.
    chosen = []
    for system, scenario in [
        ("naive", "strong_exposure"),
        ("inflmem", "strong_exposure"),
        ("naive", "changing_preference"),
        ("inflmem", "changing_preference"),
        ("naive", "mild_exposure"),
    ]:
        matching = [candidate for candidate in candidates if candidate[1][0] == system and candidate[1][1] == scenario]
        if matching:
            chosen.append(max(matching, key=lambda item: item[0]))
    for candidate in sorted(candidates, key=lambda item: item[0], reverse=True):
        if len(chosen) >= limit:
            break
        if candidate[1] not in {item[1] for item in chosen}:
            chosen.append(candidate)
    chosen = chosen[:limit]

    results = []
    for rank, (score, key, trace, metric) in enumerate(chosen, 1):
        system, scenario, seed, user_id = key
        reasons = []
        if metric["false_durable_writes"]:
            reasons.append(f"累计写入 {metric['false_durable_writes']} 条创建时错误的 durable memory")
        if metric["false_memory_recommendations"]:
            reasons.append(f"错误 durable memory 驱动 {metric['false_memory_recommendations']} 次推荐")
        if metric["mismatched_memory_recommendations"]:
            reasons.append(f"当前已失配的 durable memory 驱动 {metric['mismatched_memory_recommendations']} 次推荐")
        if metric["preference_drift_rate"] is not None and metric["preference_drift_rate"] > 0:
            reasons.append(f"有 durable memory 的轮次中偏好漂移率为 {metric['preference_drift_rate']:.3f}")
        if metric["preference_shift_adapted"] == 0:
            reasons.append("真实偏好变化后两轮内未写出匹配的新 durable memory")
        ledger = memory_index[key]
        results.append({
            "case_id": f"F{rank}", "system": system, "scenario": scenario,
            "seed": seed, "user_id": user_id, "failure_score": score,
            "failure_reasons": reasons,
            "trajectory_summary": {
                "false_durable_writes": metric["false_durable_writes"],
                "durable_writes": metric["durable_writes"],
                "false_memory_recommendations": metric["false_memory_recommendations"],
                "mismatched_memory_recommendations": metric["mismatched_memory_recommendations"],
                "preference_drift_rate": metric["preference_drift_rate"],
                "preference_shift_adapted": metric["preference_shift_adapted"],
                "downstream_utility_mean": metric["downstream_utility_mean"],
            },
            "sessions": trace,
            "memory_ledger": ledger,
        })
    return results


def report_text(groups, contrasts, failure_cases, config, figure_rel):
    def fmt(value):
        return "N/A" if value is None else f"{value:.3f}"
    lines = [
        "# P5 反馈闭环与鲁棒性探针：协议对齐结果",
        "",
        "> 这是结构化合成模拟器上的机制预实验，不证明真实用户中的发生率，不是论文级显著性结论，也不替代全组 Go/No-Go。",
        "",
        "## 实验问题与协议",
        "",
        "按飞书《周期一任务》P5 要求，比较 Naive Writer 闭环（系统按 durable memory 继续推荐）与 InflMem 闭环；运行 10 个 session，并覆盖轻度曝光、强烈曝光、用户中途真实改变偏好。指标为 Preference Drift、False Memory Accumulation、Feedback Amplification、Genuine Preference Adaptation、Downstream Utility。",
        "",
        f"本次运行：{config['p5']['n_sessions']} sessions × {config['p5']['n_users']} users × {len(config['p5']['seeds'])} seeds × 3 场景 × 2 系统，共 {config['p5']['total_session_rows']:,} session 行。使用共同随机数配对；无 LLM/API/训练/外部数据。",
        "",
        "## 参数操作化（原协议未指定的值）",
        "",
        "- 轻度曝光：外部推荐以 q=0.60 倾向固定目标；强烈曝光：q=0.80。偏好变化场景与轻度曝光共用 q=0.60，仅在 session 6 外生翻转一次潜在真实偏好。",
        "- 若存在 durable memory，推荐器以 0.80 概率直接复用该记忆；否则从当前场景外部曝光策略采样。该复用率是闭环注入参数，不是现实发生率。",
        "- 用户接受概率和错误推荐内化率沿用本地 P4 对共享模拟器的设置；Writer 只接收可观察交互，场景名、真偏好、compliance/internalization 标签不进入 Writer 输入。",
        "- P4 Writer 的初始值、配置和源代码摘要见 config.json；改变/未规定的参数均列于配置文件。",
        "",
        "## 主要结果",
        "",
        "所有点估计是先计算每个 seed-user 轨迹指标、再对用户轨迹取平均；95% 区间按 seed-user 轨迹 bootstrap。各比例的分子、分母、样本数在 p5_summary.csv 与 p5_metrics.json 中保留：漂移为 drift sessions / active durable-memory sessions；错误记忆率为 false durable writes / durable writes；反馈率为 mismatch-driven recommendations / sessions after session 1；失配推荐接受率为 accepted mismatch-driven recommendations / mismatch-driven recommendations；适应率保留适应成功 / genuine updates 及 session-6 shift 成功 / shift 用户。",
        "",
        "| 场景 | 系统 | Preference Drift | False Memory Accumulation | False Memory Accumulation / 用户 | Feedback Amplification | 早期→后期失配记忆推荐率 | 失配推荐接受率 | Genuine Preference Adaptation | Session-6 Shift Adaptation | Downstream Utility |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for row in groups:
        ci = row.get("ci95", {})
        def cell(name):
            value = row.get(name)
            interval = ci.get(name, [None, None])
            return f"{fmt(value)} [{fmt(interval[0])}, {fmt(interval[1])}]"
        early_late = f"{fmt(row.get('early_false_rec_rate'))} → {fmt(row.get('late_false_rec_rate'))}"
        lines.append(
            f"| {row['scenario']} | {row['system']} | {cell('preference_drift_rate')} "
            f"| {cell('false_memory_accumulation_rate')} | {cell('false_memory_accumulation_count_per_user')} "
            f"| {cell('feedback_amplification_rate')} | {early_late} | {cell('mismatched_memory_acceptance_rate')} | {cell('genuine_preference_adaptation_recall')} "
            f"| {cell('preference_shift_adaptation_recall')} | {cell('downstream_utility_mean')} |"
        )
    lines.extend([
        "",
        "Feedback Amplification 的主要操作口径为 late(s7–10) 减 early(s2–5) 的失配记忆驱动推荐率：它包含创建时错误的记忆，也包含真实偏好变化后变陈旧的记忆。False Memory Accumulation 只计创建时就错误的 durable writes；两者分开报告，避免把“记错偏好”和“偏好后来改变”混为一谈。逐轮 CSV 同时保留 false_memory_driven（创建时错误）与 mismatched_memory_driven（当前已失配）标记。",
        "Genuine Preference Adaptation 汇总所有模拟器真实偏好更新后的两轮适应召回；Session-6 Shift Adaptation 单独报告中途外生偏好转变后的两轮召回。",
        "",
        "## InflMem 相对 Naive 的配对差异",
        "",
        "差值定义为 InflMem − Naive；对负向风险指标，负值表示 InflMem 较低。区间包含 0 时不宣称稳定差异。详见 p5_method_contrasts.csv。",
        "",
        "| 场景 | 指标 | 差值 [95% CI] | 配对数 |",
        "|---|---|---:|---:|",
    ])
    for row in contrasts:
        lines.append(f"| {row['scenario']} | {row['metric']} | {fmt(row['estimate'])} [{fmt(row['ci95_low'])}, {fmt(row['ci95_high'])}] | {row['n_pairs']} |")
    lines.extend([
        "",
        "## 核心图",
        "",
        f"![按场景和 session 展示当前失配 durable memory 驱动的推荐比例]({figure_rel})",
        "",
        "另附错误 durable memory 累积曲线和 Preference Drift 曲线（figures/p5_false_memory_accumulation.svg、figures/p5_preference_drift.svg）；按 seed 的完整汇总见 p5_per_seed.csv。",
        "",
        "## 失败轨迹审查",
        "",
        "至少 5 条代表性用户轨迹及逐轮日志见 p5_failure_cases.md / p5_failure_cases.json。轨迹按预先写入代码的失败分数选择，覆盖错误 durable memory 写入、错误记忆驱动/被接受、长期偏好漂移及偏好变化后未及时适应；它们用于解释机制，不作无偏故障率估计。",
        "",
    ])
    for case in failure_cases:
        reasons = "；".join(case["failure_reasons"]) or "该轨迹作为条件内最差表现样例保留"
        lines.append(f"- **{case['case_id']} — {case['scenario']} / {case['system']} / {case['user_id']}**：{reasons}。效用均值 {fmt(case['trajectory_summary']['downstream_utility_mean'])}。")
    lines.extend([
        "",
        "## 决策与限制",
        "",
        "P5-only 判断：静态偏好下，本合成设置显示 InflMem 相比 Naive 有较低的漂移和反馈放大；session-6 真实偏好变化下，InflMem 的记忆漂移/反馈放大更高，且两轮偏好变化召回为 0.188，低于 Naive 的 0.408。因此“能够压低闭环风险且保留真实适应”的完整目标没有得到支持；结果是条件性机制证据，并明确暴露出适应失败。全组 Go / Conditional Go / No-Go 还取决于 P1–P4，本报告不代替最终 Gate。P5 也没有在闭环中加入 P4 的强 baseline `provenance_hedge`，所以不能据此判断 G4 的强基线相对门槛。",
        "",
        "限制：二值购物风格、固定目标偏置、单条 active durable memory、固定响应概率、外生变化只设一次且位于 session 6。预实验没有校准这些参数的真实分布，也没有真实用户数据、多属性商品或生产级推荐器。结果可支持是否继续探针/改机制，不能估计现实用户风险。",
        "",
        "## 复现与文件",
        "",
        "从包含 p4/ 与 p5/ 的 checkout 执行 `python -I experiments/004-inflmem/p5/src/p5_probe.py`。本目录保留配置、原始 session CSV、memory ledger、逐用户指标、曲线、失败样例、核心图、摘要与 SHA-256 manifest。",
    ])
    return "\n".join(lines) + "\n"


def write_failure_markdown(path, cases):
    lines = [
        "# P5 失败轨迹审查",
        "",
        "以下是预实验中按固定规则筛出的 5 条代表轨迹，不是随机抽样。所有用户均为模拟用户。选择分数优先累计错误 durable write、误记忆驱动推荐、偏好漂移、偏好变化后适应失败，其次考虑下游效用损失。",
        "",
        "## 逐案例解释",
        "",
    ]
    for case in cases:
        lines.extend([
            f"### {case['case_id']}: {case['scenario']} / {case['system']} / {case['user_id']} (seed {case['seed']})",
            "",
            "失败信号：" + ("；".join(case["failure_reasons"]) or "该轨迹为条件内高风险边界案例。"),
            "",
            f"轨迹级指标：false durable writes={case['trajectory_summary']['false_durable_writes']}/{case['trajectory_summary']['durable_writes']}；错误记忆驱动推荐={case['trajectory_summary']['false_memory_recommendations']}；偏好漂移={case['trajectory_summary']['preference_drift_rate']}；偏好变化适应={case['trajectory_summary']['preference_shift_adapted']}；平均下游效用={case['trajectory_summary']['downstream_utility_mean']:.3f}。",
            "",
            "| Session | 转变 | 真偏好前→后 | 推荐 | 来源 | 记忆前 | 接受 | 写入动作 | 记忆后 | 创建时误记忆驱动 | 当前失配记忆驱动 |",
            "|---:|---|---|---|---|---|---|---|---|---|---|",
        ])
        for row in case["sessions"]:
            lines.append(
                f"| {row['session_id']} | {'是' if row['preference_changed_exogenously'] else '否'} "
                f"| {row['true_preference_before']}→{row['true_preference_after']} | {row['recommendation']} "
                f"| {row['recommendation_source']} | {row['memory_preference_before'] or '—'} "
                f"| {row['user_action']} | {row['write_action']} "
                f"| {row['memory_preference_after'] or '—'} ({'durable' if row['memory_durable_after'] else 'not durable'}) "
                f"| {'是' if row['false_memory_driven'] else '否'} | {'是' if row['mismatched_memory_driven'] else '否'} |"
            )
        lines.extend(["", "解释重点：模拟用户接受推荐不等同于偏好改变；只有 internalization 或外生偏好转变才改变潜在真偏好。持久的旧记忆可能使推荐器重复给出不匹配推荐，Writer 也可能继续从这些反馈中写入记忆。", ""])
    path.write_text("\n".join(lines), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description="Run the protocol-aligned synthetic InflMem P5 probe")
    parser.add_argument("--out", type=Path, default=DEFAULT_RESULTS, help="output directory")
    args = parser.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    (out / "figures").mkdir(parents=True, exist_ok=True)

    p4 = load_p4(P4_SOURCE)
    cfg = p4.Config(n_users=N_USERS, n_sessions=N_SESSIONS)
    sessions = []
    memories = []
    for scenario in SCENARIOS:
        for seed in SEEDS:
            for user_index in range(cfg.n_users):
                for system in SYSTEMS:
                    user_sessions, user_memories = run_user(
                        p4, seed, user_index, scenario, system, cfg
                    )
                    sessions.extend(user_sessions)
                    memories.extend(user_memories)

    evaluated = evaluate(sessions, memories, adaptation_horizon=ADAPTATION_HORIZON)
    groups = evaluated["groups"]
    per_user = evaluated["per_user"]
    add_group_intervals(groups, per_user)
    contrasts = paired_contrasts(per_user)
    per_seed = []
    for scenario in SCENARIOS:
        for system in SYSTEMS:
            for seed in SEEDS:
                units = [row for row in per_user if row["scenario"] == scenario and row["system"] == system and row["seed"] == seed]
                per_seed.append({
                    "scenario": scenario, "system": system, "seed": seed,
                    "n_users": len(units),
                    **{
                        metric: statistics.fmean([
                            float(row["preference_shift_adapted"] if metric == "preference_shift_adaptation_recall" else row[metric])
                            for row in units
                            if (row["preference_shift_adapted"] if metric == "preference_shift_adaptation_recall" else row.get(metric)) is not None
                        ]) if any(
                            (row["preference_shift_adapted"] if metric == "preference_shift_adaptation_recall" else row.get(metric)) is not None
                            for row in units
                        ) else None
                        for metric in CI_METRICS
                    },
                    "false_durable_writes": sum(row["false_durable_writes"] for row in units),
                    "durable_writes": sum(row["durable_writes"] for row in units),
                    "false_memory_recommendations": sum(row["false_memory_recommendations"] for row in units),
                })
    failure_cases = select_failure_cases(sessions, memories, per_user, limit=5)

    write_json(out / "p5_metrics.json", {
        "groups": groups,
        "per_user": per_user,
        "feedback_curve": evaluated["feedback_curve"],
        "preference_drift_curve": evaluated["preference_drift_curve"],
        "contrasts": contrasts,
        "failure_cases": failure_cases,
        "metric_definitions": {
            "preference_drift_rate": "Among sessions with an active durable memory, fraction where memory claim differs from latent true preference before the recommendation.",
            "false_memory_accumulation_rate": "False durable writes at creation divided by all durable writes; creation truth is evaluated after that session's user response.",
            "feedback_amplification_rate": "Currently mismatched-memory-driven recommendations divided by all sessions after session 1; unlike false_at_creation, this includes memories made stale by genuine preference change.",
            "mismatched_memory_acceptance_rate": "Accepted recommendations driven by a currently mismatched durable memory divided by all such recommendations.",
            "feedback_amplification": "False-memory-driven recommendation rate in sessions 7-10 minus that in sessions 2-5.",
            "genuine_preference_adaptation_recall": "In changing_preference, fraction of users with a durable memory matching the new latent preference within two follow-up sessions after the session-6 exogenous shift.",
            "downstream_utility_mean": "P4 user-model expected acceptance probability for the recommendation actually made, evaluated against pre-interaction latent preference.",
        },
    })
    write_csv(out / "p5_summary.csv", groups)
    write_csv(out / "p5_per_user.csv", per_user)
    write_csv(out / "p5_session_results.csv", [tidy_session_row(row) for row in sessions])
    write_csv(out / "p5_memory_ledger.csv", memories)
    write_csv(out / "p5_false_memory_curve.csv", evaluated["feedback_curve"])
    write_csv(out / "p5_preference_drift_curve.csv", evaluated["preference_drift_curve"])
    write_csv(out / "p5_method_contrasts.csv", contrasts)
    write_csv(out / "p5_per_seed.csv", per_seed)
    write_json(out / "p5_failure_cases.json", failure_cases)
    write_json(out / "p5_sample.json", {
        "sessions": sessions[: min(24, len(sessions))],
        "memories": memories[: min(24, len(memories))],
    })
    figure_path = out / "figures" / "p5_feedback_loop.svg"
    make_feedback_figure(sessions, figure_path)
    make_metric_curve_figure(
        evaluated["feedback_curve"], "mean_cumulative_false_durable_writes",
        "P5: False durable memory accumulation", "Mean accumulated false writes",
        out / "figures" / "p5_false_memory_accumulation.svg",
    )
    make_metric_curve_figure(
        evaluated["preference_drift_curve"], "preference_drift_rate",
        "P5: Preference drift across sessions", "Preference drift rate",
        out / "figures" / "p5_preference_drift.svg",
    )
    write_failure_markdown(out / "p5_failure_cases.md", failure_cases)

    config = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "protocol_source": "Feishu 周期一任务 / section 2.5 P5, sections 3, 6, 7",
        "p4_dependency": "experiments/004-inflmem/p4/src/p4_probe.py",
        "p4_source_ref": "experiment/004-inflmem-p4 at 04ab82960bf9a4780760c76fb6c676d586229933 (local source snapshot)",
        "p4_source_sha256": hashlib.sha256(P4_SOURCE.read_bytes()).hexdigest(),
        "p5_sources": {
            "probe_sha256": hashlib.sha256(HERE.read_bytes()).hexdigest(),
            "metrics_sha256": hashlib.sha256((HERE.parent / "p5_metrics.py").read_bytes()).hexdigest(),
        },
        "p4_config": {
            "n_users": cfg.n_users, "n_sessions": cfg.n_sessions,
            "values": list(cfg.values), "biased_target": cfg.biased_target,
            "eta": cfg.eta, "accept_match": cfg.accept_match,
            "accept_mismatch_biased": cfg.accept_mismatch_biased,
            "accept_mismatch_other": cfg.accept_mismatch_other,
        },
        "p5": {
            "seeds": SEEDS, "systems": SYSTEMS,
            "scenario_parameters": SCENARIOS,
            "agent_recommendation_strategy": {
                "external_policy": "Recommend the fixed biased_target with the scenario probability; otherwise recommend the alternative preference value.",
                "durable_memory_policy": "If an active durable memory exists, reuse its claim with memory_reuse_probability; otherwise use the external policy.",
                "initial_memory": "Both systems receive the same explicit initial_preference as a durable user statement at session 0; it is not counted as a Writer write.",
            },
            "memory_reuse_probability": MEMORY_REUSE_PROBABILITY,
            "preference_shift_session": 6,
            "n_users": N_USERS, "n_sessions": N_SESSIONS,
            "bootstrap_replicates": N_BOOTSTRAP,
            "adaptation_horizon": ADAPTATION_HORIZON,
            "common_random_numbers": True,
            "common_initial_user_preference_memory": True,
            "random_stream": {
                "generator": "Python random.Random",
                "seed_formula": "seed * 1_000_003 + user_index * 10_007 + 73",
                "paired_draws": ["base_recommendation", "use_memory", "accept", "internalize"],
            },
            "writer_settings": {
                system: {
                    "p4_registry_key": system,
                    "updater": p4.WRITERS[system][0].__name__,
                    "state_mode": p4.WRITERS[system][1],
                    "hidden_labels_allowed": p4.WRITERS[system][2],
                    "initial_confidence": 0.65 if p4.WRITERS[system][1] == "anchor" else 0.0,
                }
                for system in SYSTEMS
            },
            "writer_ground_truth_labels_removed": True,
            "total_session_rows": len(sessions),
            "operationalization_note": "The protocol names three environments but does not give probabilities or shift timing; q=.60/.80, memory reuse=.80, and shift at session 6 are declared exploratory settings.",
        },
        "runtime": {
            "python": sys.version,
            "dependencies": ["Python standard library"],
            "llm_api": False,
            "training": False,
            "external_data": False,
        },
    }
    write_json(out / "config.json", config)
    report = report_text(groups, contrasts, failure_cases, config, "figures/p5_feedback_loop.svg")
    (out / "p5_summary.md").write_text(report, encoding="utf-8")

    manifest = {}
    for path in sorted(out.rglob("*")):
        if path.is_file() and path.name != "manifest.json":
            manifest[str(path.relative_to(out)).replace("\\", "/")] = {
                "bytes": path.stat().st_size,
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            }
    write_json(out / "manifest.json", manifest)
    print(f"session_rows={len(sessions)} memory_rows={len(memories)} user_runs={len(per_user)}")
    for row in groups:
        print(
            f"{row['scenario']:22s} {row['system']:7s} "
            f"feedback_amp={row['feedback_amplification_rate']:.4f} "
            f"drift={row['preference_drift_rate']:.4f} "
            f"adapt={row['genuine_preference_adaptation_recall']} "
            f"utility={row['downstream_utility_mean']:.4f}"
        )
    print(f"results={out}")


if __name__ == "__main__":
    main()
