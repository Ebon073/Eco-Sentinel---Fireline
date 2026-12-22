"""Milestone 3 — Firefighting agent lifecycle, resource, and suppression tests."""

from __future__ import annotations

from app.agents.suppression import SuppressionModel
from app.agents.unit import FirefightingUnit, UnitStatus
from app.config import load_config
from app.data.grid_builder import build_synthetic_environment
from app.simulation.grid import CellState, SimulationGrid


def test_unit_state_transitions_and_resource_limits():
    u = FirefightingUnit("U1", position=(0, 0), speed_m_per_step=300.0, capacity=20.0, cooldown_duration=2, refill_duration=2)
    assert u.is_available
    u.assign((3, 3), path=[(1, 1), (2, 2), (3, 3)])
    assert u.status == UnitStatus.ASSIGNED

    used = u.consume_resource(50.0)
    assert used == 20.0
    assert u.remaining_resource == 0.0
    assert u.needs_refill(0.10)

    # Depot refill lifecycle restores capacity and returns unit to AVAILABLE
    u.send_to_depot((0, 0), path=[])
    assert u.status == UnitStatus.RETURNING_TO_DEPOT
    u.begin_refill()
    assert u.status == UnitStatus.REFILLING
    assert not u.tick_refill()
    assert u.tick_refill()
    assert u.status == UnitStatus.AVAILABLE
    assert u.remaining_resource == 20.0
    assert u.refill_count == 1


def test_firebreak_builds_3_to_5_contained_cells():
    from app.simulation.weather_model import WeatherState

    cfg = load_config()
    env = build_synthetic_environment(cfg, seed=10)
    grid = SimulationGrid.from_environment(env, initial_ignition=[(32, 32)], base_intensity=1.0)
    u = FirefightingUnit("U1", position=(32, 36), speed_m_per_step=350.0, capacity=120.0, cooldown_duration=1)
    u.assign((32, 36), path=[], action_mode="firebreak")
    supp = SuppressionModel(cfg["agents"])
    res = supp.operate(u, grid, weather=WeatherState(wind_speed_mps=6.5, wind_from_deg=270.0))
    assert res["contained"]
    assert 3 <= res["cells_built"] <= 5
    assert u.firebreaks_built == 1
    assert u.status == UnitStatus.COOLDOWN


def test_suppression_contains_burning_cell():
    cfg = load_config()
    env = build_synthetic_environment(cfg, seed=10)
    grid = SimulationGrid.from_environment(env, initial_ignition=[(32, 32)], base_intensity=1.0)
    u = FirefightingUnit("U1", position=(32, 32), speed_m_per_step=350.0, capacity=200.0, cooldown_duration=2)
    u.assign((32, 32), path=[])
    supp = SuppressionModel(cfg["agents"])

    contained = False
    for _ in range(10):
        res = supp.operate(u, grid)
        if res["contained"]:
            contained = True
            break

    assert contained
    assert grid.state[32, 32] == CellState.CONTAINED
    assert u.resource_consumed > 0.0
    assert u.status == UnitStatus.COOLDOWN


def test_unavailable_unit_cannot_be_assigned():
    u = FirefightingUnit("U1", position=(0, 0), speed_m_per_step=300.0, capacity=100.0)
    u.mark_unavailable()
    assert not u.is_available
    try:
        u.assign((5, 5))
        assert False, "Expected ValueError assigning unavailable unit"
    except ValueError:
        pass
