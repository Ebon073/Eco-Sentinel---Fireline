"""CLI runner for THE BLACKOUT bonus mission.

Commands:
  python backend/run_blackout.py clean
  python backend/run_blackout.py fit
  python backend/run_blackout.py evaluate-cal
  python backend/run_blackout.py run-blind
  python backend/run_blackout.py write-submission
  python backend/run_blackout.py all
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Tuple

import numpy as np

BACKEND_DIR = Path(__file__).resolve().parent
REPO_ROOT = BACKEND_DIR.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.blackout import GRID_SIZE, INITIAL_IGNITION_CELL, TARGETS
from app.blackout.baselines import baseline_persistence, baseline_thermal_only
from app.blackout.cleaning import run_all_cleaning
from app.blackout.closed_loop import evaluate_closed_loop_cal01
from app.blackout.evaluation import compute_target_metrics, evaluate_predictions_vs_truth
from app.blackout.forecaster import (
    TargetCalibrator,
    build_calibrator_features,
    enforce_forecast_consistency,
    forecast_horizons,
)
from app.blackout.loader import BlackoutLoader
from app.blackout.planner import plan_containment
from app.blackout.spread_fit import fit_spread_parameters, load_spread_parameters
from app.blackout.state_estimator import (
    aggregate_thermal_observations,
    assimilate_observations,
    compute_neighbor_spread_probs,
    estimate_state_probs,
    init_ensemble,
    step_ensemble,
    summarize_raw_observations,
    systematic_resample,
)
from app.blackout.submission import write_submission
from app.blackout.trust import compute_checkpoint_trust, learn_source_reliability
from app.blackout.weather_fusion import fuse_weather_timeline

DATA_DIR = REPO_ROOT / "datasets" / "blackout"
OUT_DIR = REPO_ROOT / "results" / "blackout"
PARAMS_PATH = REPO_ROOT / "config" / "blackout_params.json"
TRUST_PRIOR_PATH = REPO_ROOT / "config" / "blackout_trust_prior.json"
CALIBRATION_CONFIG_PATH = REPO_ROOT / "config" / "blackout_calibration.json"


def _write_json_lf(path: Path, data: Any, indent: int | None = 2) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(data, indent=indent) + "\n"
    path.write_text(text, encoding="utf-8", newline="\n")


def _round_grid(arr: np.ndarray, decimals: int = 3) -> List[List[float]]:
    return np.round(arr, decimals).tolist()


def run_scenario_ensemble(
    loader: BlackoutLoader,
    scenario_id: str,
    params: Dict[str, Any],
    trust_prior: Dict[str, Any],
    n_particles: int = 192,
    n_rollouts_per_particle: int = 2,
    seed: int = 42,
    use_trust: bool = True,
    use_weather_fusion: bool = True,
    use_assimilation: bool = True,
    spread_scale: float = 1.0,
    burn_duration_mean: float = 10.0,
    use_astar: bool = True,
) -> Dict[str, Any]:
    """Run the ensemble filter strictly step-by-step across all checkpoints of one scenario.

    NEVER accesses calibration_truth.csv.
    """
    rng = np.random.default_rng(seed)
    terrain = loader.get_terrain_grids()
    burnable = terrain["burnable"]
    checkpoints = loader.get_checkpoints(scenario_id)

    states, burn_age, weights = init_ensemble(n_particles, INITIAL_IGNITION_CELL)
    cur_step = 0

    preds: Dict[int, Dict[str, np.ndarray]] = {}
    trust_by_ck: Dict[int, Dict[str, Any]] = {}
    weather_by_ck: Dict[int, Dict[str, Any]] = {}
    raw_obs_by_ck: Dict[int, Dict[str, Any]] = {}
    obs_mean_by_ck: Dict[int, np.ndarray] = {}
    obs_weight_by_ck: Dict[int, np.ndarray] = {}
    latest_age_by_ck: Dict[int, np.ndarray] = {}
    coverage_by_ck: Dict[int, np.ndarray] = {}
    plans_by_ck: Dict[int, Dict[str, Any]] = {}
    entropy_by_ck: Dict[int, np.ndarray] = {}
    runtimes: Dict[int, float] = {}
    ess_by_ck: Dict[int, float] = {}

    # Track unit cooldown across checkpoints (A6)
    unit_ready_steps: Dict[str, int] = {}

    for ck in checkpoints:
        t0 = time.perf_counter()
        # Leakage-safe gates: strictly available_step <= ck AND event_step <= ck
        vis_th = loader.get_visible_thermal_packets(scenario_id, ck)
        vis_wx = loader.get_visible_weather_packets(scenario_id, ck)

        # Weather fusion (IDW + circular mean + wind-shift detection)
        wx_info = fuse_weather_timeline(vis_wx, ck)
        weather_by_ck[ck] = wx_info

        # Advance ensemble from cur_step -> ck using visible time-varying weather (reflects wind shifts)
        for step in range(cur_step, ck):
            if use_weather_fusion and step < len(wx_info["timeline"]):
                ws = float(wx_info["timeline"][step]["wind_speed_mps"])
                wd = float(wx_info["timeline"][step]["wind_from_deg"])
            else:
                ws = 7.0
                wd = 75.0
            sp = compute_neighbor_spread_probs(terrain, params, ws, wd, spread_scale=spread_scale)
            states, burn_age = step_ensemble(states, burn_age, sp, rng, burn_duration_mean=burn_duration_mean)
        cur_step = ck

        sim_burn_prior = np.sum(weights[:, None, None] * (states == 1), axis=0)

        if use_trust:
            trust_info = compute_checkpoint_trust(
                vis_th, trust_prior["sources"], ck, sim_burn_prob=sim_burn_prior
            )
            trust_scores = {s: float(info["trust"]) for s, info in trust_info["sources"].items()}
        else:
            trust_info = compute_checkpoint_trust(
                vis_th, trust_prior["sources"], ck, sim_burn_prob=None
            )
            trust_scores = {s: 0.70 for s in ("DRONE_A", "DRONE_B", "GROUND_A", "SAT_A")}
        trust_by_ck[ck] = trust_info

        obs_agg = aggregate_thermal_observations(vis_th, trust_scores, ck)
        obs_mean_by_ck[ck] = obs_agg["obs_mean"]
        obs_weight_by_ck[ck] = obs_agg["obs_weight"]
        latest_age_by_ck[ck] = obs_agg["latest_age"]
        coverage_by_ck[ck] = (obs_agg["obs_weight"] > 0.05).astype(np.float64)

        if use_assimilation:
            weights, ess, _ = assimilate_observations(states, weights, obs_agg, burn_duration_mean=burn_duration_mean)
            if ess < 0.45 * n_particles:
                states, burn_age, weights = systematic_resample(states, burn_age, weights, rng)
        else:
            ess = float(1.0 / np.sum(weights ** 2))
        ess_by_ck[ck] = round(ess, 1)

        est = estimate_state_probs(
            states, weights, obs_agg=obs_agg if use_assimilation else None, use_obs_blend=use_assimilation
        )

        # Forecast horizons +3 and +6 steps using latest fused wind (captures wind shift)
        latest_wx = wx_info["latest"]
        ws_f = float(latest_wx["wind_speed_mps"]) if use_weather_fusion else 7.0
        wd_f = float(latest_wx["wind_from_deg"]) if use_weather_fusion else 75.0
        fc = forecast_horizons(
            states, burn_age, weights, terrain, params, ws_f, wd_f, rng,
            spread_scale=spread_scale,
            burn_duration_mean=burn_duration_mean,
            n_rollouts_per_particle=n_rollouts_per_particle,
        )

        pb, pa, pn3, pn6 = enforce_forecast_consistency(
            est["p_burning_now"], est["p_affected_now"], fc["p_new_affected_3"], fc["p_new_affected_6"], burnable
        )
        preds[ck] = {
            "p_burning_now": pb,
            "p_affected_now": pa,
            "p_new_affected_3": pn3,
            "p_new_affected_6": pn6,
        }
        entropy_by_ck[ck] = est["entropy"]
        raw_obs_by_ck[ck] = summarize_raw_observations(vis_th, ck)

        # Terrain-aware explainable containment plan (A* + cooldown across checkpoints)
        plan = plan_containment(
            loader.resources,
            pb,
            pn6,
            est["entropy"],
            obs_agg["obs_mean"],
            burnable,
            ck,
            terrain=terrain,
            unit_ready_steps=unit_ready_steps,
            use_astar=use_astar,
        )
        unit_ready_steps = plan["trust_aware"].get("updated_ready_steps", unit_ready_steps)
        plans_by_ck[ck] = plan
        runtimes[ck] = round(time.perf_counter() - t0, 3)

    return {
        "scenario_id": scenario_id,
        "predictions": preds,
        "entropy": entropy_by_ck,
        "obs_mean": obs_mean_by_ck,
        "obs_weight": obs_weight_by_ck,
        "latest_age": latest_age_by_ck,
        "coverage": coverage_by_ck,
        "trust": trust_by_ck,
        "weather": weather_by_ck,
        "raw_obs": raw_obs_by_ck,
        "plans": plans_by_ck,
        "runtimes_sec": runtimes,
        "ess": ess_by_ck,
    }


def _cal_feats_for_ck(
    res: Dict[str, Any],
    terrain: Dict[str, np.ndarray],
    ck: int,
    target: str,
) -> np.ndarray:
    pred = res["predictions"][ck]
    wx = res["weather"][ck]["latest"]
    return build_calibrator_features(
        p_target=pred[f"p_{target}"],
        p_burn=pred["p_burning_now"],
        p_aff=pred["p_affected_now"],
        entropy=res["entropy"][ck],
        obs_mean=res["obs_mean"][ck],
        terrain=terrain,
        wind_speed_mps=float(wx["wind_speed_mps"]),
        wind_from_deg=float(wx["wind_from_deg"]),
        cutoff_step=ck,
        obs_weight=res["obs_weight"][ck],
        latest_age=res["latest_age"][ck],
    )


def _select_inner_cv_shrinkage(
    res: Dict[str, Any],
    truth_by_ck: Dict[int, Dict[str, np.ndarray]],
    terrain: Dict[str, np.ndarray],
    train_cks: List[int],
    target: str,
) -> float:
    """Select base-rate shrinkage alpha strictly inside train_cks (never touches test cks)."""
    pkey = f"p_{target}"
    alphas = (0.0, 0.15, 0.30, 0.50, 0.70, 0.85, 1.0)
    best_a = 0.0
    best_brier = float("inf")
    if len(train_cks) < 2:
        return 0.0

    # Collect out-of-fold predictions across train_cks
    oof_p: List[np.ndarray] = []
    oof_y: List[np.ndarray] = []
    for ck_val in train_cks:
        tr_sub = [c for c in train_cks if c != ck_val]
        cal = TargetCalibrator(method="hgb_platt")
        p_tr = np.concatenate([res["predictions"][c][pkey].reshape(-1) for c in tr_sub])
        y_tr = np.concatenate([truth_by_ck[c][target].reshape(-1) for c in tr_sub])
        X_tr = np.vstack([_cal_feats_for_ck(res, terrain, c, target) for c in tr_sub])
        cal.fit(target, p_tr, y_tr, X_extra=X_tr, shrinkage_alpha=0.0)
        X_va = _cal_feats_for_ck(res, terrain, ck_val, target)
        oof_p.append(cal.transform(target, res["predictions"][ck_val][pkey], X_extra=X_va).reshape(-1))
        oof_y.append(truth_by_ck[ck_val][target].reshape(-1))

    p_all = np.concatenate(oof_p)
    y_all = np.concatenate(oof_y)
    br = float(np.mean(y_all))
    for a in alphas:
        blended = (1.0 - a) * p_all + a * br
        brier = float(np.mean((blended - y_all) ** 2))
        if brier < best_brier:
            best_brier = brier
            best_a = a
    return best_a


def _build_conflicts_timeline(res: Dict[str, Any]) -> Dict[str, Any]:
    """Build per-checkpoint timeline of conflicts, wind shifts & coverage loss for UI/API."""
    events: List[Dict[str, Any]] = []
    for ck in sorted(res["predictions"].keys()):
        tr = res["trust"][ck]
        wx = res["weather"][ck]
        cov_pct = round(float(np.mean(res["coverage"][ck])) * 100.0, 1)
        pairwise = tr.get("pairwise_conflicts", {})
        total_conf = int(sum(pairwise.values()))
        trust_drops = {
            s: round(float(info.get("trust_delta", 0.0)), 4)
            for s, info in tr["sources"].items()
            if float(info.get("trust_delta", 0.0)) < -0.01
        }
        recent_shifts = [sh for sh in wx.get("shifts", []) if sh["step"] <= ck]
        events.append({
            "cutoff_step": ck,
            "minute": ck * 10,
            "total_conflicts": total_conf,
            "pairwise_conflicts": pairwise,
            "conflict_cells": tr.get("conflict_cells", [])[:25],
            "trust_drops": trust_drops,
            "coverage_pct": cov_pct,
            "wind_shifts": recent_shifts,
        })
    return {"scenario_id": res["scenario_id"], "events": events}


def _save_scenario_cache(
    res: Dict[str, Any],
    truth_by_ck: Dict[int, Dict[str, np.ndarray]] | None = None,
) -> None:
    sc = res["scenario_id"]
    sc_dir = OUT_DIR / "scenarios" / sc
    sc_dir.mkdir(parents=True, exist_ok=True)

    meta = {
        "scenario_id": sc,
        "has_truth": sc == "CAL01" and truth_by_ck is not None,
        "checkpoints": sorted(res["predictions"].keys()),
        "runtimes_sec": res["runtimes_sec"],
        "ess": res["ess"],
    }
    _write_json_lf(sc_dir / "meta.json", meta)
    _write_json_lf(sc_dir / "conflicts_timeline.json", _build_conflicts_timeline(res))

    for ck in sorted(res["predictions"].keys()):
        pred = res["predictions"][ck]
        payload: Dict[str, Any] = {
            "scenario_id": sc,
            "cutoff_step": ck,
            "grid_size": GRID_SIZE,
            "runtime_sec": res["runtimes_sec"][ck],
            "ess": res["ess"][ck],
            "coverage_pct": round(float(np.mean(res["coverage"][ck])) * 100.0, 1),
            "p_burning_now": _round_grid(pred["p_burning_now"]),
            "p_affected_now": _round_grid(pred["p_affected_now"]),
            "p_new_affected_3": _round_grid(pred["p_new_affected_3"]),
            "p_new_affected_6": _round_grid(pred["p_new_affected_6"]),
            "entropy": _round_grid(res["entropy"][ck]),
            "coverage": res["coverage"][ck].astype(int).tolist(),
            "raw_obs": res["raw_obs"][ck],
        }
        # Only CAL01 may ever carry ground truth!
        if sc == "CAL01" and truth_by_ck is not None and ck in truth_by_ck:
            t = truth_by_ck[ck]
            payload["truth"] = {
                "burning_now": t["burning_now"].astype(int).tolist(),
                "affected_now": t["affected_now"].astype(int).tolist(),
                "new_affected_3": t["new_affected_3"].astype(int).tolist(),
                "new_affected_6": t["new_affected_6"].astype(int).tolist(),
            }
        _write_json_lf(sc_dir / f"state_ck{ck}.json", payload, indent=None)
        _write_json_lf(sc_dir / f"trust_ck{ck}.json", res["trust"][ck])
        _write_json_lf(sc_dir / f"weather_ck{ck}.json", res["weather"][ck])
        _write_json_lf(sc_dir / f"plan_ck{ck}.json", res["plans"][ck])


def _load_truth_by_ck(loader: BlackoutLoader) -> Dict[int, Dict[str, np.ndarray]]:
    tdf = loader.get_calibration_truth("CAL01")
    out: Dict[int, Dict[str, np.ndarray]] = {}
    for ck in loader.get_checkpoints("CAL01"):
        sub = tdf[tdf["cutoff_step"] == ck].sort_values("cell_idx")
        out[ck] = {
            target: sub[target].to_numpy(dtype=np.float64).reshape(GRID_SIZE, GRID_SIZE)
            for target in TARGETS
        }
    return out


def cmd_clean() -> None:
    rep = run_all_cleaning(DATA_DIR, OUT_DIR)
    # Normalize JSON line endings to LF
    dq_path = OUT_DIR / "data_quality_report.json"
    if dq_path.exists():
        dq_path.write_bytes(dq_path.read_bytes().replace(b"\r\n", b"\n"))
    print(f"[clean] terrain={rep['terrain']['clean_rows']} rows, "
          f"thermal={rep['thermal_packets']['clean_rows']} rows (dups removed={rep['thermal_packets']['duplicate_packet_ids_removed']}), "
          f"weather={rep['weather_packets']['clean_rows']} rows, "
          f"ref_wx={rep['core_reference_weather']['clean_rows']} rows, "
          f"hist={rep['historical_transitions']['clean_rows']} rows")


def cmd_fit() -> None:
    loader = BlackoutLoader(DATA_DIR)
    params = fit_spread_parameters(loader, PARAMS_PATH)
    trust_prior = learn_source_reliability(loader)
    _write_json_lf(TRUST_PRIOR_PATH, trust_prior)
    print(f"[fit] historical_transitions AUC={params['train_roc_auc']} Brier={params['train_brier']}")
    for s, info in trust_prior["sources"].items():
        print(
            f"  source {s} ({info['sensor_type']}): base_trust={info['base_trust']} "
            f"n={info['n_matched']} mean_age={info['mean_age_steps']} "
            f"rmse_burn={info['rmse_vs_burning']} rmse_aff={info['rmse_vs_affected']}"
        )


def cmd_evaluate_cal(n_particles: int = 192, rollouts: int = 2, seed: int = 42) -> Tuple[TargetCalibrator, Dict[str, Any]]:
    loader = BlackoutLoader(DATA_DIR)
    cal_cks = loader.get_checkpoints("CAL01")
    params = load_spread_parameters(PARAMS_PATH)
    trust_prior = json.loads(TRUST_PRIOR_PATH.read_text(encoding="utf-8"))
    terrain = loader.get_terrain_grids()
    burnable = terrain["burnable"]
    truth_by_ck = _load_truth_by_ck(loader)

    full_res = run_scenario_ensemble(
        loader, "CAL01", params, trust_prior,
        n_particles=n_particles, n_rollouts_per_particle=rollouts, seed=seed,
    )
    persist_preds = {
        ck: baseline_persistence(loader.get_visible_thermal_packets("CAL01", ck), burnable, ck)
        for ck in cal_cks
    }
    thermal_preds = {
        ck: baseline_thermal_only(loader.get_visible_thermal_packets("CAL01", ck), burnable, ck)
        for ck in cal_cks
    }
    sim_only_res = run_scenario_ensemble(
        loader, "CAL01", params, trust_prior,
        n_particles=n_particles, n_rollouts_per_particle=rollouts, seed=seed, use_assimilation=False,
    )
    no_trust_res = run_scenario_ensemble(
        loader, "CAL01", params, trust_prior,
        n_particles=n_particles, n_rollouts_per_particle=rollouts, seed=seed, use_trust=False,
    )

    # Leave-one-checkpoint-out HGB+Platt feature calibration
    full_cal_preds: Dict[int, Dict[str, np.ndarray]] = {ck: {} for ck in cal_cks}
    for ck_val in cal_cks:
        train_cks = [c for c in cal_cks if c != ck_val]
        tmp_cal = TargetCalibrator(method="hgb_platt")
        for target in TARGETS:
            pkey = f"p_{target}"
            p_tr = np.concatenate([full_res["predictions"][c][pkey].reshape(-1) for c in train_cks])
            y_tr = np.concatenate([truth_by_ck[c][target].reshape(-1) for c in train_cks])
            X_tr = np.vstack([_cal_feats_for_ck(full_res, terrain, c, target) for c in train_cks])
            tmp_cal.fit(target, p_tr, y_tr, X_extra=X_tr, shrinkage_alpha=0.0)
            X_va = _cal_feats_for_ck(full_res, terrain, ck_val, target)
            full_cal_preds[ck_val][pkey] = tmp_cal.transform(target, full_res["predictions"][ck_val][pkey], X_extra=X_va)
        pb, pa, pn3, pn6 = enforce_forecast_consistency(
            full_cal_preds[ck_val]["p_burning_now"],
            full_cal_preds[ck_val]["p_affected_now"],
            full_cal_preds[ck_val]["p_new_affected_3"],
            full_cal_preds[ck_val]["p_new_affected_6"],
            burnable,
        )
        full_cal_preds[ck_val] = {
            "p_burning_now": pb,
            "p_affected_now": pa,
            "p_new_affected_3": pn3,
            "p_new_affected_6": pn6,
        }

    # Strict temporal holdout: trust prior + calibrator + inner-CV shrinkage fitted ONLY on first 3 checkpoints -> tested on last 2
    train_s = cal_cks[:3]
    test_s = cal_cks[3:]
    trust_s = learn_source_reliability(loader, checkpoints=train_s)
    res_s = run_scenario_ensemble(
        loader, "CAL01", params, trust_s,
        n_particles=n_particles, n_rollouts_per_particle=rollouts, seed=seed,
    )
    selected_shrinkage: Dict[str, float] = {}
    cal_s = TargetCalibrator(method="hgb_platt")
    for target in TARGETS:
        alpha = _select_inner_cv_shrinkage(res_s, truth_by_ck, terrain, train_s, target)
        selected_shrinkage[target] = alpha
        pkey = f"p_{target}"
        p_tr = np.concatenate([res_s["predictions"][c][pkey].reshape(-1) for c in train_s])
        y_tr = np.concatenate([truth_by_ck[c][target].reshape(-1) for c in train_s])
        X_tr = np.vstack([_cal_feats_for_ck(res_s, terrain, c, target) for c in train_s])
        cal_s.fit(target, p_tr, y_tr, X_extra=X_tr, shrinkage_alpha=alpha)

    strict_models: Dict[str, Dict[int, Dict[str, np.ndarray]]] = {
        "full_calibrated_strict": {},
        "full_uncalibrated": {},
        "baseline_thermal_only": {},
        "baseline_persistence": {},
    }
    for ck in test_s:
        raw = res_s["predictions"][ck]
        strict_models["full_uncalibrated"][ck] = raw
        pb = cal_s.transform("burning_now", raw["p_burning_now"], X_extra=_cal_feats_for_ck(res_s, terrain, ck, "burning_now"))
        pa = cal_s.transform("affected_now", raw["p_affected_now"], X_extra=_cal_feats_for_ck(res_s, terrain, ck, "affected_now"))
        pn3 = cal_s.transform("new_affected_3", raw["p_new_affected_3"], X_extra=_cal_feats_for_ck(res_s, terrain, ck, "new_affected_3"))
        pn6 = cal_s.transform("new_affected_6", raw["p_new_affected_6"], X_extra=_cal_feats_for_ck(res_s, terrain, ck, "new_affected_6"))
        pb, pa, pn3, pn6 = enforce_forecast_consistency(pb, pa, pn3, pn6, burnable)
        strict_models["full_calibrated_strict"][ck] = {
            "p_burning_now": pb, "p_affected_now": pa, "p_new_affected_3": pn3, "p_new_affected_6": pn6
        }
        strict_models["baseline_thermal_only"][ck] = thermal_preds[ck]
        strict_models["baseline_persistence"][ck] = persist_preds[ck]

    strict_report: Dict[str, Any] = {
        "train_checkpoints": list(train_s),
        "test_checkpoints": list(test_s),
        "calibration_method": "hgb_platt_spatial_features_inner_cv_shrinkage",
        "selected_shrinkage": selected_shrinkage,
        "models": {},
    }
    for m_name, by_ck in strict_models.items():
        ov = {}
        per_ck = {}
        briers = []
        for t in TARGETS:
            pkey = f"p_{t}"
            y_all = np.concatenate([truth_by_ck[ck][t].reshape(-1) for ck in test_s])
            p_all = np.concatenate([by_ck[ck][pkey].reshape(-1) for ck in test_s])
            tm = compute_target_metrics(y_all, p_all, n_bootstrap=200)
            ov[t] = tm
            briers.append(float(tm["brier"]))
        for ck in test_s:
            per_ck[str(ck)] = {
                t: compute_target_metrics(truth_by_ck[ck][t], by_ck[ck][f"p_{t}"], n_bootstrap=0)
                for t in TARGETS
            }
        strict_report["models"][m_name] = {
            "mean_brier": round(float(np.mean(briers)), 5),
            "overall": ov,
            "per_checkpoint": per_ck,
        }

    _write_json_lf(OUT_DIR / "evaluation_cal01_strict_temporal.json", strict_report)

    cal_cfg = {
        "method": "hgb_platt",
        "selected_shrinkage": selected_shrinkage,
        "train_checkpoints": list(train_s),
        "test_checkpoints": list(test_s),
        "n_particles": n_particles,
        "rollouts_per_particle": rollouts,
        "seed": seed,
    }
    _write_json_lf(CALIBRATION_CONFIG_PATH, cal_cfg)

    # Fit final calibrator on all CAL01 checkpoints using inner-CV selected shrinkage
    calibrator = TargetCalibrator(method="hgb_platt")
    for target in TARGETS:
        pkey = f"p_{target}"
        p_all = np.concatenate([full_res["predictions"][c][pkey].reshape(-1) for c in cal_cks])
        y_all = np.concatenate([truth_by_ck[c][target].reshape(-1) for c in cal_cks])
        X_all = np.vstack([_cal_feats_for_ck(full_res, terrain, c, target) for c in cal_cks])
        calibrator.fit(target, p_all, y_all, X_extra=X_all, shrinkage_alpha=selected_shrinkage.get(target, 0.0))

    eval_report = evaluate_predictions_vs_truth(
        {
            "full_calibrated_loco": full_cal_preds,
            "full_uncalibrated": full_res["predictions"],
            "ablation_no_trust": no_trust_res["predictions"],
            "baseline_simulator_only": sim_only_res["predictions"],
            "baseline_thermal_only": thermal_preds,
            "baseline_persistence": persist_preds,
        },
        truth_by_ck,
        n_bootstrap=200,
    )

    # Closed-loop containment simulation on CAL01
    closed_loop = evaluate_closed_loop_cal01(
        truth_by_ck, full_res["plans"], full_res["weather"], terrain, params
    )
    _write_json_lf(OUT_DIR / "closed_loop_cal01.json", closed_loop)

    full_res["predictions"] = full_cal_preds
    _save_scenario_cache(full_res, truth_by_ck=truth_by_ck)

    out_json = {
        "dataset_type": "synthetic_benchmark_cal01",
        "calibration_method": "hgb_platt_spatial_features_loco",
        "selected_shrinkage": selected_shrinkage,
        "n_particles": n_particles,
        "rollouts_per_particle": rollouts,
        "seed": seed,
        "runtimes_sec": full_res["runtimes_sec"],
        "models": eval_report,
        "strict_temporal": strict_report,
        "closed_loop": closed_loop,
    }
    _write_json_lf(OUT_DIR / "evaluation_cal01.json", out_json)

    print("\n[evaluate-cal] CAL01 LOCO Mean Brier & BSS:")
    for m, d in sorted(eval_report.items(), key=lambda kv: kv[1]["mean_brier"]):
        ov = d["overall"]
        print(f"  {m:26s} mean={d['mean_brier']:.5f} | "
              f"burn={ov['burning_now']['brier']:.4f}(BSS {ov['burning_now']['brier_skill_score']:+.3f}) "
              f"aff={ov['affected_now']['brier']:.4f}(BSS {ov['affected_now']['brier_skill_score']:+.3f}) "
              f"n3={ov['new_affected_3']['brier']:.4f}(BSS {ov['new_affected_3']['brier_skill_score']:+.3f}) "
              f"n6={ov['new_affected_6']['brier']:.4f}(BSS {ov['new_affected_6']['brier_skill_score']:+.3f})")

    sm = strict_report["models"]["full_calibrated_strict"]["overall"]
    print(f"\n[strict {train_s}->{test_s}] shrinkage={selected_shrinkage} mean={strict_report['models']['full_calibrated_strict']['mean_brier']:.5f}")
    for t in TARGETS:
        o = sm[t]
        print(f"  {t:15s} brier={o['brier']:.5f} [{o['brier_ci95_low']:.5f},{o['brier_ci95_high']:.5f}] "
              f"BSS={o['brier_skill_score']:+.4f} [{o['bss_ci95_low']:+.4f},{o['bss_ci95_high']:+.4f}] "
              f"AUC={o['roc_auc']:.4f} PR={o['pr_auc']:.4f} ECE={o['ece']:.4f}")
    print(f"\n[closed-loop CAL01] saved vs no_control: trust_aware={closed_loop['mean_saved_trust_vs_no_control_cells']} cells | "
          f"no_trust={closed_loop['mean_saved_no_trust_vs_no_control_cells']} cells | "
          f"trust gain={closed_loop['mean_gain_trust_vs_no_trust_cells']:+.2f} cells ({closed_loop['mean_gain_trust_vs_no_trust_km2']:+.4f} km2)")
    return calibrator, out_json


def cmd_run_blind_and_submit(
    calibrator: TargetCalibrator | None = None,
    n_particles: int = 192,
    rollouts: int = 2,
    seed: int = 42,
) -> Dict[str, Any]:
    loader = BlackoutLoader(DATA_DIR)
    params = load_spread_parameters(PARAMS_PATH)
    trust_prior = json.loads(TRUST_PRIOR_PATH.read_text(encoding="utf-8"))
    terrain = loader.get_terrain_grids()
    burnable = terrain["burnable"]
    blind_scenarios = loader.get_blind_scenarios()
    ck_map = loader.get_checkpoints_map(blind_scenarios)
    cell_ids = loader.get_terrain_cell_ids()

    if calibrator is None:
        if not CALIBRATION_CONFIG_PATH.exists():
            raise FileNotFoundError(
                f"Calibration config missing: {CALIBRATION_CONFIG_PATH}. "
                "Run `python backend/run_blackout.py evaluate-cal` (or `all`) first so inner-CV shrinkage is selected; "
                "refusing to silently default shrinkage_alpha to 0.0."
            )
        cal_cfg = json.loads(CALIBRATION_CONFIG_PATH.read_text(encoding="utf-8"))
        cal_method = str(cal_cfg.get("method", "hgb_platt"))
        sel_shrink = cal_cfg.get("selected_shrinkage")
        if not isinstance(sel_shrink, dict):
            raise ValueError(f"Invalid selected_shrinkage in {CALIBRATION_CONFIG_PATH}")
        cal_cks = loader.get_checkpoints("CAL01")
        truth_by_ck = _load_truth_by_ck(loader)
        cal_res = run_scenario_ensemble(
            loader, "CAL01", params, trust_prior,
            n_particles=n_particles, n_rollouts_per_particle=rollouts, seed=seed,
        )
        calibrator = TargetCalibrator(method=cal_method)
        for target in TARGETS:
            pkey = f"p_{target}"
            p_all = np.concatenate([cal_res["predictions"][c][pkey].reshape(-1) for c in cal_cks])
            y_all = np.concatenate([truth_by_ck[c][target].reshape(-1) for c in cal_cks])
            X_all = np.vstack([_cal_feats_for_ck(cal_res, terrain, c, target) for c in cal_cks])
            if target not in sel_shrink:
                raise ValueError(f"Missing shrinkage_alpha for target '{target}' in {CALIBRATION_CONFIG_PATH}")
            calibrator.fit(target, p_all, y_all, X_extra=X_all, shrinkage_alpha=float(sel_shrink[target]))

    blind_preds: Dict[str, Dict[int, Dict[str, np.ndarray]]] = {}
    runtimes: Dict[str, Dict[int, float]] = {}
    for sc in blind_scenarios:
        res = run_scenario_ensemble(
            loader, sc, params, trust_prior,
            n_particles=n_particles, n_rollouts_per_particle=rollouts, seed=seed,
        )
        cal_preds: Dict[int, Dict[str, np.ndarray]] = {}
        for ck in ck_map[sc]:
            raw = res["predictions"][ck]
            pb = calibrator.transform("burning_now", raw["p_burning_now"], X_extra=_cal_feats_for_ck(res, terrain, ck, "burning_now"))
            pa = calibrator.transform("affected_now", raw["p_affected_now"], X_extra=_cal_feats_for_ck(res, terrain, ck, "affected_now"))
            pn3 = calibrator.transform("new_affected_3", raw["p_new_affected_3"], X_extra=_cal_feats_for_ck(res, terrain, ck, "new_affected_3"))
            pn6 = calibrator.transform("new_affected_6", raw["p_new_affected_6"], X_extra=_cal_feats_for_ck(res, terrain, ck, "new_affected_6"))
            pb, pa, pn3, pn6 = enforce_forecast_consistency(pb, pa, pn3, pn6, burnable)
            cal_preds[ck] = {
                "p_burning_now": pb,
                "p_affected_now": pa,
                "p_new_affected_3": pn3,
                "p_new_affected_6": pn6,
            }
        res["predictions"] = cal_preds
        blind_preds[sc] = cal_preds
        runtimes[sc] = res["runtimes_sec"]
        _save_scenario_cache(res, truth_by_ck=None)
        print(f"[run-blind] {sc} completed; checkpoint runtimes(s)={res['runtimes_sec']}")

    sub_report = write_submission(
        blind_preds,
        OUT_DIR / "submission_predictions.csv",
        repo_root=REPO_ROOT,
        expected_scenarios=blind_scenarios,
        expected_checkpoints_map=ck_map,
        expected_cell_ids=cell_ids,
    )
    sub_report["runtimes_sec"] = runtimes
    _write_json_lf(OUT_DIR / "submission_validation.json", sub_report)
    print(f"[write-submission] valid={sub_report['valid']} rows={sub_report['rows']} -> {sub_report['output_path']}")
    return sub_report


def main() -> None:
    parser = argparse.ArgumentParser(description="THE BLACKOUT mission pipeline runner")
    parser.add_argument(
        "command",
        choices=["clean", "fit", "evaluate-cal", "run-blind", "write-submission", "all"],
    )
    parser.add_argument("--particles", type=int, default=192)
    parser.add_argument("--rollouts", type=int, default=2)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    if args.command == "clean":
        cmd_clean()
    elif args.command == "fit":
        cmd_fit()
    elif args.command == "evaluate-cal":
        cmd_evaluate_cal(n_particles=args.particles, rollouts=args.rollouts, seed=args.seed)
    elif args.command in ("run-blind", "write-submission"):
        cmd_run_blind_and_submit(n_particles=args.particles, rollouts=args.rollouts, seed=args.seed)
    elif args.command == "all":
        cmd_clean()
        cmd_fit()
        cal, _ = cmd_evaluate_cal(n_particles=args.particles, rollouts=args.rollouts, seed=args.seed)
        cmd_run_blind_and_submit(calibrator=cal, n_particles=args.particles, rollouts=args.rollouts, seed=args.seed)


if __name__ == "__main__":
    main()
