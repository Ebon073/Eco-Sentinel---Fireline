"""Generate verbatim offline demo JSON bundle for THE BLACKOUT frontend page.

Never fabricates numbers — copies directly from `results/blackout/`.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict

REPO_ROOT = Path(__file__).resolve().parents[1]
RESULTS_DIR = REPO_ROOT / "results" / "blackout"
OUT_PATH = REPO_ROOT / "frontend" / "src" / "data" / "demoBlackout.json"


def main() -> None:
    bundle: Dict[str, Any] = {
        "dataset_type": "synthetic_benchmark_the_blackout",
        "quality": json.loads((RESULTS_DIR / "data_quality_report.json").read_text(encoding="utf-8")),
        "evaluation": json.loads((RESULTS_DIR / "evaluation_cal01.json").read_text(encoding="utf-8")),
        "strict_temporal": json.loads((RESULTS_DIR / "evaluation_cal01_strict_temporal.json").read_text(encoding="utf-8"))
        if (RESULTS_DIR / "evaluation_cal01_strict_temporal.json").exists()
        else None,
        "closed_loop": json.loads((RESULTS_DIR / "closed_loop_cal01.json").read_text(encoding="utf-8"))
        if (RESULTS_DIR / "closed_loop_cal01.json").exists()
        else None,
        "scenarios": {},
    }
    for sc in ("CAL01", "BLIND01", "BLIND02"):
        sc_dir = RESULTS_DIR / "scenarios" / sc
        meta = json.loads((sc_dir / "meta.json").read_text(encoding="utf-8"))
        # Strip any truth from BLIND scenarios (defense in depth)
        if sc != "CAL01":
            meta["has_truth"] = False
        cks: Dict[str, Any] = {}
        for ck in meta["checkpoints"]:
            state = json.loads((sc_dir / f"state_ck{ck}.json").read_text(encoding="utf-8"))
            if sc != "CAL01":
                state.pop("truth", None)
            trust = json.loads((sc_dir / f"trust_ck{ck}.json").read_text(encoding="utf-8"))
            weather = json.loads((sc_dir / f"weather_ck{ck}.json").read_text(encoding="utf-8"))
            plan = json.loads((sc_dir / f"plan_ck{ck}.json").read_text(encoding="utf-8"))
            cks[str(ck)] = {
                "state": state,
                "trust": trust,
                "weather": weather,
                "plan": plan,
            }
        conflicts_path = sc_dir / "conflicts_timeline.json"
        conflicts = json.loads(conflicts_path.read_text(encoding="utf-8")) if conflicts_path.exists() else {"scenario_id": sc, "events": []}
        bundle["scenarios"][sc] = {"meta": meta, "conflicts": conflicts, "checkpoints": cks}

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(bundle, separators=(",", ":")), encoding="utf-8", newline="\n")
    print(f"Wrote {OUT_PATH} ({OUT_PATH.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
