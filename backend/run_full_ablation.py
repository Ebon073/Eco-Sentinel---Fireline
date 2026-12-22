"""Run the complete fair ablation, unit-count sweep, and adaptability scenario suite.

Saves:
- results/metrics/benchmark_normal_30t.json (30 paired seeds, 5 strategies)
- results/metrics/unit_sweep.json           (2, 4, 8 units x 10 paired seeds)
- results/metrics/scenario_suite.json       (6 scenarios x 5 strategies, incl. reaction time)
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from app.benchmarking.comparison import paired_comparison, summarise_metric
from app.benchmarking.experiments import run_benchmark_suite
from app.benchmarking.scenarios import SCENARIO_NAMES
from app.config import load_config, resolve_path
from app.data.grid_builder import build_synthetic_environment
from app.optimisation.optimiser import VALID_STRATEGIES
from app.simulation.simulation_runner import run_simulation


def run_unit_sweep() -> dict:
    cfg = load_config()
    env = build_synthetic_environment(cfg, seed=101)
    unit_counts = [2, 4, 8]
    strats = ["greedy", "greedy_firebreak", "hungarian"]
    seeds = [2000 + i for i in range(10)]

    out = {"unit_counts": unit_counts, "strategies": strats, "trials": len(seeds), "results": {}}
    for nu in unit_counts:
        bucket = {}
        per_s = {s: [] for s in strats}
        for s in strats:
            for seed in seeds:
                res = run_simulation(
                    strategy=s,
                    seed=seed,
                    scenario="normal",
                    num_units=nu,
                    duration_hours=12.0,
                    record_frames=False,
                    compute_risk_maps=(s == "hungarian"),
                    save_outputs=False,
                    env_data=env,
                )
                per_s[s].append(res["metrics"])
            bucket[s] = {
                "burned_area_km2": summarise_metric([r["final_burned_area_km2"] for r in per_s[s]]),
                "contained_cells": summarise_metric([r["contained_cells"] for r in per_s[s]]),
                "firebreaks_built": summarise_metric([r.get("total_firebreaks_built", 0) for r in per_s[s]]),
                "resource_consumed": summarise_metric([r["resource_consumed"] for r in per_s[s]]),
                "contained_count": sum(1 for r in per_s[s] if r["fully_contained"]),
            }
        bucket["hungarian_vs_greedy_firebreak"] = paired_comparison(
            per_s["greedy_firebreak"], per_s["hungarian"], "final_burned_area_km2"
        )
        out["results"][str(nu)] = bucket
    return out


def run_scenario_suite() -> dict:
    cfg = load_config()
    env = build_synthetic_environment(cfg, seed=101)
    rows = []
    for scen in SCENARIO_NAMES:
        for strat in VALID_STRATEGIES:
            res = run_simulation(
                strategy=strat,
                seed=42,
                scenario=scen,
                num_units=4,
                duration_hours=12.0,
                record_frames=False,
                compute_risk_maps=(strat == "hungarian"),
                save_outputs=False,
                env_data=env,
            )
            m = res["metrics"]
            rows.append(
                {
                    "scenario": scen,
                    "strategy": strat,
                    "burned_area_km2": m["final_burned_area_km2"],
                    "contained_cells": m["contained_cells"],
                    "firebreaks_built": m.get("total_firebreaks_built", 0),
                    "refills": m.get("total_refills", 0),
                    "resource_consumed": m["resource_consumed"],
                    "travel_km": m["total_travel_distance_km"],
                    "reaction_time_steps": m.get("reaction_time_steps"),
                    "reaction_time_min": m.get("reaction_time_min"),
                    "fully_contained": m["fully_contained"],
                }
            )
    return {"seed": 42, "duration_hours": 12.0, "num_units": 4, "rows": rows}


def main() -> None:
    cfg = load_config()
    m_dir = resolve_path(cfg["storage"]["results_dir"]) / "metrics"
    m_dir.mkdir(parents=True, exist_ok=True)

    print("[1/3] Running 30-trial paired-seed ablation (5 strategies)...")
    ablation = run_benchmark_suite(
        strategies=list(VALID_STRATEGIES),
        trials=30,
        base_seed=1000,
        scenario="normal",
        duration_hours=12.0,
        save_report=True,
    )
    print("  -> saved benchmark_normal_30t.json")

    print("[2/3] Running unit-count sweep (2, 4, 8 units x 10 paired seeds)...")
    sweep = run_unit_sweep()
    (m_dir / "unit_sweep.json").write_text(json.dumps(sweep, indent=2), encoding="utf-8")
    print("  -> saved unit_sweep.json")

    print("[3/3] Running scenario suite (6 scenarios x 5 strategies)...")
    suite = run_scenario_suite()
    (m_dir / "scenario_suite.json").write_text(json.dumps(suite, indent=2), encoding="utf-8")
    print("  -> saved scenario_suite.json")

    print("\n=== ABLATION SUMMARY (30 seeds, normal, 12h) ===")
    for s in VALID_STRATEGIES:
        sm = ablation["summaries"][s]
        print(
            f"  {s:18s} | burned={sm['final_burned_area_km2']['mean']:.3f} ± {sm['final_burned_area_km2']['std']:.3f} km² "
            f"| fb={sm['total_firebreaks_built']['mean']:.1f} | res={sm['resource_consumed']['mean']:.1f} "
            f"| contained={sm['containment']['contained_count']}/30"
        )
    print("\n=== PAIRED COMPARISONS ===")
    for k in ("greedy_vs_none", "greedy_firebreak_vs_greedy", "hungarian_vs_greedy_firebreak", "hungarian_vs_none"):
        if k in ablation["comparisons"]:
            ba = ablation["comparisons"][k]["burned_area"]
            print(
                f"  {k:32s} | diff={ba['mean_difference_cand_minus_base']:+.4f} km² ({ba['relative_change_pct']:+.2f}%) "
                f"| W/T/L={ba['candidate_wins']}/{ba['ties']}/{ba['baseline_wins']} | p={ba['wilcoxon_p_value']}"
            )

    print("\n=== UNIT SWEEP (10 seeds, normal, 12h) ===")
    for nu in ("2", "4", "8"):
        b = sweep["results"][nu]
        comp = b["hungarian_vs_greedy_firebreak"]
        print(
            f"  {nu} units | greedy={b['greedy']['burned_area_km2']['mean']:.2f} "
            f"| greedy_fb={b['greedy_firebreak']['burned_area_km2']['mean']:.2f} "
            f"| hungarian={b['hungarian']['burned_area_km2']['mean']:.2f} "
            f"| H vs G_FB: {comp['relative_change_pct']:+.2f}% (p={comp['wilcoxon_p_value']})"
        )

    print("\n=== SCENARIO SUITE (seed 42, 4 units, 12h) ===")
    for r in suite["rows"]:
        rt = f"{r['reaction_time_steps']} st" if r["reaction_time_steps"] is not None else "—"
        print(
            f"  {r['scenario']:17s} | {r['strategy']:16s} | burned={r['burned_area_km2']:5.2f} "
            f"| fb={r['firebreaks_built']:2d} | contained={r['contained_cells']:3d} | react={rt}"
        )


if __name__ == "__main__":
    main()
