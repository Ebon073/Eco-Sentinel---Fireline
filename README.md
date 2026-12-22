# ECO SENTINEL — THE FIRELINE
## Autonomous Wildfire Simulation & Containment Intelligence Platform

A **software-only**, offline-capable wildfire simulation, predictive risk mapping, multi-agent firefighting coordination, optimisation, and quantitative benchmarking platform.

---

## Project Structure

```text
├── backend/
│   ├── app/
│   │   ├── data/            # M1: inspection, cleaning, spatial mapping, 64×64 grid builder
│   │   ├── simulation/      # M2: synchronous 8-neighbour Cellular Automaton engine
│   │   ├── agents/          # M3: unit state machine, A* movement, suppression
│   │   ├── optimisation/    # M4 & M7: none, random, greedy, risk-aware Hungarian
│   │   ├── prediction/      # M6: ignition susceptibility, Monte Carlo P(burn), vulnerability
│   │   ├── benchmarking/    # M5: metrics, scenarios, paired-seed comparisons
│   │   └── api/             # M9: FastAPI REST endpoints
│   ├── tests/               # Pytest automated verification suite (36 tests)
│   ├── run_experiment.py    # CLI runner for single runs and paired-seed benchmarks
│   └── requirements.txt
├── frontend/                # M8: React + TypeScript + Tailwind + HTML Canvas + Recharts
├── config/simulation.yaml   # Centralised configuration (hashed per experiment)
├── datasets/                # raw/, processed/, sample/
├── results/                 # frames/, metrics/, experiments/
└── documentation/           # Technical docs & generated dataset reports
```

---

## Core Constraints

- Grid: `64 × 64` (`4,096` cells)
- Resolution: `100 m × 100 m` per cell (`0.01 km²`)
- Total area: `6.4 × 6.4 km`
- Timestep: `10 minutes` per simulation step
- Reproducibility: separate `np.random.SeedSequence` streams for fire, agents, and prediction; SHA-256 config hash saved in every experiment's `metadata.json`.

---

## Quick Start

### 1. Run automated tests

```bash
PYTHONPATH=backend python -m pytest backend/tests -v
```

### 2. Inspect supplied datasets (Milestone 1)

Place raw CSV, JSON, GeoJSON, GeoTIFF, Shapefile, NetCDF, or Parquet files in `datasets/raw/`, then run:

```bash
PYTHONPATH=backend python -m app.data.inspect_data
```

This updates `documentation/dataset_inventory.md` and `documentation/data_quality_report.md`.

### 3. Run single CLI experiments (paired seed)

```bash
python backend/run_experiment.py --seed 42 --strategy none
python backend/run_experiment.py --seed 42 --strategy random
python backend/run_experiment.py --seed 42 --strategy greedy
python backend/run_experiment.py --seed 42 --strategy hungarian
```

### 4. Run paired-seed benchmarking

```bash
python backend/run_experiment.py --benchmark --trials 30 --scenario normal
```

### 5. Start the FastAPI backend (production/demo mode — no `--reload`)

```bash
cd backend
uvicorn app.api.main:app --host 127.0.0.1 --port 8000
```

If `frontend/dist/` is built, FastAPI serves the interactive dashboard directly at `http://127.0.0.1:8000/`.

Endpoints:
- `GET /` (serves dashboard or API status JSON)
- `GET /health`
- `POST /experiments`
- `GET /experiments`
- `GET /experiments/{id}`
- `GET /experiments/{id}/frames`
- `GET /experiments/{id}/metrics`
- `GET /experiments/{id}/risk-map`
- `GET /benchmarks`
- `POST /benchmarks/run`

### 6. Reproducibility script

```bash
bash reproduce.sh
```

---

## Bonus Mission: THE BLACKOUT (Partial Observability)

Navigate to `#/blackout` in the dashboard or read [`documentation/blackout.md`](documentation/blackout.md) for the full technical write-up.

- **Leakage-safe loader**: strictly enforces `available_step <= cutoff_step` and blocks `calibration_truth.csv` for `BLIND01` / `BLIND02`.
- **Single-command offline reproduction** (uses defaults: `192` particles, `2` rollouts/particle):
  ```bash
  python backend/run_blackout.py all --seed 42
  python backend/generate_blackout_demo.py
  ```
- **CAL01 Strict Temporal Holdout** (trust prior & HGB+Platt calibrator fitted on steps `18, 30, 42` → tested on `54, 66`):
  - `affected_now`: Brier `0.1171`, **BSS `+0.509`**, **ROC-AUC `0.907`** *(primary strength: reconstruction)*
  - `burning_now`: Brier `0.0898`, BSS `-0.017`, ROC-AUC `0.680`
  - `new_affected_3`: Brier `0.0534`, BSS `+0.008`, ROC-AUC `0.695`
  - `new_affected_6`: Brier `0.0898`, BSS `+0.014`, ROC-AUC `0.721`
- **Closed-loop CAL01 containment (+60 min)**: `trust_aware_voi` saved **`19.35` cells/checkpoint** vs `0.84` cells for `no_trust_raw_sensors` (**`+18.51` cells / `+0.1851 km²`** net gain over raw sensors).
- **Submission CSV**: `results/blackout/submission_predictions.csv` (`40,960` rows, LF line endings, validated schema, 0 NaNs, 0 monotonicity violations).

Or via `Makefile`: `make inspect`, `make test`, `make demo`, `make benchmark`, `make api`, `make build`, `make clean`.

### 7. Start or build the React dashboard

```bash
cd frontend
npm install
npm run build   # outputs offline frontend/dist/
npm run dev     # optional Vite dev server
```

---

## Verified 100-Trial Held-Out Paired-Seed Results (`normal`, 12 h, seeds `5000–5099`)

Generated from `python backend/run_heldout_benchmark.py --trials 100 --base-seed 5000` (`results/metrics/benchmark_heldout_100t.json`):

| Strategy | Mean Burned Area (km²) | Growth-Rate Reduction | First Suppression (min) | Firebreaks | Full Containment |
|---|---:|---:|---:|---:|---:|
| `none` | `10.040 ± 1.867` (95% CI `[9.669, 10.410]`) | `0.00%` | `—` | `0.0` | `0/100` |
| `greedy` | `8.919 ± 2.173` (95% CI `[8.488, 9.350]`) | `11.16%` | `122.0` | `0.0` | `0/100` |
| `greedy_firebreak` | `6.760 ± 3.187` (95% CI `[6.127, 7.392]`) | `32.62%` | `101.3` | `12.6` | `6/100` |
| **`hungarian`** | **`5.519 ± 3.172`** (95% CI `[4.890, 6.148]`) | **`44.86%`** | **`98.6`** | **`33.8`** | **`10/100`** |

Paired Wilcoxon signed-rank tests (SciPy 1.18.0):
- `greedy vs none`: `-1.1208 km²` (`-11.16%`), `W/T/L = 81/0/19`, `p < 0.0001`
- `greedy_firebreak vs greedy`: `-2.1592 km²` (`-24.21%`), `W/T/L = 85/1/14`, `p < 0.0001`
- **`hungarian vs greedy_firebreak`**: **`-1.2407 km²`** (`-18.35%`, 95% CI `[-1.7383, -0.7431]`, Cohen's *d* = `-0.4948`), `W/T/L = 67/2/31`, **`p = 0.000005`**
- **`hungarian vs none`**: **`-4.5207 km²`** (`-45.03%`), `W/T/L = 98/0/2`, `p < 0.0001`

See [documentation/benchmarking.md](documentation/benchmarking.md) for the full 100-seed, 50-seed, and Holm-corrected confirmatory sensitivity results.

---

## Dataset Status & Known Limitations

- **No raw hackathon datasets** have been supplied in `datasets/raw/` yet. All current runs use clearly labelled `synthetic` terrain and fuel layers.
- The ignition risk overlay currently uses a transparent **environmental susceptibility heuristic** (`heuristic_pending_data`) until real historical wildfire ignition labels are provided for Logistic Regression / XGBoost training.
- See `documentation/limitations.md` for full modelling caveats.
