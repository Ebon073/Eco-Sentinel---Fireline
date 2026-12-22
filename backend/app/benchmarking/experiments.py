"""Paired-seed batch benchmarking runner (Milestone 5)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

from app.benchmarking.comparison import paired_comparison, summarise_metric
from app.config import load_config, resolve_path
from app.data.grid_builder import build_synthetic_environment
from app.simulation.simulation_runner import run_simulation


def _summarise_containment(rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    contained_times = [float(r["containment_time_min"]) for r in rows if r.get("containment_time_min") is not None]
    censored = len(rows) - len(contained_times)
    return {
        "contained_count": len(contained_times),
        "not_contained_count": censored,
        "fully_contained_rate": round(len(contained_times) / max(len(rows), 1), 4),
        "mean_min_when_contained": round(sum(contained_times) / len(contained_times), 2) if contained_times else None,
    }


def run_benchmark_suite(
    strategies: List[str] | None = None,
    trials: int = 30,
    base_seed: int = 1000,
    scenario: str = "normal",
    duration_hours: float = 12.0,
    num_units: int | None = None,
    save_report: bool = True,
) -> Dict[str, Any]:
    cfg = load_config()
    strats = strategies or list(cfg["benchmarking"]["strategies"])
    seeds = [base_seed + i for i in range(trials)]
    env = build_synthetic_environment(cfg, seed=101)

    per_strategy_trials: Dict[str, List[Dict[str, Any]]] = {s: [] for s in strats}
    for s in strats:
        for seed in seeds:
            res = run_simulation(
                strategy=s,
                seed=seed,
                scenario=scenario,
                num_units=num_units,
                duration_hours=duration_hours,
                record_frames=False,
                compute_risk_maps=(s == "hungarian"),
                save_outputs=False,
                env_data=env,
            )
            per_strategy_trials[s].append(res["metrics"])

    summaries: Dict[str, Dict[str, Any]] = {}
    for s, rows in per_strategy_trials.items():
        rt_vals = [float(r["reaction_time_steps"]) for r in rows if r.get("reaction_time_steps") is not None]
        summaries[s] = {
            "final_burned_area_km2": summarise_metric([r["final_burned_area_km2"] for r in rows]),
            "resource_consumed": summarise_metric([r["resource_consumed"] for r in rows]),
            "total_travel_distance_km": summarise_metric([r["total_travel_distance_km"] for r in rows]),
            "contained_cells": summarise_metric([r["contained_cells"] for r in rows]),
            "total_refills": summarise_metric([r.get("total_refills", 0) for r in rows]),
            "total_firebreaks_built": summarise_metric([r.get("total_firebreaks_built", 0) for r in rows]),
            "reaction_time_steps": summarise_metric(rt_vals) if rt_vals else None,
            "unit_utilisation": summarise_metric([r["unit_utilisation"] for r in rows]),
            "runtime_seconds": summarise_metric([r["runtime_seconds"] for r in rows]),
            "containment": _summarise_containment(rows),
        }

    comparisons: Dict[str, Any] = {}
    if "greedy" in per_strategy_trials and "none" in per_strategy_trials:
        comparisons["greedy_vs_none"] = {
            "burned_area": paired_comparison(
                per_strategy_trials["none"],
                per_strategy_trials["greedy"],
                "final_burned_area_km2",
            ),
        }
    if "none" in per_strategy_trials and "random" in per_strategy_trials:
        comparisons["random_vs_none"] = {
            "burned_area": paired_comparison(
                per_strategy_trials["none"],
                per_strategy_trials["random"],
                "final_burned_area_km2",
            ),
        }
    if "random" in per_strategy_trials and "greedy" in per_strategy_trials:
        comparisons["greedy_vs_random"] = {
            "burned_area": paired_comparison(
                per_strategy_trials["random"],
                per_strategy_trials["greedy"],
                "final_burned_area_km2",
            ),
        }
    if "greedy" in per_strategy_trials and "greedy_firebreak" in per_strategy_trials:
        comparisons["greedy_firebreak_vs_greedy"] = {
            "burned_area": paired_comparison(
                per_strategy_trials["greedy"],
                per_strategy_trials["greedy_firebreak"],
                "final_burned_area_km2",
            ),
            "resource_consumed": paired_comparison(
                per_strategy_trials["greedy"],
                per_strategy_trials["greedy_firebreak"],
                "resource_consumed",
            ),
        }
    if "greedy_firebreak" in per_strategy_trials and "hungarian" in per_strategy_trials:
        comparisons["hungarian_vs_greedy_firebreak"] = {
            "burned_area": paired_comparison(
                per_strategy_trials["greedy_firebreak"],
                per_strategy_trials["hungarian"],
                "final_burned_area_km2",
            ),
            "travel_distance": paired_comparison(
                per_strategy_trials["greedy_firebreak"],
                per_strategy_trials["hungarian"],
                "total_travel_distance_km",
            ),
            "resource_consumed": paired_comparison(
                per_strategy_trials["greedy_firebreak"],
                per_strategy_trials["hungarian"],
                "resource_consumed",
            ),
        }
    if "greedy" in per_strategy_trials and "hungarian" in per_strategy_trials:
        comparisons["hungarian_vs_greedy"] = {
            "burned_area": paired_comparison(
                per_strategy_trials["greedy"],
                per_strategy_trials["hungarian"],
                "final_burned_area_km2",
            ),
            "travel_distance": paired_comparison(
                per_strategy_trials["greedy"],
                per_strategy_trials["hungarian"],
                "total_travel_distance_km",
            ),
            "resource_consumed": paired_comparison(
                per_strategy_trials["greedy"],
                per_strategy_trials["hungarian"],
                "resource_consumed",
            ),
        }
    if "none" in per_strategy_trials and "hungarian" in per_strategy_trials:
        comparisons["hungarian_vs_none"] = {
            "burned_area": paired_comparison(
                per_strategy_trials["none"],
                per_strategy_trials["hungarian"],
                "final_burned_area_km2",
            ),
        }

    report = {
        "scenario": scenario,
        "trials": trials,
        "base_seed": base_seed,
        "strategies": strats,
        "duration_hours": duration_hours,
        "summaries": summaries,
        "comparisons": comparisons,
        "individual_trials": per_strategy_trials,
    }

    if save_report:
        out_path: Path = resolve_path(cfg["storage"]["results_dir"]) / "metrics" / f"benchmark_{scenario}_{trials}t.json"
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

    return report
