#!/usr/bin/env python3
"""
scenario_check.py - run from the repo root (folder containing backend/).

    python scenario_check.py              8 paired seeds per scenario (about 3 minutes)
    python scenario_check.py --seeds 3    quick test

Compares none, greedy_firebreak and hungarian on every scenario using the same seeds,
and prints Hungarian vs greedy_firebreak and Hungarian vs none with Wilcoxon p-values.
"""
import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "backend"))

import numpy as np  # noqa: E402
from scipy.stats import wilcoxon  # noqa: E402

from app.benchmarking.scenarios import SCENARIO_NAMES  # noqa: E402
from app.config import load_config, resolve_path  # noqa: E402
from app.data.grid_builder import build_synthetic_environment  # noqa: E402
from app.simulation.simulation_runner import run_simulation  # noqa: E402


def pval(d):
    return wilcoxon(d).pvalue if np.any(d != 0) else 1.0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, default=8)
    ap.add_argument("--base-seed", type=int, default=3000)
    a = ap.parse_args()

    cfg = load_config()
    env = build_synthetic_environment(cfg, seed=101)
    seeds = [a.base_seed + i for i in range(a.seeds)]
    strategies = ["none", "greedy_firebreak", "hungarian"]
    rows = []
    t0 = time.time()
    print(f"{'scenario':16s} {'none':>6s} {'gfb':>6s} {'hung':>6s} | {'H-GFB':>7s} {'p':>6s} {'W/n':>5s} | {'H-none':>7s} {'p':>6s}")
    for sc in SCENARIO_NAMES:
        res = {}
        for st in strategies:
            vals = []
            for s in seeds:
                m = run_simulation(strategy=st, seed=s, scenario=sc, num_units=4, duration_hours=12.0,
                                   record_frames=False, compute_risk_maps=(st == "hungarian"),
                                   save_outputs=False, env_data=env)["metrics"]
                vals.append(m["final_burned_area_km2"])
            res[st] = np.array(vals)
        d1 = res["hungarian"] - res["greedy_firebreak"]
        d2 = res["hungarian"] - res["none"]
        print(f"{sc:16s} {res['none'].mean():6.2f} {res['greedy_firebreak'].mean():6.2f} {res['hungarian'].mean():6.2f} | "
              f"{d1.mean():+7.2f} {pval(d1):6.3f} {int((d1 < 0).sum()):>2d}/{len(d1):<2d} | {d2.mean():+7.2f} {pval(d2):6.3f}", flush=True)
        for st in strategies:
            rows.append({"scenario": sc, "strategy": st, "burned_mean": round(float(res[st].mean()), 3),
                         "burned_std": round(float(res[st].std(ddof=1)), 3) if len(seeds) > 1 else 0.0,
                         "per_seed": [round(float(x), 2) for x in res[st]]})
    out = resolve_path(cfg["storage"]["results_dir"]) / "metrics" / "scenario_multiseed_current.json"
    out.write_text(json.dumps({"seeds": seeds, "rows": rows}, indent=2), encoding="utf-8")
    print(f"\nsaved {out}  ({time.time() - t0:.0f}s)")
    print("Red flag: any scenario where hungarian is ABOVE none on average (H-none > 0) means the replanning/recompute hurts there.")


if __name__ == "__main__":
    main()
