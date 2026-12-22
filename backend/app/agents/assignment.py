"""Target selection and strategy dispatcher for firefighting unit coordination."""

from __future__ import annotations

from typing import Dict, List, Optional, Tuple

import numpy as np

from app.agents.unit import FirefightingUnit
from app.simulation.grid import CellState, SimulationGrid


def select_candidate_targets(
    grid: SimulationGrid,
    max_targets: int = 24,
    vulnerability_map: Optional[np.ndarray] = None,
    already_claimed: Optional[set[Tuple[int, int]]] = None,
) -> List[Tuple[int, int]]:
    """Select active burning cells prioritised by threat/vulnerability and intensity."""
    rs, cs = np.nonzero(grid.state == CellState.BURNING)
    if len(rs) == 0:
        return []

    claimed = already_claimed or set()
    scored = []
    for r_idx, c_idx in zip(rs, cs):
        r, c = int(r_idx), int(c_idx)
        if (r, c) in claimed:
            continue
        consequence = float(grid.env.ecological_value[r, c] + grid.env.infrastructure_value[r, c])
        vuln = float(vulnerability_map[r, c]) if vulnerability_map is not None else 0.0
        intensity = float(grid.intensity[r, c])
        # Frontier bonus: burning cells adjacent to unburned fuel
        unburned_adj = 0
        for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            nr, nc = r + dr, c + dc
            if grid.in_bounds(nr, nc) and grid.state[nr, nc] == CellState.UNBURNED:
                unburned_adj += 1
        score = 1.5 * vuln + 0.8 * consequence + 0.6 * intensity + 0.35 * unburned_adj
        scored.append((score, (r, c)))

    scored.sort(key=lambda item: item[0], reverse=True)
    return [cell for _, cell in scored[:max_targets]]


def select_firebreak_targets(
    grid: SimulationGrid,
    weather_to_vector: Tuple[float, float],
    max_targets: int = 12,
    vulnerability_map: Optional[np.ndarray] = None,
    already_claimed: Optional[set[Tuple[int, int]]] = None,
) -> List[Tuple[int, int]]:
    """Select UNBURNED cells 2-3 steps downwind ahead of the active fire front.

    Used by the Hungarian optimiser to place defensive 3-5 cell firebreak lines.
    """
    rs, cs = np.nonzero(grid.state == CellState.BURNING)
    if len(rs) == 0:
        return []

    w_dr, w_dc = weather_to_vector
    step_r = int(round(w_dr * 2.0))
    step_c = int(round(w_dc * 2.0))
    if step_r == 0 and step_c == 0:
        step_r = -2

    claimed = already_claimed or set()
    candidates: Dict[Tuple[int, int], float] = {}
    for r_idx, c_idx in zip(rs, cs):
        fr, fc = int(r_idx) + step_r, int(c_idx) + step_c
        if not grid.in_bounds(fr, fc):
            continue
        if (fr, fc) in claimed:
            continue
        if grid.state[fr, fc] != CellState.UNBURNED:
            continue
        if grid.env.fuel_type[fr, fc] == 0:
            continue
        vuln = float(vulnerability_map[fr, fc]) if vulnerability_map is not None else 0.0
        cons = float(grid.env.ecological_value[fr, fc] + grid.env.infrastructure_value[fr, fc])
        score = 2.0 * vuln + 1.0 * cons + 0.5 * float(grid.intensity[int(r_idx), int(c_idx)])
        if (fr, fc) not in candidates or score > candidates[(fr, fc)]:
            candidates[(fr, fc)] = score

    ranked = sorted(candidates.items(), key=lambda item: item[1], reverse=True)
    return [cell for cell, _ in ranked[:max_targets]]


def select_mc_firebreak_targets(
    grid: SimulationGrid,
    burn_prob_map: np.ndarray,
    weather_to_vector: Tuple[float, float],
    max_targets: int = 12,
    vulnerability_map: Optional[np.ndarray] = None,
    already_claimed: Optional[set[Tuple[int, int]]] = None,
) -> Tuple[List[Tuple[int, int]], Dict[Tuple[int, int], float]]:
    """Select UNBURNED cells intersecting the Monte Carlo predicted burn path.

    Also returns a fast counterfactual score (expected downstream area/consequence saved)
    for each candidate target based on local burn-probability mass downwind.
    """
    rs, cs = np.nonzero(grid.state == CellState.BURNING)
    if len(rs) == 0:
        return [], {}

    n = grid.size
    w_dr, w_dc = weather_to_vector
    claimed = already_claimed or set()

    # Candidate ring: unburned cells adjacent to or 2-4 steps ahead of burning front
    # that carry high Monte Carlo burn probability (0.15..0.95).
    # Use a simple distance band from active fire via bounding checks.
    candidates: Dict[Tuple[int, int], float] = {}
    burn_mask = grid.state == CellState.BURNING
    unburned_fuel = (grid.state == CellState.UNBURNED) & (grid.env.fuel_type != 0)

    # Vectorised proximity band (2 to 4 cells away from burning cells)
    near_front = np.zeros((n, n), dtype=bool)
    for dr in range(-4, 5):
        for dc in range(-4, 5):
            if dr == 0 and dc == 0:
                continue
            d2 = dr * dr + dc * dc
            if d2 < 2 or d2 > 16:
                continue
            src_r0, src_r1 = max(0, -dr), n - max(0, dr)
            src_c0, src_c1 = max(0, -dc), n - max(0, dc)
            tgt_r0, tgt_r1 = max(0, dr), n - max(0, -dr)
            tgt_c0, tgt_c1 = max(0, dc), n - max(0, -dc)
            near_front[tgt_r0:tgt_r1, tgt_c0:tgt_c1] |= burn_mask[src_r0:src_r1, src_c0:src_c1]

    cand_mask = unburned_fuel & near_front & (burn_prob_map >= 0.15)
    cand_rs, cand_cs = np.nonzero(cand_mask)
    if len(cand_rs) == 0:
        # Fallback to downwind 2-cell offset if MC probability is low
        fb = select_firebreak_targets(
            grid, weather_to_vector, max_targets, vulnerability_map, already_claimed
        )
        return fb, {c: 0.5 for c in fb}

    # Counterfactual lookahead proxy: sum of burn_prob * consequence in a 5x5 downwind cone
    cons_map = 0.25 + 0.75 * np.clip(
        0.45 * grid.env.ecological_value + 0.55 * grid.env.infrastructure_value, 0.0, 1.0
    )
    threat_field = burn_prob_map * cons_map

    for r_idx, c_idx in zip(cand_rs, cand_cs):
        r, c = int(r_idx), int(c_idx)
        if (r, c) in claimed:
            continue
        p_here = float(burn_prob_map[r, c])
        # Sum threatened cells within a 5x5 patch biased downwind
        expected_saved = 0.0
        for dr in range(-2, 4):
            for dc in range(-2, 4):
                nr = r + int(round(dr + w_dr * 1.5))
                nc = c + int(round(dc + w_dc * 1.5))
                if 0 <= nr < n and 0 <= nc < n and unburned_fuel[nr, nc]:
                    expected_saved += float(threat_field[nr, nc])
        # Normalise roughly into [0, 2]
        vuln = float(vulnerability_map[r, c]) if vulnerability_map is not None else 0.0
        score = expected_saved * 0.12 + 1.2 * vuln + 0.8 * p_here
        candidates[(r, c)] = score

    ranked = sorted(candidates.items(), key=lambda item: item[1], reverse=True)
    top = ranked[:max_targets]
    return [cell for cell, _ in top], {cell: sc for cell, sc in top}


def assign_random_strategy(
    units: List[FirefightingUnit],
    targets: List[Tuple[int, int]],
    rng: np.random.Generator,
) -> Dict[str, Tuple[int, int]]:
    """Baseline B: Seeded random unique assignment of available units to candidate targets."""
    if not units or not targets:
        return {}
    pool = list(targets)
    rng.shuffle(pool)
    assignments: Dict[str, Tuple[int, int]] = {}
    for unit, target in zip(units, pool):
        assignments[unit.unit_id] = target
    return assignments
