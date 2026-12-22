# ECO SENTINEL — Submission README

**Project:** Eco Sentinel — The Fireline (with bonus mission **THE BLACKOUT: Resilient Wildfire Intelligence Under Partial Observability**)

> **Synthetic Benchmark Notice:** All simulation, sample ML, and Blackout datasets (`CAL01`, `BLIND01`, `BLIND02`) in this package are **synthetic benchmarks**. None of the reported scores claim real-world wildfire prediction accuracy.

---

## 1. Quick Start & Reproduction

### Install (core only — recommended)
```bash
pip install -r backend/requirements-core.txt
```
Optional geospatial extras (`geopandas`, `rasterio`, `shapely`, `netCDF4`, `xarray`) are separated into `backend/requirements-optional.txt` and are **not** required to run THE BLACKOUT or the main simulation.

### Reproduce THE BLACKOUT end-to-end (fully offline)
```bash
python backend/run_blackout.py all --seed 42
python backend/generate_blackout_demo.py
```
Uses defaults: **`192` particles**, **`2` rollouts per particle**, seed **`42`**. A full `all` run takes about **3 minutes** on a laptop CPU (about **5–7 s** per blind checkpoint).

### Run tests
```bash
# Backend (44 tests including leakage guard, trust alignment, A* planner & strict schema mutations)
cd backend && python -m pytest tests -q -p no:cacheprovider

# Frontend (build + 12 Vitest tests)
cd frontend && npm run build && npm test
```

---

## 2. Key Outputs

| Path | Description |
|---|---|
| `results/blackout/submission_predictions.csv` | **40,960 rows** (`BLIND01` & `BLIND02` × checkpoints `18, 30, 42, 54, 66` × `4,096` cells), UTF-8, LF line endings, 0 NaNs, 0 monotonicity/bound violations. SHA-256: `4f372c700afc8260a3f720f5d083c5475c42248a54a18e5b4b6757313745acc7`. |
| `results/blackout/submission_validation.json` | Strict schema validation summary (relative path, LF, row count, valid flag, runtimes). |
| `results/blackout/evaluation_cal01.json` | LOCO evaluation, strict temporal holdout (with bootstrap 95% CIs), and closed-loop containment metrics. |
| `results/blackout/evaluation_cal01_strict_temporal.json` | Strict future-checkpoint holdout (`18, 30, 42 → 54, 66`). |
| `results/blackout/closed_loop_cal01.json` | Closed-loop paired simulator containment evaluation (+60 min, terrain-aware A* + cooldown). |
| `results/blackout/data_quality_report.{json,md}` | Before/after cleaning counts for all Blackout datasets. |
| `documentation/blackout.md` | Full dataset-to-module map, Round-2 hardening, before/after table, and honest limitations. |
| `blackout_input/` | Original brief PDF and raw dataset zip supplied for THE BLACKOUT. |

---

## 3. Honest Headline Results (`CAL01`, Synthetic Benchmark)

### Strict Temporal Holdout (trust prior, calibrator & shrinkage fitted on steps `18, 30, 42` → tested on `54, 66`)

| Target | Brier [95% CI] | BSS [95% CI] | ROC-AUC | PR-AUC | Interpretation |
|---|---:|---:|---:|---:|---|
| `affected_now` | 0.11691 `[0.1130, 0.1208]` | **+0.5095** `[+0.491, +0.525]` | **0.9098** | **0.9251** | **Primary strength:** hidden-state reconstruction |
| `burning_now` | 0.08608 `[0.0814, 0.0915]` | **+0.0253** `[+0.009, +0.042]` | **0.6848** | **0.1940** | Modest positive skill with inner-CV shrinkage |
| `new_affected_3` | 0.05279 `[0.0483, 0.0573]` | **+0.0200** `[+0.010, +0.029]` | **0.6939** | **0.1103** | Modest Brier skill on rare +30 min spread |
| `new_affected_6` | 0.08824 `[0.0832, 0.0925]` | **+0.0319** `[+0.012, +0.049]` | **0.7143** | **0.2108** | Modest Brier skill; clear ranking gain over baselines |

*Leave-one-checkpoint-out (`LOCO`) mean Brier is `0.06264` (`affected_now` BSS `+0.644`), which is optimistic compared with the strict future-checkpoint holdout above.*

### Closed-Loop Containment (`CAL01`, +60 min, terrain-aware A* + cross-checkpoint cooldown)
- **`trust_aware_voi` saved vs `no_control`**: **`15.85` cells/checkpoint**.
- **`no_trust_raw_sensors` saved vs `no_control`**: **`0.07` cells/checkpoint**.
- **Net advantage over raw-sensor planning**: **`+15.78` cells (`+0.1578 km²`) per checkpoint**.

---

## 4. Known Limitations & Unconfirmed Items

- **Submission schema unconfirmed:** The 1-page participant PDF does not specify exact CSV column names or filename. Current columns are: `scenario_id,cutoff_step,cell_id,p_burning_now,p_affected_now,p_new_affected_3,p_new_affected_6`. **Confirm with organisers before final upload.**
- **Forward-spread skill is modest** on strict future holdout (`BSS +0.020` to `+0.032`); reconstruction (`affected_now`) carries most of the skill. Strict-holdout gains come mainly from calibration (base-rate shrinkage), ROC-AUC is essentially unchanged, and confidence intervals are bootstrapped over cells ignoring spatial correlation, so treat them as optimistic.
- **No real-world wildfire datasets bundled:** `THE_FIRELINE_HANDOFF.json` is a separate external metadata pack (not included in this package) documenting a Nilgiris district (2018–2021) baseline.
- **Manual browser check recommended** across all 7 pages (dark, High-Contrast, print/PDF, and 390px mobile width).
