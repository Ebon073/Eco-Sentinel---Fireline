# ECO SENTINEL — THE FIRELINE
## 3-Minute Live Hackathon Demo Script

**Live URL:** `http://127.0.0.1:8000/` (served offline by FastAPI from `frontend/dist/`)
**One-click start:** `.\start_demo.ps1`

---

### 1. Opening Hook (20s)
> "Eco Sentinel is an offline-capable autonomous wildfire simulation and containment intelligence platform. It combines a calibrated 64×64 cellular automaton, Monte Carlo spread prediction, depot-aware firefighting agents, firebreak construction, and risk-aware Hungarian optimisation — evaluated rigorously over 100 paired seeds (`5000–5099`)."

### 2. Show the Calibrated 64×64 Simulation Map & Dataset Integrity (30s)
- Point out the **6.4 × 6.4 km** terrain (100 m cells), the winding **non-fuel river/firebreak barrier**, **forest/shrub/grass/urban-interface** layers, and green **`D` water depots**.
- **Explicit Provenance Rule**: Point out that `datasets/raw/` is currently **EMPTY**. All terrain and ML sample files in `datasets/sample/` are strictly labelled `synthetic_sample` for pipeline verification and are **never** presented as real-world wildfire accuracy.

### 3. Switch Prediction Layers & Data & Models Diagnostics (30s)
- Click **Ignition Risk** — note the honest badge: *"Heuristic index (historical labels pending)"*.
- Click **Propagation P(burn)** — generated via Monte Carlo forward rollouts (distinct from ignition prediction).
- Click **Vulnerability** — combines `P(burn)` with ecological and infrastructure consequence values.
- In **Data & Models**, show the **Pipeline Verified (Synthetic)** banner, Precision–Recall curve, Calibration curve, Feature Ablation, and 9-region Spatial Generalization (`mean AUC 0.7073 ± 0.0533` on synthetic sample).

### 4. Side-by-Side Comparison: Greedy vs Hungarian (50s)
- Click **Compare Greedy vs Hungarian** in the top-right header (uses identical paired seed `42` and identical fire RNG stream).
- Hit **Play** (or **2× / 4×** speed) and highlight:
  - **Greedy** chases the nearest burning cell one at a time (blue paths).
  - **Hungarian** routes units via **A\* terrain cost** to build **3–5 cell firebreaks** perpendicular to the wind (yellow paths) ahead of the advancing front.
  - Units return to green **`D` depots** when low on water (`RETURNING_TO_DEPOT` → `REFILLING`).

### 5. Quantitative 100-Seed Held-Out Benchmark & Trade-Offs (35s)
- Open **Strategy Comparison** and **Analytics & Reports** (`normal`, 12 h, seeds `5000–5099`):
  - `none`: **10.040 km²** burned (95% CI `[9.669, 10.410]`)
  - `greedy`: **8.919 km²** burned (`19.4 ms` assignment)
  - `greedy_firebreak`: **6.760 km²** burned (`21.7 ms` assignment, `6/100` contained)
  - **`hungarian`**: **5.519 km²** burned (**-18.35%** vs `greedy_firebreak`, `p = 5e-06`, Cohen's *d* = `-0.495`, `10/100` contained; `4380.0 ms` assignment compute time).
- Highlight the **Optimization Trade-Off** scatter plots (Burned Area vs Assignment Time / Travel Distance / Utilisation) and the **Sensitivity & Robustness Stress Suite**.

### 6. Adaptability & Reproducibility (15s)
- Select **`hungarian_wind_shift_s42`** to show a 90° wind shift at step 12 with **`reaction_time_steps = 0`**.
- Mention `config/simulation.yaml` SHA-256 hashing (`ec8989e436543e0b`), **36/36 passing pytest tests**, and `datasets/sample/` demo files (`ignitions_sample.csv`, `ignitions_imbalanced_demo_sample.csv`, `weather_extreme_demo_sample.csv`).

---

### Backup Commands
```powershell
# Re-run 100-seed held-out benchmark (preserves 50-seed reference)
python backend/run_heldout_benchmark.py --trials 100 --base-seed 5000

# Run ML pipeline verification on imbalanced demo sample (explicitly synthetic, separate output)
python backend/train_ignition_model.py --data datasets/sample/ignitions_imbalanced_demo_sample.csv --time-col timestamp --cat-cols fuel_type --synthetic-verification --output results/metrics/ml_pipeline_imbalanced_demo.json

# Verify all 42 automated tests (including THE BLACKOUT leakage & schema guards)
Push-Location backend; python -m pytest tests -v -p no:cacheprovider; Pop-Location

# Reproduce THE BLACKOUT bonus mission end-to-end (offline, seeded, defaults: 192 particles, 2 rollouts)
python backend/run_blackout.py all --seed 42
python backend/generate_blackout_demo.py
```

---

## Bonus: 2-Minute THE BLACKOUT Demo Flow (`#/blackout`)

1. **Open `#/blackout` in the sidebar** — highlight the prominent **"Synthetic benchmark"** banner and the **Live API / Offline Snapshot** badge.
2. **Switch between `CAL01 (Labelled)`, `BLIND01 (Blind)`, and `BLIND02 (Blind)`** and scrub the cutoff step slider (`18 → 30 → 42 → 54 → 66`).
3. **Show the 4 synchronized 64×64 panels**:
   - **(a) Raw Visible Observations**: colour-coded by source (`DRONE_A`, `DRONE_B`, `GROUND_A`, `SAT_A`), hatched cells = missing coverage.
   - **(b) Reconstructed Fire State**: particle-filter `P(burning_now)` over `P(affected_now)`. Toggle **CAL01 Truth Overlay** on `CAL01` only (never exposed for blind scenarios).
   - **(c) Uncertainty / Entropy**: widens automatically on unobserved or conflicting cells.
   - **(d) New Spread (+30m / +60m)**: strictly `0` for already-affected/non-burnable cells and guaranteed `P(+60m) ≥ P(+30m)`.
4. **Show Online Source Trust & Wind Shift**: show how `DRONE_B` is down-weighted for higher RMSE/conflicts without using ground truth, and highlight the detected wind shifts.
5. **Show CAL01 Evaluation Verdict**: lead with the **strict temporal holdout (`18–42 → 54–66`)** — `affected_now` reconstruction achieves **BSS `+0.509` / ROC-AUC `0.907`**, while forward spread (`new_affected_3/6`) shows modest Brier skill (`+0.008` / `+0.014`) with positive ranking skill (`AUC 0.695 / 0.721`). In closed-loop containment (`+60 min`), the trust-aware planner saves **`19.35` cells/checkpoint** vs `0.84` cells for raw sensors.
6. **Point to the validated submission CSV**: `results/blackout/submission_predictions.csv` (`40,960` rows, 0 NaNs, 0 monotonicity violations).

---

### Likely Judge Questions — Crisp Answers
- **Why is Hungarian slower to plan?** Because it runs Monte Carlo spread rollouts to estimate counterfactual area saved per candidate firebreak before solving the linear sum assignment (~4.4 s vs ~22 ms for greedy+firebreak on the main 100-seed benchmark).
- **How do you prevent future data from leaking in?** One central gate (`BlackoutLoader.get_visible_thermal_packets` / `get_visible_weather_packets`) asserts `available_step <= cutoff_step` and `event_step <= cutoff_step` on every call; requesting `calibration_truth.csv` for any blind scenario raises `PermissionError`. Verified by `test_leakage_guard_rejects_future_packets_and_blind_truth`.
- **How strong is the forward forecast?** Reconstruction (`affected_now`) is very strong (`BSS +0.50` to `+0.65`), while rare 30–60 min forward spread (`new_affected_3`, `new_affected_6`) has modest Brier Skill Score on strict future holdout (`checkpoints 18–42 → 54–66`) but clear ranking skill (`ROC-AUC`) over persistence and thermal-only baselines. Exact numbers are shown right on `#/blackout`.

### Synthetic vs Real Data Slide Summary
- **Synthetic (this repo):** Eco Sentinel 64×64 terrain/weather/suppression simulation, `datasets/sample/` ML verification CSVs, and **THE BLACKOUT** (`CAL01`, `BLIND01`, `BLIND02`).
- **Real (external handoff metadata only — `THE_FIRELINE_HANDOFF.json`):** Nilgiris district (Tamil Nadu, India) 2018–2021 satellite hotspots (NASA FIRMS, 1,535 rows ending `2021-05-11`), Copernicus GLO-30 DEM, ESA WorldCover 2021, and ERA5-Land daily weather. Raw files and trained `.joblib` model are **not** bundled in this repo, so no Nilgiris scores are integrated or claimed here.
