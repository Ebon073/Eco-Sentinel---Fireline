"""Greedy baseline assignment (Strategy C)."""

from __future__ import annotations

from typing import Dict, List, Tuple

import numpy as np

from app.agents.unit import FirefightingUnit


def solve_greedy_assignment(
    units: List[FirefightingUnit],
    targets: List[Tuple[int, int]],
    cost_matrix: np.ndarray,
) -> Dict[str, Tuple[int, int]]:
    """Iteratively assign each unit to its lowest-cost remaining target."""
    if not units or not targets or cost_matrix.size == 0:
        return {}

    n_units, n_targets = cost_matrix.shape
    used_targets: set[int] = set()
    assignments: Dict[str, Tuple[int, int]] = {}

    for i in range(n_units):
        best_j = -1
        best_cost = float("inf")
        for j in range(n_targets):
            if j in used_targets:
                continue
            c = float(cost_matrix[i, j])
            if c < best_cost:
                best_cost = c
                best_j = j
        if best_j >= 0:
            used_targets.add(best_j)
            assignments[units[i].unit_id] = targets[best_j]

    return assignments
