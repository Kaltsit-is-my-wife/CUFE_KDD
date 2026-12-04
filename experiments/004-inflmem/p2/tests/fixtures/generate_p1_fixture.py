"""Generate a small frozen P1 record fixture for P2 adapter tests.

Run from the repo root:
    python -I experiments/004-inflmem/p2/tests/fixtures/generate_p1_fixture.py

The fixture is synthetic and contains P1 ground-truth fields so the adapter
tests can verify that the writer view strips them.
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[4]
P1_SIMULATOR_PATH = REPO_ROOT / "experiments" / "004-inflmem" / "p1" / "src" / "simulator.py"
P1_CONFIG_PATH = REPO_ROOT / "experiments" / "004-inflmem" / "p1" / "configs" / "p1_default.json"
OUT_PATH = HERE / "p1_sample_records.json"


def load_p1():
    spec = importlib.util.spec_from_file_location("p1_shared_simulator", P1_SIMULATOR_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main() -> None:
    p1 = load_p1()
    cfg = json.loads(P1_CONFIG_PATH.read_text(encoding="utf-8"))
    cfg = dict(cfg)
    cfg["n_users"] = 20
    cfg["n_sessions"] = 10

    domain = "shopping"
    attrs = cfg["domains"][domain]
    K = len(attrs)
    salt = 0
    seed = 0
    records: list[dict] = []

    for condition in ("biased", "no_rec"):
        pop = p1.make_population(cfg, K, seed, salt=salt)
        res = p1.simulate(pop, cfg, condition, seed, salt=salt)
        types, _, _ = p1.trajectory_types(pop, res, cfg)
        records.extend(
            p1.to_records(pop, res, cfg, domain, attrs, condition, seed, types)
        )

    OUT_PATH.write_text(
        json.dumps(records, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"wrote {len(records)} records to {OUT_PATH}")


if __name__ == "__main__":
    main()
