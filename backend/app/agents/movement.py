"""Grid movement and A* pathfinding accounting for terrain difficulty and obstacles."""

from __future__ import annotations

import heapq
import math
from typing import Dict, List, Optional, Tuple

import numpy as np

from app.agents.unit import FirefightingUnit, UnitStatus
from app.simulation.grid import SimulationGrid

MOVES_8 = [
    (-1, 0, 1.0),
    (1, 0, 1.0),
    (0, -1, 1.0),
    (0, 1, 1.0),
    (-1, -1, math.sqrt(2.0)),
    (-1, 1, math.sqrt(2.0)),
    (1, -1, math.sqrt(2.0)),
    (1, 1, math.sqrt(2.0)),
]


def _octile_heuristic(a: Tuple[int, int], b: Tuple[int, int]) -> float:
    dr = abs(a[0] - b[0])
    dc = abs(a[1] - b[1])
    return max(dr, dc) + (math.sqrt(2.0) - 1.0) * min(dr, dc)


def astar_path(
    start: Tuple[int, int],
    goal: Tuple[int, int],
    move_cost: np.ndarray,
    passable: np.ndarray,
) -> Optional[List[Tuple[int, int]]]:
    """Compute a minimum-cost 8-connected path using A*.

    Returns a list of cells excluding `start` and including `goal`, or None if unreachable.
    Note: `goal` itself is allowed even if its terrain flag is tight, as long as it is in bounds.
    """
    n_rows, n_cols = passable.shape
    sr, sc = start
    gr, gc = goal
    if not (0 <= sr < n_rows and 0 <= sc < n_cols and 0 <= gr < n_cols and 0 <= gc < n_cols):
        return None
    if start == goal:
        return []

    open_heap: List[Tuple[float, float, Tuple[int, int]]] = []
    heapq.heappush(open_heap, (_octile_heuristic(start, goal), 0.0, start))
    came_from: Dict[Tuple[int, int], Tuple[int, int]] = {}
    g_score: Dict[Tuple[int, int], float] = {start: 0.0}
    closed = set()

    while open_heap:
        _, g_cur, current = heapq.heappop(open_heap)
        if current in closed:
            continue
        if current == goal:
            path: List[Tuple[int, int]] = []
            cur = current
            while cur in came_from:
                path.append(cur)
                cur = came_from[cur]
            path.reverse()
            return path
        closed.add(current)

        cr, cc = current
        for dr, dc, step_len in MOVES_8:
            nr, nc = cr + dr, cc + dc
            if not (0 <= nr < n_rows and 0 <= nc < n_cols):
                continue
            nxt = (nr, nc)
            if nxt in closed:
                continue
            if nxt != goal and not bool(passable[nr, nc]):
                continue
            terrain = float(move_cost[nr, nc]) if bool(passable[nr, nc]) else 5.0
            tentative_g = g_cur + step_len * max(terrain, 0.5)
            if tentative_g < g_score.get(nxt, float("inf")):
                came_from[nxt] = current
                g_score[nxt] = tentative_g
                f = tentative_g + _octile_heuristic(nxt, goal)
                heapq.heappush(open_heap, (f, tentative_g, nxt))

    return None


def astar_cost(
    start: Tuple[int, int],
    goal: Tuple[int, int],
    move_cost: np.ndarray,
    passable: np.ndarray,
) -> float:
    """Return the terrain-weighted A* path cost (metres-equivalent) or inf if unreachable."""
    if start == goal:
        return 0.0
    path = astar_path(start, goal, move_cost, passable)
    if path is None:
        return float("inf")
    total = 0.0
    cur = start
    for nxt in path:
        dr = abs(nxt[0] - cur[0])
        dc = abs(nxt[1] - cur[1])
        step_len = math.sqrt(2.0) if (dr == 1 and dc == 1) else 1.0
        terrain = float(move_cost[nxt[0], nxt[1]]) if bool(passable[nxt[0], nxt[1]]) else 5.0
        total += step_len * max(terrain, 0.5)
        cur = nxt
    return total


def advance_unit_along_path(
    unit: FirefightingUnit,
    grid: SimulationGrid,
) -> bool:
    """Move a unit along its path within its single-step movement budget.

    Returns True if the unit reached its target this step.
    """
    if unit.target is None:
        return False
    is_depot_trip = unit.status == UnitStatus.RETURNING_TO_DEPOT
    if unit.position == unit.target:
        unit.path = []
        if is_depot_trip:
            unit.begin_refill()
        else:
            unit.status = UnitStatus.OPERATING
        return True

    if not unit.path:
        computed = astar_path(
            unit.position,
            unit.target,
            grid.env.move_cost,
            grid.env.passable,
        )
        if computed is None:
            unit.release(enter_cooldown=False)
            return False
        unit.path = computed

    if not is_depot_trip:
        unit.status = UnitStatus.MOVING
    budget_m = unit.speed_m_per_step
    cell_size = grid.env.cell_size_m

    while unit.path and budget_m > 0.0:
        nxt = unit.path[0]
        dr = abs(nxt[0] - unit.position[0])
        dc = abs(nxt[1] - unit.position[1])
        dist_m = cell_size * (math.sqrt(2.0) if (dr == 1 and dc == 1) else 1.0)
        terrain_mult = float(grid.env.move_cost[nxt[0], nxt[1]]) if bool(grid.env.passable[nxt[0], nxt[1]]) else 2.5
        effective_cost_m = dist_m * min(max(terrain_mult, 0.8), 2.5) * 0.75

        if effective_cost_m <= budget_m or (unit.position != unit.target and budget_m >= unit.speed_m_per_step * 0.5):
            unit.position = nxt
            unit.path.pop(0)
            unit.total_distance_m += dist_m
            budget_m -= effective_cost_m
        else:
            break

    if unit.position == unit.target:
        unit.path = []
        if is_depot_trip:
            unit.begin_refill()
        else:
            unit.status = UnitStatus.OPERATING
        return True
    return False
