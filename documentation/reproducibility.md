# Reproducibility Guide

## Configuration Hashing

All simulation, weather, fuel, agent, optimisation, and benchmarking parameters are centralised in `config/simulation.yaml`. Every experiment saves both the resolved configuration and its deterministic 16-character SHA-256 hash (`config_hash`) in `results/experiments/<id>/metadata.json`.

## Reproducing Experiments

```bash
# Single deterministic runs (paired seed 42)
python backend/run_experiment.py --seed 42 --strategy none
python backend/run_experiment.py --seed 42 --strategy random
python backend/run_experiment.py --seed 42 --strategy greedy
python backend/run_experiment.py --seed 42 --strategy hungarian

# Paired-seed benchmark across strategies
python backend/run_experiment.py --benchmark --trials 30 --scenario normal
```

## Automated Verification

```bash
PYTHONPATH=backend python -m pytest backend/tests -v
```
