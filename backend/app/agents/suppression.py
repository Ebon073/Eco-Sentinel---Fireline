"""Configurable fire suppression and firebreak construction mechanics.

Supports two actions:
1. Direct suppression: extinguish an active BURNING cell at the unit's position.
2. Firebreak line: construct a line of 3-5 CONTAINED cells perpendicular to the
   wind direction ahead of an advancing fire front (consumes firebreak_resource_cost).
"""

from __future__ import annotations

from typing import Any, Dict, List, Tuple

from app.agents.unit import FirefightingUnit, UnitStatus
from app.simulation.grid import CellState, SimulationGrid
from app.simulation.weather_model import WeatherState


def _perpendicular_step(weather: WeatherState | None) -> Tuple[int, int]:
    """Choose a grid step vector roughly perpendicular to the downwind direction."""
    if weather is None:
        return (1, 0)
    w_dr, w_dc = weather.wind_to_vector()
    # Perpendicular vector (-w_dc, w_dr) rounded to nearest unit grid direction
    pr = -w_dc
    pc = w_dr
    sr = 1 if pr > 0.35 else (-1 if pr < -0.35 else 0)
    sc = 1 if pc > 0.35 else (-1 if pc < -0.35 else 0)
    if sr == 0 and sc == 0:
        return (1, 0)
    return (sr, sc)


class SuppressionModel:
    def __init__(self, agents_cfg: Dict[str, Any]):
        self.resource_per_step = float(agents_cfg.get("resource_per_suppression_step", 12.0))
        self.suppression_power = float(agents_cfg.get("suppression_power", 0.60))
        self.intensity_resistance_coeff = float(agents_cfg.get("intensity_resistance_coeff", 0.22))
        self.firebreak_length = int(agents_cfg.get("firebreak_length", 4))
        self.firebreak_resource_cost = float(agents_cfg.get("firebreak_resource_cost", 24.0))

    def construct_firebreak(
        self,
        unit: FirefightingUnit,
        grid: SimulationGrid,
        weather: WeatherState | None = None,
    ) -> Dict[str, Any]:
        """Build a defensive firebreak line of 3-5 CONTAINED cells ahead of the front."""
        if unit.target is None or unit.position != unit.target:
            return {"contained": False, "cells_built": 0}
        if unit.remaining_resource < 4.0:
            return {"contained": False, "cells_built": 0}

        unit.status = UnitStatus.OPERATING
        used = unit.consume_resource(self.firebreak_resource_cost)
        if used <= 0.0:
            return {"contained": False, "cells_built": 0}

        pr, pc = _perpendicular_step(weather)
        cr, cc = unit.position
        length = max(3, min(5, self.firebreak_length))
        half = length // 2
        cells: List[Tuple[int, int]] = []
        for offset in range(-half, -half + length):
            r, c = cr + offset * pr, cc + offset * pc
            if grid.in_bounds(r, c):
                cells.append((r, c))

        built = 0
        for r, c in cells:
            if grid.state[r, c] in {CellState.UNBURNED, CellState.BURNING}:
                grid.state[r, c] = CellState.CONTAINED
                grid.intensity[r, c] = 0.0
                grid.suppression_progress[r, c] = 1.0
                built += 1

        if built > 0:
            unit.cells_contained += built
            unit.firebreaks_built += 1
        unit.release(enter_cooldown=True)
        return {"contained": built > 0, "cells_built": built}

    def operate(
        self,
        unit: FirefightingUnit,
        grid: SimulationGrid,
        weather: WeatherState | None = None,
    ) -> Dict[str, Any]:
        """Execute either firebreak construction or direct cell suppression."""
        if unit.target is None or unit.position != unit.target:
            return {"contained": False, "cells_built": 0}

        if unit.action_mode == "firebreak":
            return self.construct_firebreak(unit, grid, weather=weather)

        r, c = unit.target
        if grid.state[r, c] != CellState.BURNING:
            unit.release(enter_cooldown=False)
            return {"contained": False, "cells_built": 0}

        if unit.remaining_resource <= 0.0:
            return {"contained": False, "cells_built": 0}

        unit.status = UnitStatus.OPERATING
        used = unit.consume_resource(self.resource_per_step)
        if used <= 0.0:
            return {"contained": False, "cells_built": 0}

        resource_ratio = used / max(self.resource_per_step, 1e-6)
        local_intensity = float(grid.intensity[r, c])
        effective_delta = (
            self.suppression_power
            * resource_ratio
            / (1.0 + self.intensity_resistance_coeff * local_intensity)
        )
        grid.suppression_progress[r, c] = float(
            min(1.0, grid.suppression_progress[r, c] + effective_delta)
        )
        grid.intensity[r, c] = float(max(0.1, grid.intensity[r, c] * 0.72))

        if grid.suppression_progress[r, c] >= 1.0:
            grid.state[r, c] = CellState.CONTAINED
            grid.intensity[r, c] = 0.0
            unit.cells_contained += 1
            unit.release(enter_cooldown=True)
            return {"contained": True, "cells_built": 1}

        return {"contained": False, "cells_built": 0}
