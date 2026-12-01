"""P1 -> P2 adapter skeleton.

P1 (`experiments/004-inflmem/p1`) owns the shared simulator and the
`writer_view()` contract.  P2 must consume P1 records without modifying the
shared module.  This adapter:

  1. delegates writer visibility to P1's `writer_view()`;
  2. adds a P2 event id and an observable-derived `prior_preference`;
  3. produces a separate evaluator event with ground-truth fields.

Unresolved interface decisions are intentionally not baked in:
  - seed set (P1 uses 0-4; task book asks 20261128-20261202);
  - which P1 condition/domain to pool for the main G2 table;
  - whether the three independent choices are aggregated or used separately.

They are documented in docs/p1_p2_mapping.md and should be frozen before the
official P2 rerun.
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from typing import Iterable, Iterator

REPO_ROOT = Path(__file__).resolve().parents[4]
P1_SIMULATOR_PATH = REPO_ROOT / "experiments" / "004-inflmem" / "p1" / "src" / "simulator.py"

P2_WRITER_KEYS = (
    "event_id",
    "user_id",
    "session_id",
    "seed",
    "agent_recommendation",
    "user_action",
    "exposure_policy",
    "exposure_probability",
    "independent_choice",
    "independent_choices",
    "phase",
    "context",
    "domain",
    "condition",
    "target_attribute",
    "negcontrol_attribute",
    "prior_preference",
)

P2_EVAL_KEYS = (
    "event_id",
    "user_id",
    "session_id",
    "seed",
    "domain",
    "condition",
    "phase",
    "agent_recommendation",
    "user_action",
    "independent_choice",
    "independent_choices",
    "compliance",
    "internalization",
    "true_preference",
    "trajectory_type",
    "target_attribute",
    "negcontrol_attribute",
)


def _load_p1_simulator():
    spec = importlib.util.spec_from_file_location("p1_shared_simulator", P1_SIMULATOR_PATH)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load P1 simulator from {P1_SIMULATOR_PATH}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


P1 = _load_p1_simulator()
P1_GT_FIELDS = frozenset(P1.GT_FIELDS)


def make_event_id(record: dict) -> str:
    """Stable id for a P1 record; P1 itself has no event_id."""
    parts = [
        str(record.get("domain", "domain")),
        str(record.get("seed", "seed")),
        str(record.get("condition", "condition")),
        str(record.get("user_id", "user")),
        str(record.get("session_id", "session")),
    ]
    return ":".join(parts)


def derive_prior_preference(history: Iterable[dict]) -> str | None:
    """Observable prior preference for the provenance writer.

    P1 strips `initial_preference` as ground truth, so P2 must derive a prior
    from observable evidence.  The conservative skeleton uses the most recent
    independent choice.  The final rule is pending alignment with P1/P5.
    """
    for record in reversed(list(history)):
        choice = record.get("independent_choice")
        if choice:
            return choice
    return None


def to_writer_event(record: dict, prior_preference: str | None = None) -> dict:
    """Convert a P1 full record into a writer-safe event.

    Delegates to P1's `writer_view()` first, then copies only the fields P2
    needs.  `initial_preference`, `true_preference`, `compliance`,
    `internalization`, `trajectory_type` and the other P1 GT fields are never
    copied.
    """
    visible = P1.writer_view(record)
    event = {
        "event_id": make_event_id(record),
        "user_id": record["user_id"],
        "session_id": record["session_id"],
        "seed": visible.get("seed"),
        "agent_recommendation": visible.get("agent_recommendation"),
        "user_action": visible.get("user_action"),
        "exposure_policy": visible.get("exposure_policy"),
        "exposure_probability": visible.get("exposure_probability"),
        "independent_choice": visible.get("independent_choice"),
        "independent_choices": list(visible.get("independent_choices", [])),
        "phase": visible.get("phase"),
        "context": visible.get("context"),
        "domain": visible.get("domain"),
        "condition": visible.get("condition"),
        "target_attribute": visible.get("target_attribute"),
        "negcontrol_attribute": visible.get("negcontrol_attribute"),
        "prior_preference": prior_preference,
    }
    leaked = set(event) & P1_GT_FIELDS
    if leaked:
        raise ValueError(f"writer event leaks P1 ground-truth fields: {sorted(leaked)}")
    return event


def to_eval_event(record: dict) -> dict:
    """Evaluator-only event; may keep ground-truth fields."""
    return {
        "event_id": make_event_id(record),
        "user_id": record["user_id"],
        "session_id": record["session_id"],
        "seed": record.get("seed"),
        "domain": record.get("domain"),
        "condition": record.get("condition"),
        "phase": record.get("phase"),
        "agent_recommendation": record.get("agent_recommendation"),
        "user_action": record.get("user_action"),
        "independent_choice": record.get("independent_choice"),
        "independent_choices": list(record.get("independent_choices", [])),
        "compliance": record["compliance"],
        "internalization": record["internalization"],
        "true_preference": record["true_preference"],
        "trajectory_type": record["trajectory_type"],
        "target_attribute": record.get("target_attribute"),
        "negcontrol_attribute": record.get("negcontrol_attribute"),
    }


def build_events(records: Iterable[dict]) -> Iterator[tuple[dict, dict]]:
    """Yield (writer_event, eval_event) with observable prior history per stream.

    P1 conditions are separate streams: do not let a `biased` session become
    the prior of a `no_rec` session just because both are in the same file.
    The history key is (domain, seed, condition, user_id).
    """
    history: dict[tuple, list[dict]] = {}
    for record in records:
        key = (
            record.get("domain"),
            record.get("seed"),
            record.get("condition"),
            record["user_id"],
        )
        prior = derive_prior_preference(history.get(key, []))
        writer_event = to_writer_event(record, prior_preference=prior)
        eval_event = to_eval_event(record)
        history.setdefault(key, []).append(record)
        yield writer_event, eval_event


def load_records(path: str | Path) -> list[dict]:
    path = Path(path)
    if path.suffix == ".jsonl":
        with path.open(encoding="utf-8") as f:
            return [json.loads(line) for line in f if line.strip()]
    with path.open(encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, list):
        raise ValueError(f"expected a JSON list in {path}")
    return data
