"""Honest audit script for THE BLACKOUT:
1. Prints ROC-AUC, PR-AUC, Brier, constant base-rate Brier, and Brier Skill Score (BSS)
   for every model and target in results/blackout/evaluation_cal01.json.
2. Runs a STRICT temporal holdout on CAL01:
     - Fit source-trust prior ONLY on checkpoints 18, 30, 42.
     - Fit isotonic calibrator ONLY on checkpoints 18, 30, 42.
     - Score on strictly future checkpoints 54, 66.
   Saves results to results/blackout/evaluation_cal01_strict_temporal.json.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Dict

import numpy as np
import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.blackout import GRID_SIZE, TARGETS
from app.blackout.baselines import baseline_persistence, baseline_thermal_only
from app.blackout.evaluation import compute_target_metrics
from app.blackout.forecaster import TargetCalibrator, enforce_forecast_consistency
from app.blackout.loader import BlackoutLoader
from app.blackout.spread_fit import load_spread_parameters
from run_blackout import _load_truth_by_ck, run_scenario_ensemble

DATA_DIR = REPO_ROOT / "datasets" / "blackout"
OUT_DIR = REPO_ROOT / "results" / "blackout"
PARAMS_PATH = REPO_ROOT / "config" / "blackout_params.json"


def print_bss_table() -> None:
    ev = json.loads((OUT_DIR / "evaluation_cal01.json").read_text(encoding="utf-8"))
    print("=== CAL01 (LOCO) FULL METRICS + BRIER SKILL SCORE vs CONSTANT BASE RATE ===")
    for m, d in sorted(ev["models"].items(), key=lambda kv: kv[1]["mean_brier"]):
        print(f"\nModel: {m}  (mean_brier={d['mean_brier']:.5f})")
        for t in TARGETS:
            o = d["overall"][t]
            p = o["positive_rate"]
            b_const = p * (1.0 - p)
            bss = 1.0 - (o["brier"] / b_const) if b_const > 0 else 0.0
            print(
                f"  {t:15s} base={p:.4f} b_const={b_const:.5f} brier={o['brier']:.5f} "
                f"BSS={bss:+.4f} ROC-AUC={o['roc_auc']:.4f} PR-AUC={o['pr_auc']:.4f} ECE={o['ece']:.4f}"
            )


def learn_trust_prior_on_subset(loader: BlackoutLoader, train_cks: tuple[int, ...]) -> Dict:
    truth = loader.get_calibration_truth("CAL01")
    matched = []
    for ck in train_cks:
        pkts = loader.get_visible_thermal_packets("CAL01", ck)
        recent = pkts[pkts["event_step"] >= ck - 2].copy()
        t_ck = truth[truth["cutoff_step"] == ck][["cell_idx", "burning_now", "affected_now"]]
        matched.append(recent.merge(t_ck, on="cell_idx", how="inner"))
    all_m = pd.concat(matched, ignore_index=True) if matched else pd.DataFrame()
    profiles = {}
    for src in ("DRONE_A", "DRONE_B", "GROUND_A", "SAT_A"):
        sub = all_m[all_m["source_id"] == src] if not all_m.empty else pd.DataFrame()
        if sub.empty:
            profiles[src] = {"base_trust": 0.5}
            continue
        err = sub["thermal_frac"].to_numpy(dtype=np.float64) - sub["burning_now"].to_numpy(dtype=np.float64)
        rmse = float(np.sqrt(np.mean(err ** 2)))
        out_rate = float(sub["was_outlier"].mean())
        profiles[src] = {"base_trust": round(float(np.clip(1.0 - 1.6 * rmse - 0.5 * out_rate, 0.15, 0.98)), 4)}
    return {"fitted_on_checkpoints": list(train_cks), "sources": profiles}


def run_strict_temporal_holdout() -> None:
    train_cks = (18, 30, 42)
    test_cks = (54, 66)

    loader = BlackoutLoader(DATA_DIR)
    params = load_spread_parameters(PARAMS_PATH)
    burnable = loader.get_terrain_grids()["burnable"]
    truth_by_ck = _load_truth_by_ck(loader)

    trust_prior = learn_trust_prior_on_subset(loader, train_cks)
    res = run_scenario_ensemble(loader, "CAL01", params, trust_prior, n_particles=96, seed=42)

    calibrator = TargetCalibrator(method="isotonic")
    for t in TARGETS:
        pkey = f"p_{t}"
        p_tr = np.concatenate([res["predictions"][c][pkey].reshape(-1) for c in train_cks])
        y_tr = np.concatenate([truth_by_ck[c][t].reshape(-1) for c in train_cks])
        calibrator.fit(t, p_tr, y_tr)

    # Evaluate ONLY on held-out future checkpoints 54, 66
    models = {
        "full_calibrated_strict": {},
        "full_uncalibrated": {},
        "baseline_thermal_only": {},
        "baseline_persistence": {},
    }
    for ck in test_cks:
        raw = res["predictions"][ck]
        models["full_uncalibrated"][ck] = raw
        pb, pa, pn3, pn6 = enforce_forecast_consistency(
            calibrator.transform("burning_now", raw["p_burning_now"]),
            calibrator.transform("affected_now", raw["p_affected_now"]),
            calibrator.transform("new_affected_3", raw["p_new_affected_3"]),
            calibrator.transform("new_affected_6", raw["p_new_affected_6"]),
            burnable,
        )
        models["full_calibrated_strict"][ck] = {
            "p_burning_now": pb,
            "p_affected_now": pa,
            "p_new_affected_3": pn3,
            "p_new_affected_6": pn6,
        }
        vis = loader.get_visible_thermal_packets("CAL01", ck)
        models["baseline_thermal_only"][ck] = baseline_thermal_only(vis, burnable, ck)
        models["baseline_persistence"][ck] = baseline_persistence(vis, burnable, ck)

    print("\n=== STRICT TEMPORAL HOLDOUT (fit on 18,30,42 -> test on 54,66) ===")
    report = {
        "train_checkpoints": list(train_cks),
        "test_checkpoints": list(test_cks),
        "note": "Spread coefficients fitted on core_reference/historical_transitions.csv (not CAL01). Trust prior and isotonic calibrator fitted ONLY on checkpoints 18, 30, 42.",
        "models": {},
    }
    for m_name, by_ck in models.items():
        ov = {}
        briers = []
        for t in TARGETS:
            pkey = f"p_{t}"
            y_all = np.concatenate([truth_by_ck[ck][t].reshape(-1) for ck in test_cks])
            p_all = np.concatenate([by_ck[ck][pkey].reshape(-1) for ck in test_cks])
            tm = compute_target_metrics(y_all, p_all)
            pr = tm["positive_rate"]
            b_const = pr * (1.0 - pr)
            tm["constant_brier"] = round(b_const, 5)
            tm["brier_skill_score"] = round(1.0 - tm["brier"] / b_const, 4) if b_const > 0 else 0.0
            ov[t] = tm
            briers.append(tm["brier"])
        mean_b = round(float(np.mean(briers)), 5)
        report["models"][m_name] = {"mean_brier": mean_b, "overall": ov}
        print(f"\nModel: {m_name}  (mean_brier={mean_b:.5f})")
        for t in TARGETS:
            o = ov[t]
            print(
                f"  {t:15s} base={o['positive_rate']:.4f} b_const={o['constant_brier']:.5f} "
                f"brier={o['brier']:.5f} BSS={o['brier_skill_score']:+.4f} "
                f"ROC-AUC={o['roc_auc']:.4f} PR-AUC={o['pr_auc']:.4f}"
            )

    (OUT_DIR / "evaluation_cal01_strict_temporal.json").write_text(json.dumps(report, indent=2), encoding="utf-8")


if __name__ == "__main__":
    print_bss_table()
    run_strict_temporal_holdout()
