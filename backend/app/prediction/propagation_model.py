"""Monte Carlo wildfire propagation probability estimator (Milestone 6B).

For each cell c and horizon H:
    P_burn(c, H) = (Runs where cell c burns by H) / (Total Monte Carlo runs)
"""

from __future__ import annotations

from typing import Any, Dict

import numpy as np

from app.simulation.fire_engine import FireEngine
from app.simulation.grid import CellState, SimulationGrid
from app.simulation.weather_model import WeatherTimeline


def estimate_burn_probability(
    initial_grid: SimulationGrid,
    weather_timeline: WeatherTimeline,
    cfg: Dict[str, Any],
    seed: int = 42,
    num_runs: int | None = None,
    horizon_steps: int | None = None,
    start_step: int = 0,
) -> np.ndarray:
    """Estimate per-cell future burn probability via Monte Carlo simulation."""
    pred_cfg = cfg.get("prediction", {})
    runs = int(num_runs if num_runs is not None else pred_cfg.get("monte_carlo_runs", 20))
    horizon = int(horizon_steps if horizon_steps is not None else pred_cfg.get("horizon_steps", 24))
    runs = max(1, runs)
    horizon = max(1, horizon)

    engine = FireEngine(cfg)
    burn_counts = np.zeros((initial_grid.size, initial_grid.size), dtype=np.float32)

    ss = np.random.SeedSequence(seed)
    child_seeds = ss.spawn(runs)

    for child_seed in child_seeds:
        rng = np.random.default_rng(child_seed)
        g = initial_grid.copy()
        for t in range(horizon):
            if g.count_state(CellState.BURNING) == 0:
                break
            w = weather_timeline.at_step(start_step + t)
            engine.step(g, w, rng)
        burn_counts += g.burned_ever.astype(np.float32)

    return np.clip(burn_counts / float(runs), 0.0, 1.0)
