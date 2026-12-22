"""Hungarian (linear sum) assignment solver (Strategy D).

Uses scipy.optimize.linear_sum_assignment when SciPy is installed, and falls back
to an exact O(n^3) Kuhn-Munkres implementation in pure Python/NumPy otherwise.
"""

from __future__ import annotations

from typing import Dict, List, Tuple

import numpy as np

from app.agents.unit import FirefightingUnit


def _hungarian_exact_fallback(cost_matrix: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    """Exact minimum-cost assignment (Jonker-Volgenant / Kuhn-Munkres algorithm).

    Handles rectangular matrices (rows <= cols or rows > cols).
    """
    cost = np.asarray(cost_matrix, dtype=np.float64)
    transposed = False
    if cost.shape[0] > cost.shape[1]:
        cost = cost.T
        transposed = True

    n, m = cost.shape
    # 1-indexed arrays for classic potentials algorithm
    u = np.zeros(n + 1, dtype=np.float64)
    v = np.zeros(m + 1, dtype=np.float64)
    p = np.zeros(m + 1, dtype=np.int64)
    way = np.zeros(m + 1, dtype=np.int64)

    for i in range(1, n + 1):
        p[0] = i
        j0 = 0
        minv = np.full(m + 1, np.inf, dtype=np.float64)
        used = np.zeros(m + 1, dtype=bool)
        while True:
            used[j0] = True
            i0 = p[j0]
            delta = np.inf
            j1 = 0
            for j in range(1, m + 1):
                if not used[j]:
                    cur = cost[i0 - 1, j - 1] - u[i0] - v[j]
                    if cur < minv[j]:
                        minv[j] = cur
                        way[j] = j0
                    if minv[j] < delta:
                        delta = minv[j]
                        j1 = j
            for j in range(0, m + 1):
                if used[j]:
                    u[p[j]] += delta
                    v[j] -= delta
                else:
                    minv[j] -= delta
            j0 = j1
            if p[j0] == 0:
                break
        while True:
            j1 = way[j0]
            p[j0] = p[j1]
            j0 = j1
            if j0 == 0:
                break

    row_ind = []
    col_ind = []
    for j in range(1, m + 1):
        if p[j] != 0:
            row_ind.append(int(p[j] - 1))
            col_ind.append(int(j - 1))

    order = np.argsort(row_ind)
    rows_arr = np.asarray(row_ind, dtype=np.int64)[order]
    cols_arr = np.asarray(col_ind, dtype=np.int64)[order]

    if transposed:
        return cols_arr, rows_arr
    return rows_arr, cols_arr


def linear_sum_assignment_exact(cost_matrix: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    try:
        from scipy.optimize import linear_sum_assignment  # type: ignore

        return linear_sum_assignment(cost_matrix)
    except ImportError:
        return _hungarian_exact_fallback(cost_matrix)


def solve_hungarian_assignment(
    units: List[FirefightingUnit],
    targets: List[Tuple[int, int]],
    cost_matrix: np.ndarray,
) -> Dict[str, Tuple[int, int]]:
    """Compute globally optimal minimum-cost matching between units and targets."""
    if not units or not targets or cost_matrix.size == 0:
        return {}
    row_ind, col_ind = linear_sum_assignment_exact(cost_matrix)
    assignments: Dict[str, Tuple[int, int]] = {}
    for r, c in zip(row_ind, col_ind):
        assignments[units[int(r)].unit_id] = targets[int(c)]
    return assignments
