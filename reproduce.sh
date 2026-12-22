#!/usr/bin/env bash
set -euo pipefail

echo "=== Eco Sentinel — The Fireline: Reproducibility Pipeline ==="
export PYTHONPATH="$(pwd)/backend"

echo "[1/5] Inspecting raw datasets..."
python -m app.data.inspect_data

echo "[2/5] Running automated test suite..."
python -m pytest backend/tests -v

echo "[3/5] Running paired-seed 42 demo experiments (none, random, greedy, hungarian)..."
python backend/run_experiment.py --seed 42 --strategy none --duration 12
python backend/run_experiment.py --seed 42 --strategy random --duration 12
python backend/run_experiment.py --seed 42 --strategy greedy --duration 12
python backend/run_experiment.py --seed 42 --strategy hungarian --duration 12

echo "[4/5] Running 30-trial paired-seed benchmark (normal scenario)..."
python backend/run_experiment.py --benchmark --trials 30 --scenario normal --duration 12 --base-seed 1000

echo "[5/5] Done. Saved outputs are in results/metrics/ and results/experiments/."
