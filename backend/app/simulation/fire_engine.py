"""Vectorised synchronous Cellular Automaton wildfire engine.

Evaluates all 8 neighbour spread directions using NumPy shifted array slices
instead of Python cell-by-cell loops, accelerating Monte Carlo lookahead and
multi-trial paired-seed benchmarking while keeping exact synchronous semantics.
"""

from __future__ import annotations

import math
from typing import Any, Dict

import numpy as np

from app.simulation.fuel_model import FuelModel
from app.simulation.grid import CellState, SimulationGrid
from app.simulation.spread_model import SpreadModel
from app.simulation.weather_model import WeatherState


class FireEngine:
    """Executes one synchronous 10-minute wildfire update step."""

    def __init__(self, cfg: Dict[str, Any]):
        fire_cfg = cfg["fire"]
        self.fuel_model = FuelModel(
            cfg["fuel_types"],
            moisture_extinction=float(fire_cfg.get("moisture_extinction", 0.45)),
        )
        self.spread_model = SpreadModel(
            fuel_model=self.fuel_model,
            base_prob=float(fire_cfg.get("base_spread_probability", 0.09)),
            wind_coeff=float(fire_cfg.get("wind_coeff", 0.045)),
            slope_coeff=float(fire_cfg.get("slope_coeff", 0.06)),
            orthogonal_distance_m=float(fire_cfg.get("orthogonal_distance_m", 100.0)),
            distance_exponent=float(fire_cfg.get("spread_distance_exponent", 1.0)),
            neighbour_model=int(cfg["simulation"].get("neighbour_model", 8)),
        )
        self.burn_duration_steps = int(fire_cfg.get("burn_duration_steps", 10))
        self.fuel_depletion_per_step = float(fire_cfg.get("fuel_depletion_per_step", 0.12))
        self.min_fuel_to_burn = float(fire_cfg.get("min_fuel_to_burn", 0.05))
        self.intensity_base = float(fire_cfg.get("intensity_base", 1.0))
        self.stochastic = bool(cfg["simulation"].get("stochastic", True))

    def _moisture_factor_grid(self, fuel_moisture: np.ndarray) -> np.ndarray:
        m_ext = max(self.fuel_model.moisture_extinction, 1e-6)
        ratio = np.clip(fuel_moisture / m_ext, 0.0, 1.0)
        factor = np.clip(1.0 - 0.85 * ratio, 0.08, 1.0)
        factor = np.where(fuel_moisture >= m_ext, 0.05, factor)
        return factor.astype(np.float32)

    def step(
        self,
        grid: SimulationGrid,
        weather: WeatherState,
        rng: np.random.Generator,
    ) -> Dict[str, int]:
        """Advance the wildfire simulation by one synchronous 10-minute timestep."""
        state = grid.state
        burning_mask = state == CellState.BURNING
        if not np.any(burning_mask):
            return {"new_ignitions": 0, "burned_out": 0}

        n = grid.size
        elev = grid.env.elevation
        unburned_mask = (state == CellState.UNBURNED) & (grid.fuel_remaining > self.min_fuel_to_burn)

        f_fuel_all = self.fuel_model.fuel_factor_grid(grid.env.fuel_type)
        f_moist_all = self._moisture_factor_grid(grid.env.fuel_moisture)
        f_weather = weather.humidity_moisture_modifier()
        f_int_all = np.clip(0.7 + 0.3 * grid.intensity, 0.5, 1.6).astype(np.float32)
        base_target_mult = (self.spread_model.base_prob * f_weather) * f_fuel_all * f_moist_all

        w_dr, w_dc = weather.wind_to_vector()
        survival = np.ones((n, n), dtype=np.float64)
        candidate_mask = np.zeros((n, n), dtype=bool)
        intensity_accum = np.zeros((n, n), dtype=np.float32)

        for dr, dc, dist_m in self.spread_model.neighbours:
            # Source slice -> Target slice shifted by (dr, dc)
            src_r0 = max(0, -dr)
            src_r1 = n - max(0, dr)
            src_c0 = max(0, -dc)
            src_c1 = n - max(0, dc)
            tgt_r0 = max(0, dr)
            tgt_r1 = n - max(0, -dr)
            tgt_c0 = max(0, dc)
            tgt_c1 = n - max(0, -dc)

            pair_active = burning_mask[src_r0:src_r1, src_c0:src_c1] & unburned_mask[tgt_r0:tgt_r1, tgt_c0:tgt_c1]
            if not np.any(pair_active):
                continue

            step_norm = math.hypot(dr, dc)
            alignment = (dr / step_norm) * w_dr + (dc / step_norm) * w_dc
            f_wind = float(np.clip(math.exp(self.spread_model.wind_coeff * weather.wind_speed_mps * (alignment * 1.65)), 0.25, 3.2))
            f_dist = (self.spread_model.orthogonal_distance_m / max(dist_m, 1.0)) ** self.spread_model.distance_exponent

            elev_diff = elev[tgt_r0:tgt_r1, tgt_c0:tgt_c1] - elev[src_r0:src_r1, src_c0:src_c1]
            slope_deg = np.degrees(np.arctan2(elev_diff, max(dist_m, 1.0)))
            f_slope = np.clip(np.exp(self.spread_model.slope_coeff * slope_deg), 0.45, 2.5)

            p = (
                base_target_mult[tgt_r0:tgt_r1, tgt_c0:tgt_c1]
                * f_wind
                * f_slope
                * f_dist
                * f_int_all[src_r0:src_r1, src_c0:src_c1]
            )
            p = np.where(pair_active, np.clip(p, 0.0, 1.0), 0.0)

            survival[tgt_r0:tgt_r1, tgt_c0:tgt_c1] *= (1.0 - p)
            candidate_mask[tgt_r0:tgt_r1, tgt_c0:tgt_c1] |= (p > 0.0)
            intensity_accum[tgt_r0:tgt_r1, tgt_c0:tgt_c1] = np.maximum(
                intensity_accum[tgt_r0:tgt_r1, tgt_c0:tgt_c1], p.astype(np.float32)
            )

        # Synchronous ignition draw
        new_ignite_mask = np.zeros((n, n), dtype=bool)
        cand_rs, cand_cs = np.nonzero(candidate_mask)
        if len(cand_rs) > 0:
            probs = 1.0 - survival[cand_rs, cand_cs]
            if self.stochastic:
                draws = rng.random(len(cand_rs))
                flags = draws < probs
            else:
                flags = probs >= 0.5
            new_ignite_mask[cand_rs[flags], cand_cs[flags]] = True

        # Vectorised update of currently burning cells
        grid.burn_age[burning_mask] += 1
        grid.fuel_remaining[burning_mask] = np.maximum(
            0.0, grid.fuel_remaining[burning_mask] - self.fuel_depletion_per_step
        )
        age_frac = grid.burn_age[burning_mask] / max(self.burn_duration_steps, 1)
        wind_boost = 1.0 + 0.06 * weather.wind_speed_mps
        grid.intensity[burning_mask] = np.clip(
            self.intensity_base * wind_boost * (1.25 - 0.85 * age_frac) * (1.0 - 0.5 * grid.suppression_progress[burning_mask]),
            0.15,
            3.0,
        ).astype(np.float32)

        burnout_mask = burning_mask & (
            (grid.burn_age >= self.burn_duration_steps)
            | (grid.fuel_remaining <= self.min_fuel_to_burn)
        )
        grid.state[burnout_mask] = CellState.BURNED
        grid.intensity[burnout_mask] = 0.0

        # Apply new ignitions synchronously
        if np.any(new_ignite_mask):
            grid.state[new_ignite_mask] = CellState.BURNING
            grid.burn_age[new_ignite_mask] = 0
            grid.intensity[new_ignite_mask] = (
                self.intensity_base * np.clip(0.85 + 0.45 * intensity_accum[new_ignite_mask], 0.8, 1.8)
            ).astype(np.float32)
            grid.burned_ever[new_ignite_mask] = True

        return {
            "new_ignitions": int(np.sum(new_ignite_mask)),
            "burned_out": int(np.sum(burnout_mask)),
        }
