"""Horizon forecasting (+30 min / +60 min) and feature-based CAL01 calibration.

Upgrades single-variable isotonic calibration to a spatial/physical feature calibrator:
  - Builds per-cell features: ensemble prob, burning/affected posteriors, distance to
    nearest likely burning cell, downwind alignment with fused wind, fuel density,
    fuel moisture, slope, Shannon entropy, wind speed, and recent trusted obs.
  - Fits a compact regularized HistGradientBoostingClassifier blended with Platt
    calibration (reduces top-bin probability compression seen with pure isotonic).
  - Strictly fitted on CAL01 only (never touches BLIND01/BLIND02).
"""

from __future__ import annotations

import math
from typing import Any, Dict, Tuple

import numpy as np
from scipy.ndimage import distance_transform_edt
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression

from app.blackout import GRID_SIZE
from app.blackout.state_estimator import compute_neighbor_spread_probs, step_ensemble


def forecast_horizons(
    states: np.ndarray,
    burn_age: np.ndarray,
    weights: np.ndarray,
    terrain: Dict[str, np.ndarray],
    params: Dict[str, Any],
    wind_speed_mps: float,
    wind_from_deg: float,
    rng: np.random.Generator,
    spread_scale: float = 1.0,
    burn_duration_mean: float = 10.0,
    n_rollouts_per_particle: int = 1,
) -> Dict[str, np.ndarray]:
    """Roll the weighted ensemble forward 3 and 6 steps.

    Guarantees by construction per particle:
      - new_affected_h = 1 iff unaffected at cutoff (state == 0) AND affected at cutoff + h (state >= 1)
      - 0 <= p_new_affected_3 <= p_new_affected_6 <= 1
      - p_new_affected_h == 0 for non-burnable cells
    """
    spread_probs = compute_neighbor_spread_probs(
        terrain=terrain,
        params=params,
        wind_speed_mps=wind_speed_mps,
        wind_from_deg=wind_from_deg,
        spread_scale=spread_scale,
    )

    was_unaffected = states == 0
    w = weights[:, None, None]
    p_new_3_acc = np.zeros((GRID_SIZE, GRID_SIZE), dtype=np.float64)
    p_new_6_acc = np.zeros((GRID_SIZE, GRID_SIZE), dtype=np.float64)

    rollouts = max(1, int(n_rollouts_per_particle))
    for _ in range(rollouts):
        cur_states = states.copy()
        cur_age = burn_age.copy()
        ever_affected_3 = cur_states >= 1
        for _ in range(3):
            cur_states, cur_age = step_ensemble(cur_states, cur_age, spread_probs, rng, burn_duration_mean)
            ever_affected_3 |= cur_states >= 1

        ever_affected_6 = ever_affected_3.copy()
        for _ in range(3):
            cur_states, cur_age = step_ensemble(cur_states, cur_age, spread_probs, rng, burn_duration_mean)
            ever_affected_6 |= cur_states >= 1

        new_3 = was_unaffected & ever_affected_3
        new_6 = was_unaffected & ever_affected_6
        p_new_3_acc += np.sum(w * new_3, axis=0).astype(np.float64)
        p_new_6_acc += np.sum(w * new_6, axis=0).astype(np.float64)

    burnable = terrain["burnable"].astype(bool)
    p_new_3 = np.where(burnable, np.clip(p_new_3_acc / rollouts, 0.0, 1.0), 0.0)
    p_new_6 = np.where(burnable, np.clip(np.maximum(p_new_6_acc / rollouts, p_new_3), 0.0, 1.0), 0.0)

    return {
        "p_new_affected_3": p_new_3,
        "p_new_affected_6": p_new_6,
    }


def build_calibrator_features(
    p_target: np.ndarray,
    p_burn: np.ndarray,
    p_aff: np.ndarray,
    entropy: np.ndarray,
    obs_mean: np.ndarray,
    terrain: Dict[str, np.ndarray],
    wind_speed_mps: float,
    wind_from_deg: float,
    cutoff_step: int,
    obs_weight: np.ndarray | None = None,
    latest_age: np.ndarray | None = None,
) -> np.ndarray:
    """Build (4096, 15) spatial + physical + observation-trust calibration feature matrix."""
    burn_mask = p_burn >= 0.25
    if not np.any(burn_mask):
        max_idx = int(np.argmax(p_burn))
        burn_mask = np.zeros_like(p_burn, dtype=bool)
        burn_mask[max_idx // GRID_SIZE, max_idx % GRID_SIZE] = True

    dist_cells, nearest_idx = distance_transform_edt(~burn_mask, return_indices=True)
    dist_clipped = np.clip(dist_cells, 0.0, 20.0)

    rows, cols = np.indices((GRID_SIZE, GRID_SIZE))
    dr = (rows - nearest_idx[0]).astype(np.float64)
    dc = (cols - nearest_idx[1]).astype(np.float64)
    norm = np.maximum(np.hypot(dr, dc), 1e-6)

    wind_to_rad = math.radians((wind_from_deg + 180.0) % 360.0)
    wx = math.sin(wind_to_rad)  # +col (East)
    wy = -math.cos(wind_to_rad)  # +row (South)
    downwind_align = np.where(dist_cells > 0, (dc * wx + dr * wy) / norm, 0.0)

    p_burn_nbr = np.zeros_like(p_burn)
    for rsh in (-1, 0, 1):
        for csh in (-1, 0, 1):
            shifted = np.roll(np.roll(p_burn, rsh, axis=0), csh, axis=1)
            p_burn_nbr = np.maximum(p_burn_nbr, shifted)

    ow_arr = np.clip(obs_weight.reshape(-1), 0.0, 5.0) if obs_weight is not None else np.zeros(GRID_SIZE * GRID_SIZE)
    age_arr = np.clip(latest_age.reshape(-1), 0.0, 20.0) / 20.0 if latest_age is not None else np.ones(GRID_SIZE * GRID_SIZE)

    feats = np.column_stack([
        p_target.reshape(-1),
        p_burn.reshape(-1),
        p_aff.reshape(-1),
        p_burn_nbr.reshape(-1),
        dist_clipped.reshape(-1),
        downwind_align.reshape(-1),
        terrain["fuel_density"].reshape(-1),
        terrain["fuel_moisture"].reshape(-1),
        terrain["slope_deg"].reshape(-1),
        entropy.reshape(-1),
        obs_mean.reshape(-1),
        ow_arr,
        age_arr,
        np.full(GRID_SIZE * GRID_SIZE, float(wind_speed_mps), dtype=np.float64),
        np.full(GRID_SIZE * GRID_SIZE, float(cutoff_step) / 72.0, dtype=np.float64),
    ])
    return np.nan_to_num(feats, nan=0.0, posinf=0.0, neginf=0.0).astype(np.float64)


def enforce_forecast_consistency(
    p_burning: np.ndarray,
    p_affected: np.ndarray,
    p_new_3: np.ndarray,
    p_new_6: np.ndarray,
    burnable: np.ndarray,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Clamp all probabilities to [0, 1] and enforce hard structural constraints."""
    b_mask = burnable.astype(bool)
    pb = np.where(b_mask, np.clip(np.nan_to_num(p_burning, nan=0.0), 0.0, 1.0), 0.0)
    pa = np.where(b_mask, np.clip(np.nan_to_num(p_affected, nan=0.0), 0.0, 1.0), 0.0)
    pa = np.maximum(pa, pb)

    # Cells definitively already affected (p_affected >= 0.995) get 0 new_affected
    # Also enforce p_new_affected <= 1 - p_affected_now (structural probability bound)
    already = pa >= 0.995
    rem_cap = np.clip(1.0 - pa, 0.0, 1.0)
    pn3 = np.where(b_mask & (~already), np.minimum(np.clip(np.nan_to_num(p_new_3, nan=0.0), 0.0, 1.0), rem_cap), 0.0)
    pn6 = np.where(b_mask & (~already), np.minimum(np.clip(np.nan_to_num(p_new_6, nan=0.0), 0.0, 1.0), rem_cap), 0.0)
    pn6 = np.maximum(pn6, pn3)
    return pb, pa, pn3, pn6


class TargetCalibrator:
    """Feature-aware calibrator (HGB + Platt blend) with optional base-rate shrinkage."""

    def __init__(self, method: str = "hgb_platt"):
        self.method = method
        self.models: Dict[str, Any] = {}
        self.platt_models: Dict[str, LogisticRegression] = {}
        self.base_rates: Dict[str, float] = {}
        self.shrinkage: Dict[str, float] = {}

    def fit(
        self,
        target: str,
        probs: np.ndarray,
        y_true: np.ndarray,
        X_extra: np.ndarray | None = None,
        shrinkage_alpha: float = 0.0,
    ) -> None:
        p = np.clip(probs.reshape(-1), 1e-6, 1.0 - 1e-6)
        y = y_true.reshape(-1).astype(np.int64)
        logit = np.log(p / (1.0 - p)).reshape(-1, 1)
        self.base_rates[target] = float(np.mean(y))
        self.shrinkage[target] = float(np.clip(shrinkage_alpha, 0.0, 1.0))

        lr = LogisticRegression(max_iter=500)
        lr.fit(logit, y)
        self.platt_models[target] = lr

        if self.method == "platt":
            self.models[target] = lr
        elif self.method == "isotonic":
            iso = IsotonicRegression(y_min=0.0, y_max=1.0, out_of_bounds="clip")
            iso.fit(p, y)
            self.models[target] = iso
        else:
            # Blend regularized HistGradientBoosting on spatial/physical features with Platt
            hgb = HistGradientBoostingClassifier(
                max_iter=80,
                max_depth=4,
                min_samples_leaf=80,
                learning_rate=0.06,
                l2_regularization=2.0,
                random_state=42,
            )
            X_fit = X_extra if X_extra is not None else np.column_stack([p, logit.reshape(-1)])
            hgb.fit(X_fit, y)
            self.models[target] = hgb

    def transform(self, target: str, probs: np.ndarray, X_extra: np.ndarray | None = None) -> np.ndarray:
        if target not in self.models:
            return np.clip(probs, 0.0, 1.0)
        shape = probs.shape
        p = np.clip(probs.reshape(-1), 1e-6, 1.0 - 1e-6)
        logit = np.log(p / (1.0 - p)).reshape(-1, 1)

        if self.method == "platt":
            out = self.models[target].predict_proba(logit)[:, 1]
        elif self.method == "isotonic":
            out = self.models[target].predict(p)
        else:
            X_pred = X_extra if X_extra is not None else np.column_stack([p, logit.reshape(-1)])
            p_hgb = self.models[target].predict_proba(X_pred)[:, 1]
            p_platt = self.platt_models[target].predict_proba(logit)[:, 1]
            out = 0.72 * p_hgb + 0.28 * p_platt

        alpha = self.shrinkage.get(target, 0.0)
        if alpha > 0.0:
            br = self.base_rates.get(target, float(np.mean(out)))
            out = (1.0 - alpha) * out + alpha * br
        return np.clip(out.reshape(shape), 0.0, 1.0)
