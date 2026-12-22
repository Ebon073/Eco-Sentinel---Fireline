"""Assignment cost functions using A* terrain-weighted path cost (not straight-line)."""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from app.agents.movement import astar_cost
from app.agents.unit import FirefightingUnit
from app.simulation.grid import SimulationGrid


def euclidean_distance_cells(a: Tuple[int, int], b: Tuple[int, int]) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


def build_distance_cost_matrix(
    units: List[FirefightingUnit],
    targets: List[Tuple[int, int]],
    grid: SimulationGrid,
) -> np.ndarray:
    """Cost matrix purely by travel distance (metres) for the Greedy baseline."""
    mat = np.zeros((len(units), len(targets)), dtype=np.float64)
    cell_m = grid.env.cell_size_m
    for i, u in enumerate(units):
        for j, t in enumerate(targets):
            mat[i, j] = euclidean_distance_cells(u.position, t) * cell_m
    return mat


def build_risk_aware_cost_matrix(
    units: List[FirefightingUnit],
    targets: List[Tuple[int, int]],
    grid: SimulationGrid,
    weights: Dict[str, Any] | None = None,
    vulnerability_map: Optional[np.ndarray] = None,
    use_astar_cost: bool = True,
    expected_saved_map: Optional[Dict[Tuple[int, int], float]] = None,
) -> np.ndarray:
    """Risk-aware cost matrix for Hungarian optimisation using A* path cost.

    Lower cost = higher priority assignment.
    Incorporates normalised A* terrain-weighted travel cost, fire intensity,
    vulnerability threat, ecological/infrastructure consequence, counterfactual
    expected area saved, and remaining unit resource.
    """
    w = weights or {}
    w_travel = float(w.get("travel_cost", 1.0))
    w_int = float(w.get("intensity_penalty", 0.45))
    w_vuln = float(w.get("vulnerability_priority", 2.5))
    w_cons = float(w.get("consequence_priority", 1.5))
    w_res = float(w.get("resource_penalty", 0.4))
    w_cf = float(w.get("counterfactual_priority", 1.8))

    max_dist_cells = max(math.hypot(grid.size, grid.size) * 1.8, 1.0)
    max_saved = max(expected_saved_map.values(), default=1.0) if expected_saved_map else 1.0
    max_saved = max(max_saved, 1e-6)
    mat = np.zeros((len(units), len(targets)), dtype=np.float64)

    for i, u in enumerate(units):
        res_frac = u.remaining_resource / max(u.capacity, 1e-6)
        res_penalty = w_res * (1.0 - res_frac)
        for j, (tr, tc) in enumerate(targets):
            if use_astar_cost:
                path_c = astar_cost(u.position, (tr, tc), grid.env.move_cost, grid.env.passable)
                if not math.isfinite(path_c):
                    dist_norm = 5.0
                else:
                    dist_norm = path_c / max_dist_cells
            else:
                dist_norm = euclidean_distance_cells(u.position, (tr, tc)) / max_dist_cells

            intensity_norm = float(np.clip(grid.intensity[tr, tc] / 2.5, 0.0, 1.0))
            vuln = float(vulnerability_map[tr, tc]) if vulnerability_map is not None else 0.0
            consequence = float(
                np.clip(
                    0.5 * (grid.env.ecological_value[tr, tc] + grid.env.infrastructure_value[tr, tc]),
                    0.0,
                    1.0,
                )
            )
            saved_norm = (
                float(expected_saved_map.get((tr, tc), 0.0)) / max_saved
                if expected_saved_map
                else 0.0
            )
            score = (
                w_travel * dist_norm
                + w_int * intensity_norm
                + res_penalty
                - w_vuln * vuln
                - w_cons * consequence
                - w_cf * saved_norm
            )
            mat[i, j] = score + (w_vuln + w_cons + w_cf + 1.0)

    return np.maximum(mat, 0.0)
