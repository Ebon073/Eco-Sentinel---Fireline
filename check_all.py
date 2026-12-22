#!/usr/bin/env python3
"""
check_all.py - run from the repo root (the folder that contains backend/, config/, frontend/).

    python check_all.py            quick checks (about 1 minute)
    python check_all.py --full     also re-runs the 30-seed benchmark (about 2-3 minutes)
    python check_all.py --api      also probes the API on http://127.0.0.1:8000 (server must be running)

Expected values come from the reference run with config monte_carlo_runs=12 and
base_spread_probability=0.09. If you changed the config on purpose, the numbers may differ.
"""
import argparse
import json
import subprocess
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BACKEND = ROOT / "backend"
PY = sys.executable
results = []


def report(name, ok, detail=""):
    results.append(ok)
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f"  ({detail})" if detail else ""))


def skip(name, why):
    print(f"[SKIP] {name}  ({why})")


def run(cmd, **kw):
    return subprocess.run(cmd, cwd=BACKEND, capture_output=True, text=True, **kw)


def check_tests():
    env = {"PYTHONPATH": str(BACKEND), **__import__("os").environ}
    p = subprocess.run([PY, "-m", "pytest", "tests", "-q", "-p", "no:cacheprovider"],
                       cwd=BACKEND, capture_output=True, text=True, env=env)
    last = (p.stdout.strip().splitlines() or [""])[-1]
    report("pytest suite", p.returncode == 0, last)


def single(strategy, scenario="normal", seed=42):
    p = run([PY, "run_experiment.py", "--seed", str(seed), "--strategy", strategy, "--scenario", scenario])
    if p.returncode != 0:
        return None, p.stderr[-300:]
    txt = p.stdout
    start = txt.index("{")
    return json.loads(txt[start:]), ""


def check_seed42():
    expect = {"none": 11.17, "greedy_firebreak": 10.11, "hungarian": 5.60}
    for s, v in expect.items():
        m, err = single(s)
        if m is None:
            report(f"seed 42 normal {s}", False, err)
            continue
        got = m["final_burned_area_km2"]
        report(f"seed 42 normal {s} burned area", abs(got - v) <= 0.05, f"got {got}, expected {v}")
    m, _ = single("hungarian")
    if m:
        report("hungarian builds firebreaks and refills", m["total_firebreaks_built"] > 0 and m["total_refills"] >= 0,
               f"firebreaks={m['total_firebreaks_built']}, refills={m['total_refills']}")
    m, _ = single("none")
    if m:
        pct = 100 * m["final_burned_area_km2"] / 40.96
        report("unsuppressed burn within 10-30% of grid", 10 <= pct <= 30, f"{pct:.1f}%")


def check_scenarios():
    for sc in ("wind_shift", "wind_surge", "second_ignition"):
        m, err = single("hungarian", sc)
        report(f"scenario {sc} runs", m is not None, err or f"burned {m['final_burned_area_km2']} km2, reaction {m.get('reaction_time_steps')} steps")


def check_leak_by_grep():
    src = (BACKEND / "app" / "simulation" / "simulation_runner.py").read_text(encoding="utf-8")
    ok = "forecast_timeline" in src
    report("risk map uses a persistence forecast (forecast_timeline present)", ok,
           "now confirm by eye that scen.weather_timeline is NOT passed to the Monte Carlo call")


def check_benchmark():
    sys.path.insert(0, str(BACKEND))
    from app.benchmarking.experiments import run_benchmark_suite
    from app.optimisation.optimiser import VALID_STRATEGIES
    b = run_benchmark_suite(strategies=list(VALID_STRATEGIES), trials=30, base_seed=1000, scenario="normal",
                            duration_hours=12.0, save_report=False)
    expect = {"none": 10.29, "random": 9.71, "greedy": 9.59, "greedy_firebreak": 7.53, "hungarian": 6.68}
    for s, v in expect.items():
        got = b["summaries"][s]["final_burned_area_km2"]["mean"]
        report(f"30-seed mean burned area: {s}", abs(got - v) <= 0.05, f"got {got:.2f}, expected {v}")
    c = b["comparisons"]["hungarian_vs_greedy_firebreak"]["burned_area"]
    report("hungarian beats greedy+firebreaks (p<0.05)", c["mean_difference_cand_minus_base"] < 0 and (c["wilcoxon_p_value"] or 1) < 0.05,
           f"diff {c['mean_difference_cand_minus_base']:+.2f} km2, p={c['wilcoxon_p_value']}")


def check_training_script():
    f = BACKEND / "train_ignition_model.py"
    if not f.exists():
        return skip("ignition training script", "backend/train_ignition_model.py not found in this copy")
    p = run([PY, "train_ignition_model.py"])
    out = (p.stdout + p.stderr)
    ok = "Traceback" not in out
    report("training script exits cleanly with no data (message, not a crash)", ok, out.strip().splitlines()[-1][:120] if out.strip() else "no output")


def check_data_dir():
    raw = ROOT / "datasets" / "raw"
    n = len([x for x in raw.rglob("*") if x.is_file()]) if raw.exists() else 0
    report("organiser datasets present in datasets/raw", n > 0, f"{n} files" if n else "EMPTY - mandatory datasets still missing")


def check_api():
    base = "http://127.0.0.1:8000"
    for path in ("/health", "/experiments", "/benchmarks", "/benchmarks/unit-sweep", "/benchmarks/scenario-suite"):
        try:
            with urllib.request.urlopen(base + path, timeout=5) as r:
                body = r.read()
                report(f"GET {path}", r.status == 200 and len(body) > 2, f"{len(body)} bytes")
        except Exception as e:  # noqa: BLE001
            report(f"GET {path}", False, str(e)[:80])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--full", action="store_true")
    ap.add_argument("--api", action="store_true")
    a = ap.parse_args()
    check_data_dir()
    check_tests()
    check_seed42()
    check_scenarios()
    check_leak_by_grep()
    check_training_script()
    if a.full:
        check_benchmark()
    if a.api:
        check_api()
    print(f"\n{sum(results)}/{len(results)} checks passed")
    sys.exit(0 if all(results) else 1)


if __name__ == "__main__":
    main()
