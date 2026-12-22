"""Sensitivity analysis & robustness suite for ECO SENTINEL.

Evaluates `none`, `greedy_firebreak`, and `hungarian` over 10 paired seeds (6000-6009) across:
  1. Sensitivity:
     - Fuel moisture scaling (0.7x dry, 1.0x nominal, 1.3x moist)
     - Resource availability (2, 4, 8 units)
     - Wind & weather regimes (normal, wind_surge, low_humidity)
  2. Robustness (stress tests):
     - Extreme weather (wind_surge, wind_shift)
     - Limited resources under extreme wind (2 units + wind_surge)
     - Multiple simultaneous ignitions & unit outage (second_ignition, unit_unavailable)

Exports:
  - results/metrics/sensitivity_robustness.json
"""

from __future__ import annotations

import argparse
import copy
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any, Dict, List, Tuple

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

from app.benchmarking.comparison import holm_bonferroni_adjust, paired_comparison, summarise_metric
from app.config import config_hash, load_config, resolve_path
from app.data.grid_builder import build_synthetic_environment
from app.simulation.simulation_runner import run_simulation

STRATEGIES = ["none", "greedy_firebreak", "hungarian"]


def _run_single_trial(args: Tuple[str, int, str, int, float, Any]) -> Tuple[str, Dict[str, Any]]:
    s, seed, scenario, num_units, duration_hours, env_data = args
    res = run_simulation(
        strategy=s,
        seed=seed,
        scenario=scenario,
        num_units=num_units,
        duration_hours=duration_hours,
        record_frames=False,
        compute_risk_maps=(s == "hungarian"),
        save_outputs=False,
        env_data=env_data,
    )
    return s, res["metrics"]


def _run_condition(
    label: str,
    seeds: List[int],
    env_data: Any,
    scenario: str = "normal",
    num_units: int = 4,
    duration_hours: float = 12.0,
) -> Dict[str, Any]:
    per_strategy: Dict[str, List[Dict[str, Any]]] = {s: [] for s in STRATEGIES}
    tasks = [
        (s, seed, scenario, num_units, duration_hours, env_data)
        for s in STRATEGIES
        for seed in seeds
    ]
    workers = min(len(tasks), max(1, (os.cpu_count() or 4) - 2))
    with ProcessPoolExecutor(max_workers=workers) as pool:
        for s, metrics in pool.map(_run_single_trial, tasks):
            per_strategy[s].append(metrics)

    summaries: Dict[str, Any] = {}
    for s, rows in per_strategy.items():
        summaries[s] = {
            "final_burned_area_km2": summarise_metric([r["final_burned_area_km2"] for r in rows]),
            "unprotected_high_risk_area_km2": summarise_metric([r.get("unprotected_high_risk_area_km2", 0.0) for r in rows]),
            "unit_utilisation": summarise_metric([r["unit_utilisation"] for r in rows]),
            "assignment_compute_time_ms": summarise_metric([r.get("assignment_compute_time_ms", 0.0) for r in rows]),
        }

    comp = paired_comparison(
        per_strategy["greedy_firebreak"],
        per_strategy["hungarian"],
        "final_burned_area_km2",
    )
    return {
        "condition": label,
        "scenario": scenario,
        "num_units": num_units,
        "summaries": summaries,
        "hungarian_vs_greedy_firebreak": comp,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Sensitivity & robustness suite (exploratory 10-seed or confirmatory 50-seed)")
    parser.add_argument("--confirmatory", action="store_true", help="Run 50-seed confirmatory suite (seeds 7000-7049) on key scenarios")
    parser.add_argument("--trials", type=int, default=None, help="Override number of seeds")
    parser.add_argument("--base-seed", type=int, default=None, help="Override starting seed")
    args = parser.parse_args()

    cfg = load_config()
    c_hash = config_hash(cfg)
    base_env = build_synthetic_environment(cfg, seed=101)
    is_conf = bool(args.confirmatory)
    trials = int(args.trials) if args.trials is not None else (50 if is_conf else 10)
    base_seed = int(args.base_seed) if args.base_seed is not None else (7000 if is_conf else 6000)
    seeds = [base_seed + i for i in range(trials)]
    study_phase = f"confirmatory_{trials}_seeds" if is_conf else f"exploratory_{trials}_seeds"

    print(f"Running {study_phase} sensitivity & robustness suite (seeds {base_seed}-{base_seed + trials - 1}, config_hash={c_hash})...")

    sensitivity: Dict[str, List[Dict[str, Any]]] = {
        "fuel_moisture": [],
        "resource_availability": [],
        "weather_regime": [],
    }
    robustness: List[Dict[str, Any]] = []

    if is_conf:
        # Confirmatory 50-seed evaluation on key scenarios
        for factor, tag in ((0.7, "dry_0.7x"), (1.3, "moist_1.3x")):
            env_m = copy.deepcopy(base_env)
            env_m.fuel_moisture = np.clip(env_m.fuel_moisture * factor, 0.04, 0.45).astype(np.float32)
            res = _run_condition(tag, seeds, env_m, scenario="normal", num_units=4)
            sensitivity["fuel_moisture"].append(res)
            print(f"  [moisture {tag}] hungarian={res['summaries']['hungarian']['final_burned_area_km2']['mean']:.3f} km²")

        for nu in (2, 8):
            res = _run_condition(f"{nu}_units", seeds, base_env, scenario="normal", num_units=nu)
            sensitivity["resource_availability"].append(res)
            print(f"  [units {nu}] hungarian={res['summaries']['hungarian']['final_burned_area_km2']['mean']:.3f} km²")

        for sc in ("wind_surge", "low_humidity"):
            res = _run_condition(sc, seeds, base_env, scenario=sc, num_units=4)
            sensitivity["weather_regime"].append(res)
            print(f"  [weather {sc}] hungarian={res['summaries']['hungarian']['final_burned_area_km2']['mean']:.3f} km²")

        for label, sc, nu in (
            ("wind_shift_90deg", "wind_shift", 4),
            ("multiple_ignitions", "second_ignition", 4),
        ):
            res = _run_condition(label, seeds, base_env, scenario=sc, num_units=nu)
            robustness.append(res)
            print(f"  [robustness {label}] hungarian={res['summaries']['hungarian']['final_burned_area_km2']['mean']:.3f} km²")
    else:
        for factor, tag in ((0.7, "dry_0.7x"), (1.0, "nominal_1.0x"), (1.3, "moist_1.3x")):
            env_m = copy.deepcopy(base_env)
            env_m.fuel_moisture = np.clip(env_m.fuel_moisture * factor, 0.04, 0.45).astype(np.float32)
            res = _run_condition(tag, seeds, env_m, scenario="normal", num_units=4)
            sensitivity["fuel_moisture"].append(res)
            print(f"  [moisture {tag}] hungarian={res['summaries']['hungarian']['final_burned_area_km2']['mean']:.3f} km²")

        for nu in (2, 4, 8):
            res = _run_condition(f"{nu}_units", seeds, base_env, scenario="normal", num_units=nu)
            sensitivity["resource_availability"].append(res)
            print(f"  [units {nu}] hungarian={res['summaries']['hungarian']['final_burned_area_km2']['mean']:.3f} km²")

        for sc in ("normal", "wind_surge", "low_humidity"):
            res = _run_condition(sc, seeds, base_env, scenario=sc, num_units=4)
            sensitivity["weather_regime"].append(res)
            print(f"  [weather {sc}] hungarian={res['summaries']['hungarian']['final_burned_area_km2']['mean']:.3f} km²")

        for label, sc, nu in (
            ("extreme_wind_surge", "wind_surge", 4),
            ("wind_shift_90deg", "wind_shift", 4),
            ("limited_units_wind_surge", "wind_surge", 2),
            ("multiple_ignitions", "second_ignition", 4),
            ("unit_outage", "unit_unavailable", 4),
        ):
            res = _run_condition(label, seeds, base_env, scenario=sc, num_units=nu)
            robustness.append(res)
            print(f"  [robustness {label}] hungarian={res['summaries']['hungarian']['final_burned_area_km2']['mean']:.3f} km²")

    # Apply Holm-Bonferroni correction across all conditions in this suite
    all_rows = (
        sensitivity["fuel_moisture"]
        + sensitivity["resource_availability"]
        + sensitivity["weather_regime"]
        + robustness
    )
    raw_ps = [r["hungarian_vs_greedy_firebreak"].get("wilcoxon_p_value") for r in all_rows]
    adj_ps = holm_bonferroni_adjust(raw_ps)
    for row, adj in zip(all_rows, adj_ps):
        row["hungarian_vs_greedy_firebreak"]["holm_adjusted_p_value"] = adj

    report = {
        "suite_type": "sensitivity_and_robustness",
        "study_phase": study_phase,
        "multiple_comparison_correction": "holm_bonferroni",
        "config_hash": c_hash,
        "trials_per_condition": len(seeds),
        "base_seed": base_seed,
        "seeds": seeds,
        "strategies": STRATEGIES,
        "sensitivity": sensitivity,
        "robustness": robustness,
    }

    fname = f"sensitivity_robustness_{trials}t.json" if is_conf else "sensitivity_robustness.json"
    out_path = resolve_path(cfg["storage"]["results_dir"]) / "metrics" / fname
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"\nSaved JSON -> {out_path}")


if __name__ == "__main__":
    main()
