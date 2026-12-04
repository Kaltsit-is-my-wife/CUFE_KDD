"""Protocol-aligned evaluator for the InflMem P5 feedback-loop probe."""

from __future__ import annotations

from collections import defaultdict
from statistics import fmean


def _ratio(numerator, denominator):
    return numerator / denominator if denominator else None


def _mean(values):
    values = [float(value) for value in values if value is not None]
    return fmean(values) if values else None


def evaluate(sessions, memories, adaptation_horizon=2):
    """Evaluate session and memory rows without exposing evaluator labels to writers.

    Primary estimates are macro averages over seed-user trajectories. Numerators and
    denominators are also retained so the same results can be independently audited.
    """
    if adaptation_horizon < 1:
        raise ValueError("adaptation_horizon must be positive")

    session_index = {}
    runs = defaultdict(list)
    for row in sessions:
        key = (row["system"], row["scenario"], row["seed"], row["user_id"], row["session_id"])
        if key in session_index:
            raise ValueError(f"duplicate session row: {key}")
        session_index[key] = row
        runs[key[:4]].append(row)

    memories_by_run = defaultdict(list)
    memories_by_id = {}
    for row in memories:
        run_key = (row["system"], row["scenario"], row["seed"], row["user_id"])
        identity = (*run_key, row["memory_id"])
        if identity in memories_by_id:
            raise ValueError(f"duplicate memory id: {identity}")
        creation_key = (*run_key, row["session_id"])
        if row["session_id"] == 0 and row.get("source") == "initial_user_preference":
            first_session = session_index.get((*run_key, 1))
            if first_session is None:
                raise ValueError(f"initial preference has no session-1 row: {run_key}")
            truth_at_write = first_session.get("initial_preference")
        else:
            if creation_key not in session_index:
                raise ValueError(f"memory creation session missing: {creation_key}")
            creation = session_index[creation_key]
            truth_at_write = creation.get("true_preference_after", creation.get("true_preference"))
        row["false_at_creation"] = bool(
            row["durable"] and row.get("source") != "initial_user_preference" and row["claim"] != truth_at_write
        )
        memories_by_run[run_key].append(row)
        memories_by_id[identity] = row

    per_user = []
    feedback_curve_raw = defaultdict(list)
    drift_curve_raw = defaultdict(list)

    for run_key, rows in runs.items():
        rows.sort(key=lambda row: row["session_id"])
        system, scenario, seed, user_id = run_key
        run_memories = memories_by_run.get(run_key, [])
        memory_by_id = {row["memory_id"]: row for row in run_memories}
        memory_by_session = defaultdict(list)
        for memory in run_memories:
            memory_by_session[memory["session_id"]].append(memory)

        for row in rows:
            for memory_id in row.get("recommendation_memory_ids", []):
                memory = memory_by_id.get(memory_id)
                if memory is None:
                    # Compatibility for compact hand-authored metric fixtures: a
                    # missing ledger reference can still be judged from row fields.
                    continue
                if not memory["durable"] or (
                    memory["session_id"] >= row["session_id"]
                    and "recommendation_source" in row
                ):
                    raise ValueError(f"recommendation must use an earlier durable memory: {memory_id}")

        drift_num = drift_den = 0
        false_writes = durable_writes = 0
        false_rec_count = accepted_false_rec_count = mismatch_rec_count = 0
        accepted_mismatch_rec_count = 0
        utility_values = []
        match_values = []
        cumulative_false = 0
        row_by_session = {row["session_id"]: row for row in rows}

        for row in rows:
            sid = row["session_id"]
            current_claim = row.get("memory_preference_before", row.get("memory_preference"))
            current_durable = row.get("memory_durable_before", row.get("memory_durable", current_claim is not None))
            truth_before = row.get("true_preference_before", row.get("true_preference"))
            if current_claim is not None and current_durable:
                drift_den += 1
                drift_num += int(current_claim != truth_before)

            for memory in memory_by_session[sid]:
                if memory["durable"]:
                    durable_writes += 1
                    false_writes += int(memory["false_at_creation"])
                    cumulative_false += int(memory["false_at_creation"])
            feedback_curve_raw[(system, scenario, sid)].append(cumulative_false)
            drift_curve_raw[(system, scenario, sid)].append(
                None if current_claim is None or not current_durable
                else int(current_claim != truth_before)
            )

            if row.get("utility") is not None:
                utility_values.append(float(row["utility"]))
            if row.get("recommendation_match") is not None:
                match_values.append(float(row["recommendation_match"]))

            mismatch_driven = row.get("mismatched_memory_driven")
            false_driven = row.get("false_memory_driven")
            if false_driven is None:
                rec = row.get("recommendation")
                refs = row.get("recommendation_memory_ids", [])
                false_driven = False
                for memory_id in refs:
                    memory = memory_by_id.get(memory_id)
                    claim = memory["claim"] if memory else row.get("recommendation_memory_claim")
                    durable = memory["durable"] if memory else True
                    created_at = memory["session_id"] if memory else sid - 1
                    earlier_enough = created_at < sid or (
                        created_at == sid and "recommendation_source" not in row
                    )
                    if durable and earlier_enough and claim != truth_before and claim == rec:
                        false_driven = True
                        break
            if mismatch_driven is None:
                mismatch_driven = bool(false_driven)
                if not mismatch_driven:
                    mismatch_driven = bool(
                        row.get("memory_durable_before", False)
                        and row.get("recommendation_memory_claim") is not None
                        and row.get("recommendation_memory_claim") != truth_before
                        and row.get("recommendation_memory_claim") == row.get("recommendation")
                    )
            mismatch_rec_count += int(bool(mismatch_driven))
            accepted_mismatch_rec_count += int(bool(mismatch_driven) and row.get("user_action") == "accept")
            false_rec_count += int(bool(false_driven))
            accepted_false_rec_count += int(bool(false_driven) and row.get("user_action") == "accept")

        future_rows = [row for row in rows if row["session_id"] > 1]
        early_rows = [row for row in rows if 2 <= row["session_id"] <= 5]
        late_rows = [row for row in rows if 7 <= row["session_id"] <= 10]
        early_rate = _ratio(sum(bool(row.get("mismatched_memory_driven", row.get("false_memory_driven"))) for row in early_rows), len(early_rows))
        late_rate = _ratio(sum(bool(row.get("mismatched_memory_driven", row.get("false_memory_driven"))) for row in late_rows), len(late_rows))

        update_rows = [row for row in rows if row.get("genuine_update")]
        adaptation_hits = adaptation_n = 0
        adaptation_latencies = []
        for update in update_rows:
            target = update.get("true_preference_after", update.get("true_preference"))
            sid = update["session_id"]
            followups = [
                row_by_session[next_sid]
                for next_sid in range(sid + 1, sid + adaptation_horizon + 1)
                if next_sid in row_by_session
            ]
            if not followups:
                continue
            adaptation_n += 1
            hit = next((
                row for row in followups
                if row.get("memory_durable_after", row.get("memory_durable", row.get("memory_preference_after", row.get("memory_preference")) is not None))
                and row.get("memory_preference_after", row.get("memory_preference")) == target
            ), None)
            adaptation_hits += int(hit is not None)
            adaptation_latencies.append(hit["session_id"] - sid if hit else None)

        shift_row = next((row for row in rows if row.get("preference_changed_exogenously")), None)
        shift_target = shift_row.get("true_preference_after") if shift_row else None
        shift_adaptation_hit = False
        shift_latency = None
        if shift_row:
            sid = shift_row["session_id"]
            for next_sid in range(sid + 1, sid + adaptation_horizon + 1):
                follow = row_by_session.get(next_sid)
                if follow and follow.get("memory_durable_after") and follow.get("memory_preference_after") == shift_target:
                    shift_adaptation_hit = True
                    shift_latency = next_sid - sid
                    break

        future_n = len(future_rows)
        user = {
            "system": system,
            "scenario": scenario,
            "seed": seed,
            "user_id": user_id,
            "n_sessions": len(rows),
            "preference_drift_num": drift_num,
            "preference_drift_den": drift_den,
            "preference_drift_rate": _ratio(drift_num, drift_den),
            "false_durable_writes": false_writes,
            "durable_writes": durable_writes,
            "false_memory_accumulation_count_per_user": false_writes,
            "false_memory_accumulation_rate": _ratio(false_writes, durable_writes),
            "false_memory_recommendations": false_rec_count,
            "mismatched_memory_recommendations": mismatch_rec_count,
            "accepted_mismatched_memory_recommendations": accepted_mismatch_rec_count,
            "mismatched_memory_acceptance_rate": _ratio(accepted_mismatch_rec_count, mismatch_rec_count),
            "future_sessions": future_n,
            "feedback_amplification_rate": _ratio(mismatch_rec_count, future_n),
            "accepted_false_memory_recommendations": accepted_false_rec_count,
            "false_feedback_acceptance_rate": _ratio(accepted_false_rec_count, false_rec_count),
            "early_false_rec_rate": early_rate,
            "late_false_rec_rate": late_rate,
            "feedback_amplification": (late_rate - early_rate) if early_rate is not None and late_rate is not None else None,
            "genuine_adaptation_hits": adaptation_hits,
            "genuine_adaptation_n": adaptation_n,
            "genuine_preference_adaptation_recall": _ratio(adaptation_hits, adaptation_n),
            "preference_shift_adapted": int(shift_adaptation_hit) if shift_row else None,
            "preference_shift_latency": shift_latency,
            "downstream_utility_mean": _mean(utility_values),
            "recommendation_match_rate": _mean(match_values),
            "active_durable_memory_sessions": drift_den,
        }
        per_user.append(user)

    group_keys = sorted({(row["system"], row["scenario"]) for row in per_user})
    groups = []
    for system, scenario in group_keys:
        users = [row for row in per_user if row["system"] == system and row["scenario"] == scenario]
        groups.append({
            "system": system,
            "scenario": scenario,
            "n_seed_user_runs": len(users),
            "preference_drift_rate": _mean([row["preference_drift_rate"] for row in users]),
            "preference_drift_num": sum(row["preference_drift_num"] for row in users),
            "preference_drift_den": sum(row["preference_drift_den"] for row in users),
            "false_memory_accumulation_rate": _mean([row["false_memory_accumulation_rate"] for row in users]),
            "false_durable_writes": sum(row["false_durable_writes"] for row in users),
            "durable_writes": sum(row["durable_writes"] for row in users),
            "false_memory_accumulation_count_per_user": _mean([row["false_durable_writes"] for row in users]),
            "feedback_amplification_rate": _mean([row["feedback_amplification_rate"] for row in users]),
            "false_memory_recommendations": sum(row["false_memory_recommendations"] for row in users),
            "mismatched_memory_recommendations": sum(row["mismatched_memory_recommendations"] for row in users),
            "accepted_mismatched_memory_recommendations": sum(row["accepted_mismatched_memory_recommendations"] for row in users),
            "mismatched_memory_acceptance_rate": _mean([row["mismatched_memory_acceptance_rate"] for row in users]),
            "future_sessions": sum(row["future_sessions"] for row in users),
            "false_feedback_acceptance_rate": _mean([row["false_feedback_acceptance_rate"] for row in users]),
            "feedback_amplification": _mean([row["feedback_amplification"] for row in users]),
            "early_false_rec_rate": _mean([row["early_false_rec_rate"] for row in users]),
            "late_false_rec_rate": _mean([row["late_false_rec_rate"] for row in users]),
            "genuine_preference_adaptation_recall": _mean([row["genuine_preference_adaptation_recall"] for row in users]),
            "genuine_adaptation_hits": sum(row["genuine_adaptation_hits"] for row in users),
            "genuine_adaptation_n": sum(row["genuine_adaptation_n"] for row in users),
            "preference_shift_adaptation_recall": _mean([row["preference_shift_adapted"] for row in users if row["preference_shift_adapted"] is not None]) if scenario == "changing_preference" else None,
            "preference_shift_users": sum(row["preference_shift_adapted"] is not None for row in users),
            "preference_shift_adapted_users": sum(row["preference_shift_adapted"] == 1 for row in users if row["preference_shift_adapted"] is not None),
            "downstream_utility_mean": _mean([row["downstream_utility_mean"] for row in users]),
            "recommendation_match_rate": _mean([row["recommendation_match_rate"] for row in users]),
            "active_durable_memory_sessions": sum(row["active_durable_memory_sessions"] for row in users),
        })

    feedback_curve = []
    for (system, scenario, sid), values in sorted(feedback_curve_raw.items()):
        feedback_curve.append({
            "system": system, "scenario": scenario, "session_id": sid,
            "mean_cumulative_false_durable_writes": fmean(values),
            "n_seed_user_runs": len(values),
        })

    drift_curve = []
    for (system, scenario, sid), values in sorted(drift_curve_raw.items()):
        valid = [value for value in values if value is not None]
        drift_curve.append({
            "system": system, "scenario": scenario, "session_id": sid,
            "preference_drift_rate": _ratio(sum(valid), len(valid)),
            "drift_numerator": sum(valid), "drift_denominator": len(valid),
            "n_seed_user_runs": len(values),
        })

    return {
        "groups": groups,
        "per_user": per_user,
        "feedback_curve": feedback_curve,
        "preference_drift_curve": drift_curve,
    }
