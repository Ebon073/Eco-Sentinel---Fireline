"""Held-out 50-seed benchmark (seeds 5000–5049) with JSON & CSV exports.

Compares:
  - none             (no firefighting baseline)
  - greedy           (direct suppression only)
  - greedy_firebreak (fair firebreak-enabled baseline)
  - hungarian        (optimal A* + MC burn-prob firebreaks + counterfactual)

Exports:
  - results/metrics/benchmark_heldout_50t.json
  - results/metrics/benchmark_heldout_50t.csv
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from app.benchmarking.comparison import paired_comparison, summarise_metric
from app.config import config_hash, load_config, resolve_path
from app.data.grid_builder import build_synthetic_environment
from app.simulation.simulation_runner import run_simulation


def main() -> None:
    parser = argparse.ArgumentParser(description="Held-out multi-seed benchmark (50 or 100 seeds)")
    parser.add_argument("--trials", type=int, default=50, help="Number of paired seeds (default 50)")
    parser.add_argument("--base-seed", type=int, default=5000, help="Starting seed (default 5000)")
    args = parser.parse_args()

    cfg = load_config()
    c_hash = config_hash(cfg)
    strategies = ["none", "greedy", "greedy_firebreak", "hungarian"]
    base_seed = int(args.base_seed)
    trials = int(args.trials)
    seeds = [base_seed + i for i in range(trials)]
    env = build_synthetic_environment(cfg, seed=101)

    per_strategy = {s: [] for s in strategies}
    print(f"Running {trials}-seed held-out benchmark (seeds {base_seed}-{base_seed + trials - 1}, config_hash={c_hash})...")
    for s in strategies:
        for i, seed in enumerate(seeds, 1):
            res = run_simulation(
                strategy=s,
                seed=seed,
                scenario="normal",
                num_units=4,
                duration_hours=12.0,
                record_frames=False,
                compute_risk_maps=(s == "hungarian"),
                save_outputs=False,
                env_data=env,
            )
            per_strategy[s].append(res["metrics"])
            if i % 10 == 0:
                print(f"  [{s:16s}] {i}/{trials} trials complete")

    none_mean_growth = (
        sum(r["final_burned_area_km2"] / max(r.get("simulated_hours", 12.0), 1e-6) for r in per_strategy["none"])
        / max(len(per_strategy["none"]), 1)
    )
    summaries = {}
    for s, rows in per_strategy.items():
        contained_times = [float(r["containment_time_min"]) for r in rows if r.get("containment_time_min") is not None]
        first_supp_times = [float(r["first_suppression_time_min"]) for r in rows if r.get("first_suppression_time_min") is not None]
        growth_rates = [r["final_burned_area_km2"] / max(r.get("simulated_hours", 12.0), 1e-6) for r in rows]
        mean_growth = sum(growth_rates) / max(len(growth_rates), 1)
        growth_reduction_pct = (
            round(((none_mean_growth - mean_growth) / none_mean_growth) * 100.0, 2)
            if none_mean_growth > 1e-9
            else 0.0
        )
        summaries[s] = {
            "final_burned_area_km2": summarise_metric([r["final_burned_area_km2"] for r in rows]),
            "fire_growth_rate_km2_per_hr": summarise_metric(growth_rates),
            "fire_growth_rate_reduction_pct": growth_reduction_pct,
            "first_suppression_time_min": summarise_metric(first_supp_times) if first_supp_times else None,
            "unprotected_high_risk_area_km2": summarise_metric([r.get("unprotected_high_risk_area_km2", 0.0) for r in rows]),
            "assignment_compute_time_ms": summarise_metric([r.get("assignment_compute_time_ms", 0.0) for r in rows]),
            "resource_consumed": summarise_metric([r["resource_consumed"] for r in rows]),
            "total_travel_distance_km": summarise_metric([r["total_travel_distance_km"] for r in rows]),
            "contained_cells": summarise_metric([r["contained_cells"] for r in rows]),
            "total_firebreaks_built": summarise_metric([r.get("total_firebreaks_built", 0) for r in rows]),
            "unit_utilisation": summarise_metric([r["unit_utilisation"] for r in rows]),
            "runtime_seconds": summarise_metric([r["runtime_seconds"] for r in rows]),
            "containment": {
                "contained_count": len(contained_times),
                "not_contained_count": len(rows) - len(contained_times),
                "fully_contained_rate": round(len(contained_times) / max(len(rows), 1), 4),
                "mean_min_when_contained": round(sum(contained_times) / len(contained_times), 2) if contained_times else None,
            },
        }

    comparisons = {
        "greedy_vs_none": {
            "burned_area": paired_comparison(per_strategy["none"], per_strategy["greedy"], "final_burned_area_km2"),
            "unprotected_high_risk": paired_comparison(per_strategy["none"], per_strategy["greedy"], "unprotected_high_risk_area_km2"),
        },
        "greedy_firebreak_vs_greedy": {
            "burned_area": paired_comparison(per_strategy["greedy"], per_strategy["greedy_firebreak"], "final_burned_area_km2"),
            "unprotected_high_risk": paired_comparison(per_strategy["greedy"], per_strategy["greedy_firebreak"], "unprotected_high_risk_area_km2"),
            "travel_distance": paired_comparison(per_strategy["greedy"], per_strategy["greedy_firebreak"], "total_travel_distance_km"),
            "resource_consumed": paired_comparison(per_strategy["greedy"], per_strategy["greedy_firebreak"], "resource_consumed"),
        },
        "hungarian_vs_greedy": {
            "burned_area": paired_comparison(per_strategy["greedy"], per_strategy["hungarian"], "final_burned_area_km2"),
            "unprotected_high_risk": paired_comparison(per_strategy["greedy"], per_strategy["hungarian"], "unprotected_high_risk_area_km2"),
            "travel_distance": paired_comparison(per_strategy["greedy"], per_strategy["hungarian"], "total_travel_distance_km"),
            "resource_consumed": paired_comparison(per_strategy["greedy"], per_strategy["hungarian"], "resource_consumed"),
            "unit_utilisation": paired_comparison(per_strategy["greedy"], per_strategy["hungarian"], "unit_utilisation"),
            "assignment_compute_time_ms": paired_comparison(per_strategy["greedy"], per_strategy["hungarian"], "assignment_compute_time_ms"),
        },
        "hungarian_vs_greedy_firebreak": {
            "burned_area": paired_comparison(per_strategy["greedy_firebreak"], per_strategy["hungarian"], "final_burned_area_km2"),
            "unprotected_high_risk": paired_comparison(per_strategy["greedy_firebreak"], per_strategy["hungarian"], "unprotected_high_risk_area_km2"),
            "travel_distance": paired_comparison(per_strategy["greedy_firebreak"], per_strategy["hungarian"], "total_travel_distance_km"),
            "resource_consumed": paired_comparison(per_strategy["greedy_firebreak"], per_strategy["hungarian"], "resource_consumed"),
            "unit_utilisation": paired_comparison(per_strategy["greedy_firebreak"], per_strategy["hungarian"], "unit_utilisation"),
            "assignment_compute_time_ms": paired_comparison(per_strategy["greedy_firebreak"], per_strategy["hungarian"], "assignment_compute_time_ms"),
        },
        "hungarian_vs_none": {
            "burned_area": paired_comparison(per_strategy["none"], per_strategy["hungarian"], "final_burned_area_km2"),
            "unprotected_high_risk": paired_comparison(per_strategy["none"], per_strategy["hungarian"], "unprotected_high_risk_area_km2"),
        },
    }

    report = {
        "benchmark_type": f"heldout_{trials}_seeds",
        "config_hash": c_hash,
        "scenario": "normal",
        "trials": trials,
        "base_seed": base_seed,
        "strategies": strategies,
        "duration_hours": 12.0,
        "summaries": summaries,
        "comparisons": comparisons,
        "individual_trials": per_strategy,
    }

    m_dir = resolve_path(cfg["storage"]["results_dir"]) / "metrics"
    m_dir.mkdir(parents=True, exist_ok=True)
    json_path = m_dir / f"benchmark_heldout_{trials}t.json"
    json_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

    csv_path = m_dir / f"benchmark_heldout_{trials}t.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow([
            "strategy", "seed", "final_burned_area_km2", "unprotected_high_risk_area_km2",
            "contained_cells", "total_firebreaks_built", "resource_consumed",
            "total_travel_distance_km", "unit_utilisation", "assignment_compute_time_ms",
            "runtime_seconds", "fully_contained", "containment_time_min",
        ])
        for s in strategies:
            for r in per_strategy[s]:
                w.writerow([
                    s, r["seed"], r["final_burned_area_km2"], r.get("unprotected_high_risk_area_km2", 0.0),
                    r["contained_cells"], r.get("total_firebreaks_built", 0), r["resource_consumed"],
                    r["total_travel_distance_km"], r["unit_utilisation"], r.get("assignment_compute_time_ms", 0.0),
                    r.get("runtime_seconds", 0.0), r["fully_contained"], r.get("containment_time_min", ""),
                ])

    print(f"\nSaved JSON -> {json_path}")
    print(f"Saved CSV  -> {csv_path}")
    print(f"\n=== HELD-OUT {trials}-SEED SUMMARY (seeds {base_seed}-{base_seed + trials - 1}) ===")
    for s in strategies:
        ba = summaries[s]["final_burned_area_km2"]
        hr = summaries[s]["unprotected_high_risk_area_km2"]
        at = summaries[s]["assignment_compute_time_ms"]
        cc = summaries[s]["containment"]["contained_count"]
        print(
            f"  {s:18s} | burned={ba['mean']:.3f} ± {ba['std']:.3f} km² (95% CI [{ba['ci95_low']:.3f}, {ba['ci95_high']:.3f}]) "
            f"| high_risk={hr['mean']:.3f} | assign_ms={at['mean']:.1f} | contained={cc}/{trials}"
        )
    print("\n=== PAIRED COMPARISONS ===")
    for k, mdict in comparisons.items():
        ba = mdict["burned_area"]
        print(
            f"  {k:32s} | diff={ba['mean_difference_cand_minus_base']:+.4f} km² "
            f"(95% CI [{ba['ci95_low']:+.4f}, {ba['ci95_high']:+.4f}], {ba['relative_change_pct']:+.2f}%) "
            f"| W/T/L={ba['candidate_wins']}/{ba['ties']}/{ba['baseline_wins']} | p={ba['wilcoxon_p_value']}"
        )


if __name__ == "__main__":
    main()
