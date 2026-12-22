# THE BLACKOUT — Resilient Wildfire Intelligence Under Partial Observability

> **Synthetic Benchmark Notice:** All datasets in `datasets/blackout/` are synthetic benchmark files supplied for the bonus mission. `CAL01` is labelled and used strictly for development, reliability profiling, and probability calibration. `BLIND01` and `BLIND02` are scored without ground truth.

## 1. Dataset-to-Module Map (All 10 Supplied Files)

| File | Consuming Module(s) | How Used |
|---|---|---|
| `scenario_catalog.csv` | `loader.py`, `submission.py` | Derives blind scenario IDs (`BLIND01`, `BLIND02`) dynamically (no hard-coded sets). |
| `checkpoints.csv` | `loader.py`, `run_blackout.py`, `submission.py` | Derives exact cutoff steps (`18, 30, 42, 54, 66`) per scenario. |
| `sensor_sources.csv` | `loader.py`, `trust.py`, API, UI | Attaches `sensor_type`, `thermal_units`, and `description` to source-trust reports and UI health cards. |
| `thermal_packets.csv` | `cleaning.py`, `loader.py`, `trust.py`, `state_estimator.py` | Deduplicated, converted to fraction, clipped/flagged; gated strictly by `available_step <= cutoff` and `event_step <= cutoff`. |
| `weather_packets.csv` | `cleaning.py`, `loader.py`, `weather_fusion.py` | Converted `km/h→m/s`, wrapped `>360°`, sentinels `<0°→NaN`; fused via IDW + circular `(sin, cos)` wind-shift detection. |
| `calibration_truth.csv` | `loader.py`, `trust.py`, `run_blackout.py` | Strictly **CAL01 only** (raises `PermissionError` for any blind scenario). Contains checkpoint steps `18, 30, 42, 54, 66` only. |
| `core_reference/terrain.csv` | `cleaning.py`, `loader.py`, `state_estimator.py`, `planner.py` | Deduplicated `4,186 → 4,096` cells, `ft→m`, `-999` fuel sentinels fixed, `rock` marked non-burnable. |
| `core_reference/resources.csv` | `loader.py`, `planner.py` | Supplies the 6 unchanged units (`speed_m_per_min`, `capacity_cells`, `cooldown_min`, `start_cell`). |
| `core_reference/weather.csv` | `cleaning.py` | Cleaned (`1,571 → 1,536` rows, 35 exact duplicates removed). **Intentionally NOT used as per-checkpoint observations** (no arrival timestamp) to prevent future weather leakage. |
| `core_reference/historical_transitions.csv` | `cleaning.py`, `spread_fit.py` | Cleaned (`12,120 → 12,000` rows, 120 exact duplicates removed). `scenario_id` holds **numeric group IDs `0–119`**, not mission scenario names. Fits logistic spread prior (`AUC 0.8328`, `Brier 0.1163`). |

## 2. Architecture & Hardening Summary (Round 2)

- **Temporal Trust Alignment (`trust.py`):** Because `calibration_truth.csv` contains checkpoint steps only (`18, 30, 42, 54, 66`), packets are aligned strictly to their exact `event_step` if truth exists there, or to a checkpoint within `MAX_ALIGNMENT_AGE_STEPS = 1`. Stale packets (`age > 1`) and future arrivals (`available_step > cutoff`) are excluded. Separate `burning_now` and `affected_now` RMSE/bias/correlation profiles are saved.
- **Strict Submission Validator (`submission.py`):** Dynamically verifies exact blind scenario set, checkpoint set per scenario, all `4,096` unique terrain `cell_id`s (`C####`), integer `cutoff_step`, finite numeric probabilities in `[0, 1]`, `p_burning_now <= p_affected_now`, `p_new_affected_3 <= p_new_affected_6`, and `p_new_affected_h <= 1 - p_affected_now` (tolerance `1e-6`).
- **Terrain-Aware Explainable Planner (`planner.py`):** Reuses `astar_path` from `app.agents.movement` with slope, fuel, rock barrier, and active-fire hazard traversal costs (`route_length_m >= straight_line_m`), tracks unit cooldown **across checkpoints**, skips unreachable/non-burnable targets, and outputs plain-language reasons with 95% intervals.
- **Inner-CV Base-Rate Shrinkage (`run_blackout.py`, `forecaster.py`):** Selects per-target shrinkage `alpha` strictly inside the CAL01 training checkpoints (`18, 30, 42`), never touching the test checkpoints (`54, 66`).

## 3. Before / After Evaluation (`CAL01`, Synthetic Benchmark)

### Strict Temporal Holdout (`[18, 30, 42] → [54, 66]`, bootstrap 95% CIs over cells)

| Target | Before Brier | **After Brier [95% CI]** | Before BSS | **After BSS [95% CI]** | After ROC-AUC | After PR-AUC | After ECE |
|---|---:|---:|---:|---:|---:|---:|---:|
| `affected_now` | 0.1171 | **0.11691** `[0.11297, 0.12084]` | +0.509 | **+0.5095** `[+0.4914, +0.5248]` | **0.9098** | **0.9251** | 0.0662 |
| `burning_now` | 0.0898 | **0.08608** `[0.08143, 0.09151]` | -0.017 | **+0.0253** `[+0.0088, +0.0415]` | **0.6848** | **0.1940** | 0.0389 |
| `new_affected_3` | 0.0534 | **0.05279** `[0.04833, 0.05729]` | +0.008 | **+0.0200** `[+0.0096, +0.0287]` | **0.6939** | **0.1103** | 0.0172 |
| `new_affected_6` | 0.0898 | **0.08824** `[0.08320, 0.09248]` | +0.014 | **+0.0319** `[+0.0122, +0.0493]` | **0.7143** | **0.2108** | 0.0428 |

*Mean strict Brier improved from **`0.08754` → `0.08600`**. Inner-CV selected shrinkage: `burning_now=0.30`, `affected_now=0.15`, `new_affected_3=0.30`, `new_affected_6=0.15`.*

### Leave-One-Checkpoint-Out (`LOCO`, optimistic reference)
- Mean Brier improved **`0.06283` → `0.06264`** (`burning=0.0607` BSS `+0.074`, `affected=0.0797` BSS `+0.644`, `+30m=0.0405` BSS `+0.032`, `+60m=0.0697` BSS `+0.081`).

### Closed-Loop Containment (`CAL01`, +60 min simulator rollouts)
- **Before (straight-line, no cross-checkpoint cooldown):** `trust_aware_voi` saved `19.35` cells vs `0.84` cells for `no_trust_raw_sensors` (`+18.51` cells).
- **After (terrain-aware A* + cross-checkpoint cooldown):** `trust_aware_voi` saved **`15.85` cells/checkpoint** vs **`0.07` cells** for `no_trust_raw_sensors` (**`+15.78` cells / `+0.1578 km²`** net gain over raw sensors).

## 4. Runtime & Reproduction

```bash
python backend/run_blackout.py all --seed 42
python backend/generate_blackout_demo.py
```
- Full `all` run takes about **3 minutes** on a laptop CPU (about **5–7 s** per blind checkpoint).
- `BLIND01` checkpoint runtimes: `4.65–4.97 s`
- `BLIND02` checkpoint runtimes: `3.51–5.16 s`
- Submission CSV: `results/blackout/submission_predictions.csv` (`40,960` rows, LF line endings, `valid=True`)

## 5. Honest Limitations

- **Synthetic benchmark:** Metrics demonstrate pipeline correctness under partial observability, not real-world wildfire accuracy.
- **Forward-spread skill is modest:** Reconstruction (`affected_now`, BSS `+0.5095`) is the primary strength; rare +30m/+60m forward spread remains modest (`BSS +0.0200 / +0.0319`). Strict-holdout gains come mainly from calibration (base-rate shrinkage), ROC-AUC is essentially unchanged, and confidence intervals are bootstrapped over cells ignoring spatial correlation, so treat them as optimistic.
- **Simulator-based closed-loop:** Closed-loop containment savings are measured inside the synthetic simulator rather than field operations.
- **Truth resolution:** `calibration_truth.csv` provides labels only at checkpoint steps (`18, 30, 42, 54, 66`); aligning packets within `max_age=1` trades a small sample size reduction for lower temporal mismatch.
- **Exact organiser submission schema** (`filename` and column names) is not specified in the 1-page PDF brief and must be confirmed before final upload.
- **External real-world handoff (`THE_FIRELINE_HANDOFF.json`, not included in this package):** Separate metadata pack documenting a Nilgiris district (2018–2021) baseline.
