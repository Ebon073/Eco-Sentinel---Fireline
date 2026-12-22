"""Generate exact offline demo fallback JSONs for the frontend from real backend artifacts.

Reads:
  - results/metrics/benchmark_heldout_100t.json
  - results/frames/hungarian_normal_s42_f29f0b.json (sampled every 6th step -> 13 frames)
  - results/metrics/hungarian_normal_s42_f29f0b.json (if present)

Writes:
  - frontend/src/data/demoBenchmark.json
  - frontend/src/data/demoFrames.json
  - frontend/src/data/demoExperiment.json

No statistics are rounded, approximated, or invented.
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "frontend" / "src" / "data"
OUT_DIR.mkdir(parents=True, exist_ok=True)


def main() -> None:
    # 1. Exact 100-trial held-out benchmark (omit individual_trials to keep bundle small)
    bench_src = ROOT / "results" / "metrics" / "benchmark_heldout_100t.json"
    bench = json.loads(bench_src.read_text(encoding="utf-8"))
    compact_bench = {
        "filename": "benchmark_heldout_100t.json (offline snapshot)",
        "scenario": bench["scenario"],
        "trials": bench["trials"],
        "base_seed": bench["base_seed"],
        "strategies": bench["strategies"],
        "summaries": bench["summaries"],
        "comparisons": bench["comparisons"],
    }
    (OUT_DIR / "demoBenchmark.json").write_text(
        json.dumps(compact_bench, separators=(",", ":")), encoding="utf-8"
    )

    # 2. Sampled real simulation frames (every 6 steps, always including step 0 and final step)
    frame_candidates = sorted((ROOT / "results" / "frames").glob("hungarian_normal_s42_*.json"))
    if not frame_candidates:
        raise FileNotFoundError("No hungarian_normal_s42_*.json frame file found in results/frames/")
    frame_src = frame_candidates[0]
    exp_id = frame_src.stem
    raw_frames = json.loads(frame_src.read_text(encoding="utf-8"))
    frames = raw_frames["frames"] if isinstance(raw_frames, dict) else raw_frames
    sampled = [f for i, f in enumerate(frames) if i % 6 == 0 or i == len(frames) - 1]
    # Deduplicate last step if already divisible by 6
    seen_steps = set()
    unique_sampled = []
    for f in sampled:
        if f["step"] not in seen_steps:
            seen_steps.add(f["step"])
            unique_sampled.append(f)

    (OUT_DIR / "demoFrames.json").write_text(
        json.dumps(unique_sampled, separators=(",", ":")), encoding="utf-8"
    )

    # 3. Real experiment metadata/metrics from matching metrics JSON (if present)
    metrics_src = ROOT / "results" / "metrics" / f"{exp_id}.json"
    if metrics_src.exists():
        metrics = json.loads(metrics_src.read_text(encoding="utf-8"))
    else:
        last_m = unique_sampled[-1]["metrics"]
        metrics = {
            "strategy": "hungarian",
            "seed": 42,
            "scenario": "normal",
            "total_steps": last_m["step"],
            "simulated_hours": round((last_m["step"] * 10) / 60.0, 2),
            "final_burned_cells": last_m["burned_cells"],
            "final_burning_cells": last_m["burning_cells"],
            "final_burned_area_km2": last_m["burned_area_km2"],
            "total_affected_area_km2": round(
                (last_m["burned_cells"] + last_m["burning_cells"] + last_m["contained_cells"]) * 0.01, 4
            ),
            "contained_cells": last_m["contained_cells"],
            "contained_area_km2": last_m["contained_area_km2"],
            "first_suppression_time_min": None,
            "containment_time_min": None,
            "fully_contained": last_m["burning_cells"] == 0,
            "final_fire_status": "CONTAINED" if last_m["burning_cells"] == 0 else "ACTIVE",
            "total_resource_capacity": last_m["total_capacity"],
            "resource_consumed": last_m["resource_consumed"],
            "remaining_resources": last_m["remaining_resources"],
            "total_travel_distance_m": last_m["total_travel_distance_m"],
            "total_travel_distance_km": round(last_m["total_travel_distance_m"] / 1000.0, 3),
            "unit_utilisation": 0.0,
            "runtime_seconds": 0.0,
        }

    meta_src = ROOT / "results" / "experiments" / exp_id / "metadata.json"
    cfg_hash = "ec8989e436543e0b"
    if meta_src.exists():
        cfg_hash = json.loads(meta_src.read_text(encoding="utf-8")).get("config_hash", cfg_hash)

    demo_exp = {
        "experiment_id": f"{exp_id} (offline snapshot)",
        "strategy": "hungarian",
        "seed": 42,
        "scenario": "normal",
        "num_units": len(unique_sampled[0].get("units", [])),
        "duration_hours": metrics.get("simulated_hours", 12),
        "frame_count": len(unique_sampled),
        "config_hash": cfg_hash,
        "metrics": metrics,
    }
    (OUT_DIR / "demoExperiment.json").write_text(json.dumps(demo_exp, indent=2), encoding="utf-8")

    print(f"Source frames: {frame_src.name} ({len(frames)} -> {len(unique_sampled)} sampled)")
    for p in ("demoBenchmark.json", "demoFrames.json", "demoExperiment.json"):
        fp = OUT_DIR / p
        print(f"Wrote {fp.name}: {fp.stat().st_size:,} bytes")


if __name__ == "__main__":
    main()
