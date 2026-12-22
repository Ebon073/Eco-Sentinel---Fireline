"""Milestone 4 & 7 — Pathfinding and assignment optimisation tests."""

from __future__ import annotations

import numpy as np

from app.agents.movement import astar_path
from app.agents.unit import FirefightingUnit
from app.optimisation.greedy import solve_greedy_assignment
from app.optimisation.hungarian import solve_hungarian_assignment


def test_astar_avoids_impassable_barrier():
    move_cost = np.ones((10, 10), dtype=np.float32)
    passable = np.ones((10, 10), dtype=bool)
    # Wall at col 5 except row 8
    passable[:8, 5] = False
    path = astar_path((2, 2), (2, 8), move_cost, passable)
    assert path is not None
    assert path[-1] == (2, 8)
    # Verify no intermediate cell is impassable
    for cell in path[:-1]:
        assert passable[cell[0], cell[1]]


def test_hungarian_exact_optimality():
    units = [
        FirefightingUnit("U1", (0, 0), 300.0, 100.0),
        FirefightingUnit("U2", (0, 1), 300.0, 100.0),
        FirefightingUnit("U3", (0, 2), 300.0, 100.0),
    ]
    targets = [(1, 0), (1, 1), (1, 2)]
    # Known optimal matching: U1->T1 (1), U2->T2 (2), U3->T0 (3), total cost = 6
    cost = np.array([
        [10.0, 1.0, 9.0],
        [8.0, 7.0, 2.0],
        [3.0, 6.0, 5.0],
    ])
    assign = solve_hungarian_assignment(units, targets, cost)
    assert assign["U1"] == (1, 1)
    assert assign["U2"] == (1, 2)
    assert assign["U3"] == (1, 0)


def test_greedy_produces_unique_valid_assignments():
    units = [
        FirefightingUnit("U1", (0, 0), 300.0, 100.0),
        FirefightingUnit("U2", (0, 1), 300.0, 100.0),
    ]
    targets = [(1, 0), (1, 1), (1, 2)]
    cost = np.array([
        [1.0, 5.0, 9.0],
        [1.0, 2.0, 8.0],
    ])
    assign = solve_greedy_assignment(units, targets, cost)
    assert len(assign) == 2
    assert len(set(assign.values())) == 2  # no conflicting target assignment


def test_greedy_firebreak_strategy_runs_and_builds_firebreaks():
    from app.simulation.simulation_runner import run_simulation

    res = run_simulation(
        strategy="greedy_firebreak",
        seed=42,
        scenario="normal",
        duration_hours=6.0,
        record_frames=False,
        compute_risk_maps=False,
        save_outputs=False,
    )
    assert res["metrics"]["total_firebreaks_built"] > 0
    assert res["metrics"]["contained_cells"] > 0
