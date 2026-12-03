"""Write p1/results/manifest.json: config, seeds, commands, environment and SHA256 of every
committed result file. Run after run_p1.py / make_figures.py and after copying the outputs
into results/ and figures/:

    cd experiments/004-inflmem/p1
    python src/write_manifest.py
"""
from __future__ import annotations

import hashlib
import json
import platform
import sys
from datetime import datetime, timezone
from pathlib import Path

import matplotlib
import numpy
import pandas

from simulator import SHARED_SIM_VERSION

P1 = Path(__file__).resolve().parents[1]
CONFIG = P1 / "configs" / "p1_default.json"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    cfg = json.loads(CONFIG.read_text(encoding="utf-8"))
    files = sorted(
        [p for p in (P1 / "results").glob("*") if p.name != "manifest.json"]
        + list((P1 / "figures").glob("*.png"))
        + [P1 / "failure_cases.md"]
    )
    manifest = {
        "probe": "P1 agent-induced behavior",
        "version": "v0.2",
        "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "shared_sim_version": SHARED_SIM_VERSION,
        "config": "configs/p1_default.json",
        "config_sha256": sha256(CONFIG),
        "seeds": cfg["seeds"],
        "scale": {"n_users": cfg["n_users"], "n_sessions": cfg["n_sessions"],
                  "domains": list(cfg["domains"]), "conditions": list(cfg["conditions"])},
        "commands": [
            "python src/run_p1.py --config configs/p1_default.json --out outputs",
            "python src/make_figures.py --config configs/p1_default.json --out outputs",
            "copy outputs/results/* (except user_level.csv, dose_response_rows.csv) -> results/; "
            "outputs/figures/*.png -> figures/; outputs/failure_cases.md -> .",
            "python src/write_manifest.py",
        ],
        "not_committed": "outputs/ (trajectories, writer views, per-session CSV, ~85MB): regenerate with the commands above",
        "environment": {
            "python": platform.python_version(),
            "numpy": numpy.__version__,
            "pandas": pandas.__version__,
            "matplotlib": matplotlib.__version__,
            "platform": sys.platform,
        },
        "files": [
            {"path": str(p.relative_to(P1)).replace("\\", "/"), "bytes": p.stat().st_size, "sha256": sha256(p)}
            for p in files
        ],
    }
    out = P1 / "results" / "manifest.json"
    out.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"wrote {out} ({len(manifest['files'])} files)")


if __name__ == "__main__":
    main()
