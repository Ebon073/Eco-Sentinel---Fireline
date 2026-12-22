"""CLI entry point for running Eco Sentinel experiments and benchmarks.

Examples:
    python run_experiment.py --seed 42 --strategy none
    python run_experiment.py --seed 42 --strategy random
    python run_experiment.py --seed 42 --strategy greedy
    python run_experiment.py --seed 42 --strategy hungarian
    python run_experiment.py --benchmark --trials 30 --scenario normal
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

# Ensure backend/ is on sys.path when invoked directly
sys.path.insert(0, str(Path(__file__).resolve().parent))

from app.benchmarking.experiments import run_benchmark_suite
from app.benchmarking.scenarios import SCENARIO_NAMES
from app.optimisation.optimiser import VALID_STRATEGIES
from app.simulation.simulation_runner import run_simulation


def main() -> None:
    parser = argparse.ArgumentParser(description="Eco Sentinel — The Fireline CLI")
    parser.add_argument("--seed", type=int, default=42, help="Master random seed")
    parser.add_argument("--strategy", type=str, default="greedy", choices=list(VALID_STRATEGIES))
    parser.add_argument("--scenario", type=str, default="normal", choices=list(SCENARIO_NAMES))
    parser.add_argument("--units", type=int, default=None, help="Number of firefighting units")
    parser.add_argument("--duration", type=float, default=None, help="Simulation duration in hours")
    parser.add_argument("--no-frames", action="store_true", help="Skip saving simulation frames")
    parser.add_argument("--benchmark", action="store_true", help="Run paired-seed benchmark suite")
    parser.add_argument("--trials", type=int, default=30, help="Number of benchmark trials")
    parser.add_argument("--base-seed", type=int, default=1000, help="Starting seed for benchmarks")
    args = parser.parse_args()

    if args.benchmark:
        report = run_benchmark_suite(
            trials=args.trials,
            base_seed=args.base_seed,
            scenario=args.scenario,
            duration_hours=args.duration or 12.0,
            num_units=args.units,
            save_report=True,
        )
        print(json.dumps({"summaries": report["summaries"], "comparisons": report["comparisons"]}, indent=2))
        return

    res = run_simulation(
        strategy=args.strategy,
        seed=args.seed,
        scenario=args.scenario,
        num_units=args.units,
        duration_hours=args.duration,
        record_frames=not args.no_frames,
        compute_risk_maps=True,
        save_outputs=True,
    )
    print(f"Experiment saved: {res['experiment_id']} (config_hash={res['config_hash']})")
    print(json.dumps(res["metrics"], indent=2))


if __name__ == "__main__":
    main()
