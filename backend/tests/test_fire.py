"""Milestone 2 — Wildfire cellular automaton tests."""

from __future__ import annotations

import numpy as np

from app.config import load_config
from app.data.grid_builder import build_synthetic_environment
from app.simulation.fire_engine import FireEngine
from app.simulation.grid import CellState, SimulationGrid
from app.simulation.weather_model import WeatherState


def _flat_uniform_env(size: int = 32, fuel_code: int = 2, moisture: float = 0.15):
    cfg = load_config()
    cfg["simulation"]["grid_size"] = size
    env = build_synthetic_environment(cfg, seed=1)
    env.elevation = np.full((size, size), 100.0, dtype=np.float32)
    env.slope_deg = np.zeros((size, size), dtype=np.float32)
    env.fuel_type = np.full((size, size), fuel_code, dtype=np.uint8)
    env.fuel_moisture = np.full((size, size), moisture, dtype=np.float32)
    env.fuel_load = np.full((size, size), 1.0, dtype=np.float32)
    env.passable = np.ones((size, size), dtype=bool)
    return cfg, env


def test_non_fuel_barrier_blocks_spread():
    cfg, env = _flat_uniform_env(size=20)
    # Vertical non-fuel wall dividing grid at column 10
    env.fuel_type[:, 10] = 0
    env.fuel_load[:, 10] = 0.0
    grid = SimulationGrid.from_environment(env, initial_ignition=[(10, 5)])
    engine = FireEngine(cfg)
    weather = WeatherState(wind_speed_mps=10.0, wind_from_deg=270.0)  # blowing East
    rng = np.random.default_rng(7)
    for _ in range(25):
        engine.step(grid, weather, rng)
    # No cell east of the wall should have burned
    assert not np.any(grid.burned_ever[:, 11:])


def test_fuel_depletion_and_no_reignition():
    cfg, env = _flat_uniform_env(size=12)
    # Isolate single burning cell with non-fuel around it
    env.fuel_type[:, :] = 0
    env.fuel_load[:, :] = 0.0
    env.fuel_type[6, 6] = 2
    env.fuel_load[6, 6] = 1.0
    grid = SimulationGrid.from_environment(env, initial_ignition=[(6, 6)])
    engine = FireEngine(cfg)
    rng = np.random.default_rng(1)
    weather = WeatherState(wind_speed_mps=0.0)

    for _ in range(20):
        engine.step(grid, weather, rng)

    assert grid.state[6, 6] == CellState.BURNED
    assert grid.fuel_remaining[6, 6] <= engine.min_fuel_to_burn
    assert not grid.ignite(6, 6)  # cannot reignite a burned cell


def test_same_seed_determinism():
    cfg, env = _flat_uniform_env(size=32)
    weather = WeatherState(wind_speed_mps=7.0, wind_from_deg=225.0)

    def run_once(seed: int):
        g = SimulationGrid.from_environment(env, initial_ignition=[(16, 16)])
        eng = FireEngine(cfg)
        rng = np.random.default_rng(seed)
        for _ in range(15):
            eng.step(g, weather, rng)
        return g.state.copy()

    s1 = run_once(42)
    s2 = run_once(42)
    assert np.array_equal(s1, s2)


def test_wind_direction_bias():
    cfg, env = _flat_uniform_env(size=36)
    weather = WeatherState(wind_speed_mps=12.0, wind_from_deg=270.0)  # wind blows West -> East
    g = SimulationGrid.from_environment(env, initial_ignition=[(18, 18)])
    eng = FireEngine(cfg)
    rng = np.random.default_rng(99)
    for _ in range(10):
        eng.step(g, weather, rng)

    east_burned = int(np.sum(g.burned_ever[:, 19:]))
    west_burned = int(np.sum(g.burned_ever[:, :18]))
    assert east_burned > west_burned


def test_unsuppressed_fire_calibration_band():
    """Verify unsuppressed 12h burn stays in the calibrated 10-30% grid-area band."""
    from app.simulation.simulation_runner import run_simulation

    res = run_simulation(
        strategy="none",
        seed=42,
        scenario="normal",
        duration_hours=12.0,
        record_frames=False,
        compute_risk_maps=False,
        save_outputs=False,
    )
    total_area_km2 = 64 * 64 * 0.01  # 40.96 km2
    burned_fraction = res["metrics"]["final_burned_area_km2"] / total_area_km2
    assert 0.10 <= burned_fraction <= 0.30, (
        f"Unsuppressed burn fraction {burned_fraction:.3f} outside [0.10, 0.30]"
    )
