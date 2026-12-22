"""Vectorized ensemble / particle filter for hidden fire-state estimation in THE BLACKOUT.

State per particle (N, 64, 64):
  - 0: unburned
  - 1: burning
  - 2: burned

Uses the logistic spread parameters fitted on `core_reference/historical_transitions.csv`,
the IDW-fused weather timeline (handling wind shifts), and trust-weighted thermal packets
strictly filtered by `available_step <= cutoff_step`.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from app.blackout import GRID_SIZE, INITIAL_IGNITION_CELL, NUM_CELLS
from app.blackout.cleaning import cell_id_to_rc

# 8-connected neighbor offsets: (d_row, d_col, distance_norm)
NEIGHBORS: Tuple[Tuple[int, int, float], ...] = (
    (-1, 0, 1.0),
    (1, 0, 1.0),
    (0, -1, 1.0),
    (0, 1, 1.0),
    (-1, -1, math.sqrt(2.0)),
    (-1, 1, math.sqrt(2.0)),
    (1, -1, math.sqrt(2.0)),
    (1, 1, math.sqrt(2.0)),
)


def _sigmoid(x: np.ndarray) -> np.ndarray:
    return 1.0 / (1.0 + np.exp(-np.clip(x, -30.0, 30.0)))


def compute_neighbor_spread_probs(
    terrain: Dict[str, np.ndarray],
    params: Dict[str, Any],
    wind_speed_mps: float,
    wind_from_deg: float,
    spread_scale: float = 1.0,
) -> List[Tuple[int, int, np.ndarray]]:
    """Precompute directional ignition probability grids for each of the 8 neighbor directions."""
    fuel = terrain["fuel_density"]
    moist = terrain["fuel_moisture"]
    elev = terrain["elevation_m"]
    burnable = terrain["burnable"].astype(bool)

    # Meteorological wind_from_deg -> vector wind blows TO (in row, col coordinates)
    # Convention: 0 deg = North (-row), 90 deg = East (+col)
    wind_to_rad = math.radians((wind_from_deg + 180.0) % 360.0)
    wx = math.sin(wind_to_rad) * wind_speed_mps  # +col (East)
    wy = -math.cos(wind_to_rad) * wind_speed_mps  # +row (South)

    b0 = float(params["intercept"])
    b_fuel = float(params["coef_fuel_density"])
    b_moist = float(params["coef_moisture"])
    b_slope = float(params["coef_slope_deg"])
    b_wind = float(params["coef_wind_toward_ms"])
    b_dist = float(params["coef_distance_norm"])

    base_logit = b0 + b_fuel * fuel + b_moist * moist
    out: List[Tuple[int, int, np.ndarray]] = []

    for dr, dc, d_norm in NEIGHBORS:
        dist_m = d_norm * 100.0
        # Unit vector from source to target is (dr/d_norm, dc/d_norm)
        wind_toward = (dc * wx + dr * wy) / d_norm

        # Directional slope from source -> target (elevation rise per dist_m)
        src_elev = np.roll(np.roll(elev, dr, axis=0), dc, axis=1)
        slope_deg = np.degrees(np.arctan((elev - src_elev) / dist_m))
        # Clamp edge wrap
        if dr == 1:
            slope_deg[0, :] = 0.0
        elif dr == -1:
            slope_deg[-1, :] = 0.0
        if dc == 1:
            slope_deg[:, 0] = 0.0
        elif dc == -1:
            slope_deg[:, -1] = 0.0

        logit = base_logit + b_slope * slope_deg + b_wind * wind_toward + b_dist * d_norm
        p = _sigmoid(logit) * spread_scale
        p = np.where(burnable, np.clip(p, 0.0, 0.995), 0.0)
        out.append((dr, dc, p))

    return out


def step_ensemble(
    states: np.ndarray,
    burn_age: np.ndarray,
    spread_probs: List[Tuple[int, int, np.ndarray]],
    rng: np.random.Generator,
    burn_duration_mean: float = 10.0,
) -> Tuple[np.ndarray, np.ndarray]:
    """Advance ensemble (N, 64, 64) by one 10-minute step."""
    n_particles = states.shape[0]
    burning = states == 1
    unburned = states == 0

    # Product of (1 - p) across all burning neighbors -> escape probability
    p_escape = np.ones((n_particles, GRID_SIZE, GRID_SIZE), dtype=np.float32)

    for dr, dc, p_dir in spread_probs:
        shifted = np.roll(np.roll(burning, dr, axis=1), dc, axis=2)
        if dr == 1:
            shifted[:, 0, :] = False
        elif dr == -1:
            shifted[:, -1, :] = False
        if dc == 1:
            shifted[:, :, 0] = False
        elif dc == -1:
            shifted[:, :, -1] = False
        # Only multiply where neighbor is burning
        p_escape *= np.where(shifted, 1.0 - p_dir[None, :, :], 1.0).astype(np.float32)

    p_ignite = 1.0 - p_escape
    u = rng.random((n_particles, GRID_SIZE, GRID_SIZE), dtype=np.float32)
    new_ignitions = unburned & (u < p_ignite)

    next_states = states.copy()
    next_age = burn_age.copy()

    # Age currently burning cells and probabilistically transition to burned
    next_age[burning] += 1
    # Smooth Weibull-like hazard around burn_duration_mean
    burnout_p = np.clip((next_age.astype(np.float32) / max(burn_duration_mean, 2.0)) ** 3 * 0.18, 0.0, 0.85)
    u_bo = rng.random((n_particles, GRID_SIZE, GRID_SIZE), dtype=np.float32)
    burnout = burning & (u_bo < burnout_p)

    next_states[burnout] = 2
    next_states[new_ignitions] = 1
    next_age[new_ignitions] = 0
    return next_states, next_age


def init_ensemble(
    n_particles: int,
    ignition_cell: str = INITIAL_IGNITION_CELL,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Initialize ensemble at step 0 with single ignition cell."""
    states = np.zeros((n_particles, GRID_SIZE, GRID_SIZE), dtype=np.uint8)
    burn_age = np.zeros((n_particles, GRID_SIZE, GRID_SIZE), dtype=np.uint8)
    ir, ic = cell_id_to_rc(ignition_cell)
    states[:, ir, ic] = 1
    weights = np.full(n_particles, 1.0 / n_particles, dtype=np.float64)
    return states, burn_age, weights


def systematic_resample(
    states: np.ndarray,
    burn_age: np.ndarray,
    weights: np.ndarray,
    rng: np.random.Generator,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    n = len(weights)
    positions = (rng.random() + np.arange(n)) / n
    cum = np.cumsum(weights)
    cum[-1] = 1.0
    idx = np.searchsorted(cum, positions)
    return (
        states[idx].copy(),
        burn_age[idx].copy(),
        np.full(n, 1.0 / n, dtype=np.float64),
    )


def compute_entropy_map(p: np.ndarray) -> np.ndarray:
    """Binary Shannon entropy H(p) in [0, 1] (normalized by ln 2)."""
    pc = np.clip(p, 1e-6, 1.0 - 1e-6)
    return (-(pc * np.log(pc) + (1.0 - pc) * np.log(1.0 - pc)) / math.log(2.0)).astype(np.float64)


def aggregate_thermal_observations(
    visible_thermal: pd.DataFrame,
    trust_scores: Dict[str, float],
    cutoff_step: int,
    window_steps: int = 6,
    half_life_steps: float = 2.5,
) -> Dict[str, np.ndarray]:
    """Collapse recent visible thermal packets into per-cell weighted obs mean & reliability."""
    obs_sum = np.zeros(NUM_CELLS, dtype=np.float64)
    w_sum = np.zeros(NUM_CELLS, dtype=np.float64)
    obs_count = np.zeros(NUM_CELLS, dtype=np.int32)
    latest_step = np.full(NUM_CELLS, -1, dtype=np.int32)

    if visible_thermal.empty:
        return {
            "obs_mean": np.zeros((GRID_SIZE, GRID_SIZE), dtype=np.float64),
            "obs_weight": np.zeros((GRID_SIZE, GRID_SIZE), dtype=np.float64),
            "obs_count": np.zeros((GRID_SIZE, GRID_SIZE), dtype=np.int32),
            "latest_age": np.full((GRID_SIZE, GRID_SIZE), 99, dtype=np.int32),
        }

    recent = visible_thermal[visible_thermal["event_step"] >= max(0, cutoff_step - window_steps)]
    if recent.empty:
        return {
            "obs_mean": np.zeros((GRID_SIZE, GRID_SIZE), dtype=np.float64),
            "obs_weight": np.zeros((GRID_SIZE, GRID_SIZE), dtype=np.float64),
            "obs_count": np.zeros((GRID_SIZE, GRID_SIZE), dtype=np.int32),
            "latest_age": np.full((GRID_SIZE, GRID_SIZE), 99, dtype=np.int32),
        }

    src_trust = recent["source_id"].map(lambda s: float(trust_scores.get(s, 0.5))).to_numpy(dtype=np.float64)
    age = np.maximum(0.0, cutoff_step - recent["event_step"].to_numpy(dtype=np.float64))
    recency = np.exp(-age * math.log(2.0) / max(half_life_steps, 0.5))
    outlier_penalty = np.where(recent["was_outlier"].to_numpy(dtype=np.int32) > 0, 0.35, 1.0)
    w = src_trust * recency * outlier_penalty
    val = recent["thermal_frac"].to_numpy(dtype=np.float64)
    cidx = recent["cell_idx"].to_numpy(dtype=np.int32)
    ev = recent["event_step"].to_numpy(dtype=np.int32)

    np.add.at(obs_sum, cidx, w * val)
    np.add.at(w_sum, cidx, w)
    np.add.at(obs_count, cidx, 1)
    np.maximum.at(latest_step, cidx, ev)

    obs_mean = np.where(w_sum > 1e-8, obs_sum / np.maximum(w_sum, 1e-8), 0.0)
    latest_age = np.where(latest_step >= 0, cutoff_step - latest_step, 99)

    return {
        "obs_mean": obs_mean.reshape(GRID_SIZE, GRID_SIZE),
        "obs_weight": w_sum.reshape(GRID_SIZE, GRID_SIZE),
        "obs_count": obs_count.reshape(GRID_SIZE, GRID_SIZE),
        "latest_age": latest_age.reshape(GRID_SIZE, GRID_SIZE),
    }


def assimilate_observations(
    states: np.ndarray,
    weights: np.ndarray,
    obs_agg: Dict[str, np.ndarray],
    burn_duration_mean: float = 10.0,
    obs_sigma: float = 0.28,
    max_obs_cells: int = 400,
    rng: Optional[np.random.Generator] = None,
) -> Tuple[np.ndarray, float, float]:
    """Update particle weights using Gaussian likelihood over trusted thermal observations.

    Returns (new_weights, ess, effective_obs_cells).
    """
    obs_mean = obs_agg["obs_mean"].reshape(-1)
    obs_w = obs_agg["obs_weight"].reshape(-1)

    mask = obs_w > 0.08
    n_obs = int(mask.sum())
    if n_obs == 0:
        ess = float(1.0 / np.sum(weights ** 2))
        return weights, ess, 0.0

    # Keep most informative cells (highest weight + active thermal signal) to prevent weight collapse
    idx_all = np.where(mask)[0]
    if len(idx_all) > max_obs_cells:
        priority = obs_w[idx_all] * (0.5 + 2.0 * obs_mean[idx_all])
        top = np.argsort(priority)[-max_obs_cells:]
        idx = idx_all[top]
    else:
        idx = idx_all

    # Particle predicted thermal signal: burning = 0.92, burned = 0.14, unburned = 0.03
    flat = states.reshape(states.shape[0], -1)[:, idx]
    pred = np.where(flat == 1, 0.92, np.where(flat == 2, 0.14, 0.03)).astype(np.float64)

    y = obs_mean[idx][None, :]
    w_cell = np.clip(obs_w[idx], 0.0, 2.0)[None, :]

    # Tempered log-likelihood prevents particle degeneracy on large grids
    temp = max(1.0, math.sqrt(len(idx)) * 0.55)
    log_lik = -0.5 * np.sum(w_cell * ((pred - y) / obs_sigma) ** 2, axis=1) / temp
    log_w = np.log(np.maximum(weights, 1e-300)) + log_lik
    log_w -= np.max(log_w)
    new_w = np.exp(log_w)
    new_w /= np.sum(new_w)

    ess = float(1.0 / np.sum(new_w ** 2))
    return new_w, ess, float(len(idx))


def estimate_state_probs(
    states: np.ndarray,
    weights: np.ndarray,
    obs_agg: Optional[Dict[str, np.ndarray]] = None,
    use_obs_blend: bool = True,
    obs_blend_alpha: float = 0.30,
) -> Dict[str, np.ndarray]:
    """Compute weighted ensemble probability maps and Shannon entropy."""
    w = weights[:, None, None]
    p_burning = np.sum(w * (states == 1), axis=0).astype(np.float64)
    p_affected = np.sum(w * (states >= 1), axis=0).astype(np.float64)

    # Mild local blending with trusted thermal observations improves sharpness where observed
    if use_obs_blend and obs_agg is not None:
        ow = obs_agg["obs_weight"]
        om = obs_agg["obs_mean"]
        conf = np.clip(ow / (ow + 0.85), 0.0, 1.0) * obs_blend_alpha
        # Only blend where observation is recent (age <= 2)
        fresh = (obs_agg["latest_age"] <= 2).astype(np.float64)
        alpha = conf * fresh
        p_burning = np.clip((1.0 - alpha) * p_burning + alpha * om, 0.0, 1.0)
        # Observation of active fire also raises affected_now lower bound
        p_affected = np.clip(np.maximum(p_affected, (1.0 - alpha) * p_affected + alpha * om), 0.0, 1.0)

    # Keep affected >= burning strictly
    p_affected = np.maximum(p_affected, p_burning)
    entropy = compute_entropy_map(p_burning)

    # Add uncertainty boost for unobserved areas near the active perimeter
    if obs_agg is not None:
        unobserved = (obs_agg["obs_weight"] <= 0.05).astype(np.float64)
        entropy = np.clip(entropy + 0.15 * unobserved * np.clip(p_affected * 2.0, 0.0, 1.0), 0.0, 1.0)

    return {
        "p_burning_now": np.clip(p_burning, 0.0, 1.0),
        "p_affected_now": np.clip(p_affected, 0.0, 1.0),
        "entropy": np.clip(entropy, 0.0, 1.0),
    }


def summarize_raw_observations(visible_thermal: pd.DataFrame, cutoff_step: int, window_steps: int = 6) -> Dict[str, Any]:
    """Build compact JSON-serializable summary of raw visible packets by source."""
    recent = visible_thermal[visible_thermal["event_step"] >= max(0, cutoff_step - window_steps)]
    if recent.empty:
        return {"total_recent": 0, "cells": []}
    # Keep latest reading per cell for map display
    latest = recent.sort_values("event_step").groupby("cell_idx", as_index=False).last()
    cells = [
        [int(r.row), int(r.col), str(r.source_id), round(float(r.thermal_frac), 3), int(cutoff_step - r.event_step)]
        for r in latest.itertuples(index=False)
    ]
    return {"total_recent": int(len(recent)), "unique_cells": int(len(cells)), "cells": cells}
