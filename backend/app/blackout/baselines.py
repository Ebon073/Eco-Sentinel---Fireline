"""Baseline predictors for THE BLACKOUT evaluation on CAL01.

Baselines:
  1. persistence: uses latest visible thermal readings directly as burning_now / affected_now;
     predicts zero new spread.
  2. thermal_only: Gaussian-smoothed spatial interpolation of all visible thermal packets
     (no weather, no spread physics, no trust weighting).
  3. simulator_only: pure physics ensemble driven from C2015 using fused weather,
     with NO thermal observation assimilation.
"""

from __future__ import annotations

from typing import Dict

import numpy as np
import pandas as pd
from scipy.ndimage import binary_dilation, gaussian_filter

from app.blackout import GRID_SIZE, NUM_CELLS
from app.blackout.forecaster import enforce_forecast_consistency


def baseline_persistence(
    visible_thermal: pd.DataFrame,
    burnable: np.ndarray,
    cutoff_step: int,
) -> Dict[str, np.ndarray]:
    """Repeat latest visible observation per cell; no spread forecast."""
    p_burn = np.zeros(NUM_CELLS, dtype=np.float64)
    p_aff = np.zeros(NUM_CELLS, dtype=np.float64)
    if not visible_thermal.empty:
        recent = visible_thermal[visible_thermal["event_step"] >= max(0, cutoff_step - 4)]
        if not recent.empty:
            latest = recent.sort_values("event_step").groupby("cell_idx", as_index=False)["thermal_frac"].last()
            p_burn[latest["cell_idx"].to_numpy(dtype=int)] = latest["thermal_frac"].to_numpy(dtype=np.float64)
        hist_max = visible_thermal.groupby("cell_idx", as_index=False)["thermal_frac"].max()
        p_aff[hist_max["cell_idx"].to_numpy(dtype=int)] = np.where(
            hist_max["thermal_frac"].to_numpy(dtype=np.float64) >= 0.45, 0.90, 0.05
        )
    pb = p_burn.reshape(GRID_SIZE, GRID_SIZE)
    pa = np.maximum(p_aff.reshape(GRID_SIZE, GRID_SIZE), pb)
    pn3 = np.zeros((GRID_SIZE, GRID_SIZE), dtype=np.float64)
    pn6 = np.zeros((GRID_SIZE, GRID_SIZE), dtype=np.float64)
    pb, pa, pn3, pn6 = enforce_forecast_consistency(pb, pa, pn3, pn6, burnable)
    return {
        "p_burning_now": pb,
        "p_affected_now": pa,
        "p_new_affected_3": pn3,
        "p_new_affected_6": pn6,
    }


def baseline_thermal_only(
    visible_thermal: pd.DataFrame,
    burnable: np.ndarray,
    cutoff_step: int,
) -> Dict[str, np.ndarray]:
    """Spatially smoothed thermal observations with isotropic dilation forecast (no trust/physics)."""
    obs_grid = np.zeros((GRID_SIZE, GRID_SIZE), dtype=np.float64)
    hist_grid = np.zeros((GRID_SIZE, GRID_SIZE), dtype=np.float64)
    if not visible_thermal.empty:
        recent = visible_thermal[visible_thermal["event_step"] >= max(0, cutoff_step - 6)]
        if not recent.empty:
            rec_mean = recent.groupby(["row", "col"], as_index=False)["thermal_frac"].mean()
            obs_grid[rec_mean["row"].to_numpy(dtype=int), rec_mean["col"].to_numpy(dtype=int)] = rec_mean[
                "thermal_frac"
            ].to_numpy(dtype=np.float64)
        hist_max = visible_thermal.groupby(["row", "col"], as_index=False)["thermal_frac"].max()
        hist_grid[hist_max["row"].to_numpy(dtype=int), hist_max["col"].to_numpy(dtype=int)] = hist_max[
            "thermal_frac"
        ].to_numpy(dtype=np.float64)

    pb = np.clip(gaussian_filter(obs_grid, sigma=1.1) * 1.4, 0.0, 1.0)
    pa = np.clip(np.maximum(gaussian_filter(hist_grid, sigma=1.2) * 1.35, pb), 0.0, 1.0)

    active = pb > 0.25
    ring3 = binary_dilation(active, iterations=2) & (pa < 0.8)
    ring6 = binary_dilation(active, iterations=4) & (pa < 0.8)
    pn3 = np.where(ring3, np.clip(gaussian_filter(pb, sigma=1.5) * 0.65, 0.0, 0.6), 0.0)
    pn6 = np.where(ring6, np.clip(np.maximum(pn3, gaussian_filter(pb, sigma=2.2) * 0.75), 0.0, 0.75), 0.0)

    pb, pa, pn3, pn6 = enforce_forecast_consistency(pb, pa, pn3, pn6, burnable)
    return {
        "p_burning_now": pb,
        "p_affected_now": pa,
        "p_new_affected_3": pn3,
        "p_new_affected_6": pn6,
    }
