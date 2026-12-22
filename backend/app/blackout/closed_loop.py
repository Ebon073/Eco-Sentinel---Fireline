"""Closed-loop containment evaluation on CAL01 inside the wildfire simulator.

Compares three policies across 6-step (+60 min) stochastic rollouts starting from
the ground-truth fire state at each CAL01 checkpoint:
  1. no_control: no unit intervention.
  2. no_trust_raw_sensors: applies the 6-unit containment plan generated from raw
     un-weighted thermal packets (no trust model, no particle filter).
  3. trust_aware_voi: applies the 6-unit containment plan generated from the
     calibrated posterior + Value-of-Information term.

Directly measures REAL simulated burned-area reduction (cells and km²) rather than
only an analytical estimate.
"""

from __future__ import annotations

from typing import Any, Dict, List

import numpy as np

from app.blackout import GRID_SIZE
from app.blackout.state_estimator import compute_neighbor_spread_probs, step_ensemble

CELL_AREA_KM2 = 0.01  # 100m x 100m


def _apply_plan_to_states(
    init_states: np.ndarray,
    plan: Dict[str, Any],
    burnable: np.ndarray,
) -> np.ndarray:
    """Apply unit suppression (direct attack) or firebreak clearing to a copy of the state grid."""
    states = init_states.copy()
    for a in plan.get("assignments", []):
        r, c = int(a["target_row"]), int(a["target_col"])
        alloc = max(1, int(a.get("allocated_cells", 1)))
        action = str(a.get("action", "direct_attack"))
        # Suppress or clear target + nearest ring up to unit's allocated capacity
        coords: List[tuple[int, int]] = [(r, c)]
        radius = 1
        while len(coords) < alloc and radius <= 3:
            for dr in range(-radius, radius + 1):
                for dc in range(-radius, radius + 1):
                    rr, cc = r + dr, c + dc
                    if 0 <= rr < GRID_SIZE and 0 <= cc < GRID_SIZE and (rr, cc) not in coords:
                        if abs(dr) == radius or abs(dc) == radius:
                            coords.append((rr, cc))
                            if len(coords) >= alloc:
                                break
                if len(coords) >= alloc:
                    break
            radius += 1

        for rr, cc in coords[:alloc]:
            if not burnable[rr, cc]:
                continue
            if action == "direct_attack":
                # Extinguish burning cells into burned/contained state (2)
                states[:, rr, cc] = np.where(states[:, rr, cc] == 1, 2, states[:, rr, cc])
            else:
                # Firebreak / recon_and_hold: clear unburned fuel (2 = non-burnable/contained)
                states[:, rr, cc] = np.where(states[:, rr, cc] == 0, 2, states[:, rr, cc])
    return states


def evaluate_closed_loop_cal01(
    truth_by_ck: Dict[int, Dict[str, np.ndarray]],
    plans_by_ck: Dict[int, Dict[str, Any]],
    weather_by_ck: Dict[int, Dict[str, Any]],
    terrain: Dict[str, np.ndarray],
    params: Dict[str, Any],
    horizon_steps: int = 6,
    n_rollouts: int = 32,
    seed: int = 123,
) -> Dict[str, Any]:
    """Run paired closed-loop rollouts from CAL01 true states at each checkpoint."""
    burnable = terrain["burnable"].astype(bool)
    checkpoints = sorted(truth_by_ck.keys())
    per_ck: List[Dict[str, Any]] = []

    tot_no_ctrl = 0.0
    tot_no_trust = 0.0
    tot_trust = 0.0

    for ck in checkpoints:
        rng_base = np.random.default_rng(seed + ck)
        t = truth_by_ck[ck]
        # True state: 1=burning, 2=already burned/affected-not-burning, 0=unburned
        base_state = np.zeros((GRID_SIZE, GRID_SIZE), dtype=np.uint8)
        base_state[t["affected_now"] >= 0.5] = 2
        base_state[t["burning_now"] >= 0.5] = 1
        base_aff_count = int(np.sum(base_state >= 1))

        # Replicate across n_rollouts for variance-reduced paired comparison
        init_batch = np.repeat(base_state[None, :, :], n_rollouts, axis=0)
        init_age = np.where(init_batch == 1, 3, 0).astype(np.uint8)

        wx = weather_by_ck[ck]["latest"]
        sp = compute_neighbor_spread_probs(
            terrain, params, float(wx["wind_speed_mps"]), float(wx["wind_from_deg"])
        )

        # Shared random seed across all 3 policies at this checkpoint (paired!)
        policy_seeds = rng_base.integers(0, 1_000_000, size=horizon_steps)

        def rollout_samples(start_states: np.ndarray, start_age: np.ndarray) -> np.ndarray:
            s = start_states.copy()
            age = start_age.copy()
            was_unburned = (init_batch == 0) & (s == 0)
            for h in range(horizon_steps):
                r_step = np.random.default_rng(int(policy_seeds[h]))
                s, age = step_ensemble(s, age, sp, r_step)
            return np.sum(was_unburned & (s >= 1), axis=(1, 2)).astype(np.float64)

        arr_no_ctrl = rollout_samples(init_batch, init_age)
        s_no_trust = _apply_plan_to_states(init_batch, plans_by_ck[ck]["no_trust_baseline"], burnable)
        arr_no_trust = rollout_samples(s_no_trust, init_age)
        s_trust = _apply_plan_to_states(init_batch, plans_by_ck[ck]["trust_aware"], burnable)
        arr_trust = rollout_samples(s_trust, init_age)

        new_no_ctrl = float(np.mean(arr_no_ctrl))
        new_no_trust = float(np.mean(arr_no_trust))
        new_trust = float(np.mean(arr_trust))

        gain_vec = arr_no_trust - arr_trust
        gain_mean = float(np.mean(gain_vec))
        gain_se = float(np.std(gain_vec, ddof=1) / max(np.sqrt(len(gain_vec)), 1.0)) if len(gain_vec) > 1 else 0.0

        saved_trust_cells = new_no_ctrl - new_trust
        saved_no_trust_cells = new_no_ctrl - new_no_trust
        tot_no_ctrl += new_no_ctrl
        tot_no_trust += new_no_trust
        tot_trust += new_trust

        per_ck.append({
            "cutoff_step": ck,
            "initial_affected_cells": base_aff_count,
            "new_burned_no_control_cells": round(new_no_ctrl, 2),
            "new_burned_no_trust_cells": round(new_no_trust, 2),
            "new_burned_trust_aware_cells": round(new_trust, 2),
            "saved_vs_no_control_trust_cells": round(saved_trust_cells, 2),
            "saved_vs_no_control_no_trust_cells": round(saved_no_trust_cells, 2),
            "gain_trust_vs_no_trust_cells": round(gain_mean, 2),
            "gain_ci95_low_cells": round(gain_mean - 1.96 * gain_se, 2),
            "gain_ci95_high_cells": round(gain_mean + 1.96 * gain_se, 2),
            "gain_trust_vs_no_trust_km2": round(gain_mean * CELL_AREA_KM2, 4),
        })

    n_ck = max(len(checkpoints), 1)
    return {
        "scenario_id": "CAL01",
        "horizon_steps": horizon_steps,
        "horizon_minutes": horizon_steps * 10,
        "rollouts_per_checkpoint": n_rollouts,
        "mean_new_burned_no_control_cells": round(tot_no_ctrl / n_ck, 2),
        "mean_new_burned_no_trust_cells": round(tot_no_trust / n_ck, 2),
        "mean_new_burned_trust_aware_cells": round(tot_trust / n_ck, 2),
        "mean_saved_trust_vs_no_control_cells": round((tot_no_ctrl - tot_trust) / n_ck, 2),
        "mean_saved_no_trust_vs_no_control_cells": round((tot_no_ctrl - tot_no_trust) / n_ck, 2),
        "mean_gain_trust_vs_no_trust_cells": round((tot_no_trust - tot_trust) / n_ck, 2),
        "mean_gain_trust_vs_no_trust_km2": round(((tot_no_trust - tot_trust) / n_ck) * CELL_AREA_KM2, 4),
        "per_checkpoint": per_ck,
    }
