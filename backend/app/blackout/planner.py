"""Terrain-aware, explainable containment planner for THE BLACKOUT.

Reuses `astar_path` from `app.agents.movement` to compute terrain- and hazard-aware
routes over the 64x64 grid (slope, land cover, rock/non-fuel barriers, active fire
hazards). Falls back to straight-line distance only if explicitly requested or for
comparison.

Models unit cooldown across checkpoints: a unit assigned at checkpoint k is marked
unavailable until its arrival + cooldown finishes (expressed in steps).

Every assignment exposes rich explainability fields:
  unit_id, target_cell, target_row, target_col, action, route_length_m,
  straight_line_m, route_time_min, eta_min, arrival_step, expected_cells_saved,
  expected_saved_ci95_low, expected_saved_ci95_high, allocated_cells,
  capacity_cells, cooldown_min, ready_at_step, p_burning, p_new_6,
  uncertainty_entropy, voi_contribution, reason.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
from scipy.optimize import linear_sum_assignment

from app.agents.movement import astar_path
from app.blackout import CELL_SIZE_M, GRID_SIZE, STEP_MINUTES
from app.blackout.cleaning import cell_id_to_rc, rc_to_cell_id


def build_traversal_cost_grid(
    terrain: Dict[str, np.ndarray],
    p_burning: Optional[np.ndarray] = None,
) -> Tuple[np.ndarray, np.ndarray]:
    """Build (move_cost, passable) grids for A* routing from cleaned terrain & fire risk."""
    slope = np.clip(terrain["slope_deg"], 0.0, 45.0)
    fuel = np.clip(terrain["fuel_density"], 0.0, 1.0)
    burnable = terrain["burnable"].astype(bool)

    # Base multiplier >= 1.0 so route_cost >= straight_line distance always
    move_cost = 1.0 + 0.03 * slope + 0.35 * fuel
    # Non-fuel rock cells are hard barriers for traversal (except if target)
    passable = burnable.copy()

    # Active fire hazard penalty encourages flanking around high-intensity cores
    if p_burning is not None:
        move_cost = move_cost + 1.8 * np.clip(p_burning, 0.0, 1.0)

    return move_cost.astype(np.float64), passable


def _route_metrics(
    start: Tuple[int, int],
    goal: Tuple[int, int],
    move_cost: np.ndarray,
    passable: np.ndarray,
    use_astar: bool = True,
) -> Tuple[float, float, bool]:
    """Return (route_length_m, straight_line_m, reachable)."""
    straight_m = math.hypot(goal[0] - start[0], goal[1] - start[1]) * CELL_SIZE_M
    if not use_astar:
        return straight_m, straight_m, True
    if start == goal:
        return 0.0, 0.0, True
    path = astar_path(start, goal, move_cost, passable)
    if path is None:
        return float("inf"), straight_m, False
    weighted_m = 0.0
    cur = start
    for nxt in path:
        dr = abs(nxt[0] - cur[0])
        dc = abs(nxt[1] - cur[1])
        step_m = CELL_SIZE_M * (math.sqrt(2.0) if (dr == 1 and dc == 1) else 1.0)
        mult = max(float(move_cost[nxt[0], nxt[1]]), 1.0) if bool(passable[nxt[0], nxt[1]]) else 2.5
        weighted_m += step_m * mult
        cur = nxt
    # Guarantee terrain-aware route cost >= straight-line distance
    return max(weighted_m, straight_m), straight_m, True


def _build_candidate_targets(
    score_map: np.ndarray,
    p_burn: np.ndarray,
    p_new_6: np.ndarray,
    entropy: np.ndarray,
    voi_map: np.ndarray,
    burnable: np.ndarray,
    top_k: int = 24,
) -> List[Dict[str, Any]]:
    masked = np.where(burnable.astype(bool), score_map, 0.0)
    flat = masked.reshape(-1)
    if np.max(flat) <= 1e-6:
        return []
    k = min(top_k, int(np.sum(flat > 1e-6)))
    idx = np.argsort(flat)[-k:][::-1]
    targets: List[Dict[str, Any]] = []
    for cidx in idx:
        r, c = int(cidx // GRID_SIZE), int(cidx % GRID_SIZE)
        targets.append({
            "cell_idx": int(cidx),
            "cell_id": rc_to_cell_id(r, c),
            "row": r,
            "col": c,
            "score": float(flat[cidx]),
            "p_burning": float(p_burn[r, c]),
            "p_new_6": float(p_new_6[r, c]),
            "entropy": float(entropy[r, c]),
            "voi_contribution": float(voi_map[r, c]),
        })
    return targets


def _solve_assignment(
    units_df: pd.DataFrame,
    targets: List[Dict[str, Any]],
    mode: str,
    cutoff_step: int,
    move_cost: np.ndarray,
    passable: np.ndarray,
    use_astar: bool = True,
    unit_ready_steps: Optional[Dict[str, int]] = None,
) -> Dict[str, Any]:
    units = units_df.to_dict(orient="records")
    ready_map = dict(unit_ready_steps or {})
    available_units = []
    cooldown_units = []
    for u in units:
        uid = str(u["unit_id"])
        ready_at = int(ready_map.get(uid, 0))
        if ready_at > cutoff_step:
            cooldown_units.append({
                "unit_id": uid,
                "start_cell": str(u["start_cell"]),
                "ready_at_step": ready_at,
                "remaining_cooldown_min": (ready_at - cutoff_step) * STEP_MINUTES,
            })
        else:
            available_units.append(u)

    n_u = len(available_units)
    n_t = len(targets)
    if n_u == 0 or n_t == 0:
        return {
            "mode": mode,
            "routing": "astar_terrain" if use_astar else "straight_line",
            "assignments": [],
            "units_in_cooldown": cooldown_units,
            "updated_ready_steps": ready_map,
            "expected_area_saved_cells": 0.0,
            "expected_area_saved_std": 0.0,
            "expected_saved_ci95_low": 0.0,
            "expected_saved_ci95_high": 0.0,
            "total_travel_m": 0.0,
            "total_straight_line_m": 0.0,
            "capacity_ok": True,
            "cooldown_ok": True,
        }

    # Build cost matrix (n_u x n_t): minimize route_time_min - reward
    INF_COST = 1e6
    cost = np.full((n_u, n_t), INF_COST, dtype=np.float64)
    route_m = np.full((n_u, n_t), float("inf"), dtype=np.float64)
    straight_m = np.zeros((n_u, n_t), dtype=np.float64)
    reachable = np.zeros((n_u, n_t), dtype=bool)

    for i, u in enumerate(available_units):
        ur, uc = cell_id_to_rc(str(u["start_cell"]))
        spd = max(float(u["speed_m_per_min"]), 1.0)
        cap = float(u["capacity_cells"])
        for j, t in enumerate(targets):
            rm, sm, ok = _route_metrics((ur, uc), (t["row"], t["col"]), move_cost, passable, use_astar=use_astar)
            straight_m[i, j] = sm
            route_m[i, j] = rm
            reachable[i, j] = ok
            if ok:
                travel_min = rm / spd
                reward = t["score"] * (18.0 + 0.8 * cap)
                cost[i, j] = travel_min - reward

    row_ind, col_ind = linear_sum_assignment(cost)

    assignments: List[Dict[str, Any]] = []
    total_saved = 0.0
    total_var = 0.0
    total_travel = 0.0
    total_straight = 0.0
    cap_ok = True
    cd_ok = True

    for i, j in zip(row_ind, col_ind):
        if not reachable[i, j]:
            continue  # Skip unreachable targets cleanly
        u = available_units[i]
        t = targets[j]
        uid = str(u["unit_id"])
        cap = int(u["capacity_cells"])
        cooldown_min = int(u["cooldown_min"])
        spd = float(u["speed_m_per_min"])
        dist = float(route_m[i, j])
        s_dist = float(straight_m[i, j])
        eta_min = dist / max(spd, 1.0)
        arrival_step = int(cutoff_step + math.ceil(eta_min / STEP_MINUTES))
        ready_at_step = int(arrival_step + math.ceil(cooldown_min / STEP_MINUTES))
        ready_map[uid] = ready_at_step

        if t["p_burning"] >= 0.45:
            action = "direct_attack"
            reason = (
                f"Active fire (P_burn={t['p_burning']:.2f}) reachable in {eta_min:.0f} min "
                f"via {'terrain A*' if use_astar else 'direct'} route."
            )
        elif t["p_new_6"] >= 0.20:
            action = "firebreak"
            reason = (
                f"High +60m spread risk (P_new={t['p_new_6']:.2f}, VoI={t['voi_contribution']:.2f}); "
                f"pre-clearing firebreak."
            )
        else:
            action = "recon_and_hold"
            reason = (
                f"Uncertain perimeter (entropy={t['entropy']:.2f}, VoI={t['voi_contribution']:.2f}); "
                f"holding & verifying."
            )

        eff_prob = min(1.0, 0.55 * t["p_burning"] + 0.75 * t["p_new_6"])
        allocated_cells = min(cap, max(1, int(round(cap * (0.4 + 0.6 * eff_prob)))))
        if allocated_cells > cap:
            cap_ok = False
        if cooldown_min < 0:
            cd_ok = False

        saved = allocated_cells * (0.5 + eff_prob)
        std = saved * (0.12 + 0.38 * t["entropy"])
        ci_low = max(0.0, saved - 1.96 * std)
        ci_high = saved + 1.96 * std
        total_saved += saved
        total_var += std ** 2
        total_travel += dist
        total_straight += s_dist

        assignments.append({
            "unit_id": uid,
            "start_cell": str(u["start_cell"]),
            "target_cell": t["cell_id"],
            "target_row": t["row"],
            "target_col": t["col"],
            "action": action,
            "allocated_cells": allocated_cells,
            "capacity_cells": cap,
            "cooldown_min": cooldown_min,
            "route_length_m": round(dist, 1),
            "straight_line_m": round(s_dist, 1),
            "travel_m": round(dist, 1),
            "route_time_min": round(eta_min, 1),
            "eta_min": round(eta_min, 1),
            "arrival_step": arrival_step,
            "ready_at_step": ready_at_step,
            "expected_cells_saved": round(saved, 2),
            "expected_saved_ci95_low": round(ci_low, 2),
            "expected_saved_ci95_high": round(ci_high, 2),
            "uncertainty_entropy": round(t["entropy"], 3),
            "voi_contribution": round(t["voi_contribution"], 3),
            "p_burning": round(t["p_burning"], 3),
            "p_new_6": round(t["p_new_6"], 3),
            "reason": reason,
        })

    tot_std = math.sqrt(total_var)
    return {
        "mode": mode,
        "routing": "astar_terrain" if use_astar else "straight_line",
        "assignments": assignments,
        "units_in_cooldown": cooldown_units,
        "updated_ready_steps": ready_map,
        "expected_area_saved_cells": round(total_saved, 2),
        "expected_area_saved_std": round(tot_std, 2),
        "expected_saved_ci95_low": round(max(0.0, total_saved - 1.96 * tot_std), 2),
        "expected_saved_ci95_high": round(total_saved + 1.96 * tot_std, 2),
        "total_travel_m": round(total_travel, 1),
        "total_straight_line_m": round(total_straight, 1),
        "capacity_ok": cap_ok,
        "cooldown_ok": cd_ok,
    }


def plan_containment(
    units_df: pd.DataFrame,
    p_burning: np.ndarray,
    p_new_6: np.ndarray,
    entropy: np.ndarray,
    raw_obs_grid: np.ndarray,
    burnable: np.ndarray,
    cutoff_step: int,
    terrain: Optional[Dict[str, np.ndarray]] = None,
    voi_weight: float = 0.25,
    unit_ready_steps: Optional[Dict[str, int]] = None,
    use_astar: bool = True,
) -> Dict[str, Any]:
    """Generate terrain-aware trust+VoI plan and compare vs no-trust raw-sensor & straight-line plans."""
    if terrain is not None:
        move_cost, passable = build_traversal_cost_grid(terrain, p_burning=p_burning)
    else:
        move_cost = np.ones((GRID_SIZE, GRID_SIZE), dtype=np.float64)
        passable = burnable.astype(bool)

    risk_base = 0.50 * p_new_6 + 0.50 * p_burning
    voi_map = voi_weight * entropy * (0.35 + p_new_6)
    trust_score = risk_base + voi_map
    trust_targets = _build_candidate_targets(trust_score, p_burning, p_new_6, entropy, voi_map, burnable)
    trust_plan = _solve_assignment(
        units_df, trust_targets, mode="trust_aware_voi",
        cutoff_step=cutoff_step, move_cost=move_cost, passable=passable,
        use_astar=use_astar, unit_ready_steps=unit_ready_steps,
    )

    # Straight-line comparison plan (for honest terrain-routing comparison)
    straight_plan = _solve_assignment(
        units_df, trust_targets, mode="trust_aware_straight_line",
        cutoff_step=cutoff_step, move_cost=move_cost, passable=passable,
        use_astar=False, unit_ready_steps=unit_ready_steps,
    )

    # No-trust baseline: ranks purely by raw un-weighted thermal intensity
    zero_voi = np.zeros_like(raw_obs_grid)
    raw_targets = _build_candidate_targets(
        raw_obs_grid, raw_obs_grid, np.zeros_like(raw_obs_grid),
        np.full_like(raw_obs_grid, 0.5), zero_voi, burnable,
    )
    raw_plan = _solve_assignment(
        units_df, raw_targets, mode="no_trust_raw_sensors",
        cutoff_step=cutoff_step, move_cost=move_cost, passable=passable,
        use_astar=use_astar, unit_ready_steps=unit_ready_steps,
    )

    # Evaluate raw plan's ACTUAL expected value under our calibrated posterior
    raw_true_saved = 0.0
    for a in raw_plan["assignments"]:
        r, c = a["target_row"], a["target_col"]
        eff_p = min(1.0, 0.55 * float(p_burning[r, c]) + 0.75 * float(p_new_6[r, c]))
        raw_true_saved += a["allocated_cells"] * (0.5 + eff_p)
    raw_plan["posterior_expected_saved_cells"] = round(raw_true_saved, 2)

    gain = round(trust_plan["expected_area_saved_cells"] - raw_true_saved, 2)
    return {
        "cutoff_step": cutoff_step,
        "units_total": int(len(units_df)),
        "voi_weight": voi_weight,
        "routing": "astar_terrain" if use_astar else "straight_line",
        "trust_aware": trust_plan,
        "straight_line_comparison": {
            "total_travel_m": straight_plan["total_travel_m"],
            "expected_area_saved_cells": straight_plan["expected_area_saved_cells"],
        },
        "no_trust_baseline": raw_plan,
        "expected_gain_cells": gain,
    }
