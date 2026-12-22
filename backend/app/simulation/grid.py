"""Simulation grid state representation (64 × 64, 100 m cells)."""

from __future__ import annotations

from dataclasses import dataclass
from enum import IntEnum
from typing import Iterable, Tuple

import numpy as np

from app.data.grid_builder import EnvironmentalGridData


class CellState(IntEnum):
    UNBURNED = 0
    BURNING = 1
    BURNED = 2
    CONTAINED = 3
    NON_FUEL = 4


STATE_NAMES = {
    CellState.UNBURNED: "UNBURNED",
    CellState.BURNING: "BURNING",
    CellState.BURNED: "BURNED",
    CellState.CONTAINED: "CONTAINED",
    CellState.NON_FUEL: "NON_FUEL",
}


@dataclass
class SimulationGrid:
    """Mutable dynamic state layered over an immutable EnvironmentalGridData."""

    env: EnvironmentalGridData
    state: np.ndarray                 # uint8 CellState
    fuel_remaining: np.ndarray        # float32 remaining fuel load
    burn_age: np.ndarray              # int32 steps spent burning
    intensity: np.ndarray             # float32 fire intensity [0, 3+]
    suppression_progress: np.ndarray  # float32 [0, 1] accumulated suppression
    burned_ever: np.ndarray           # bool mask of cells that ever caught fire

    @property
    def size(self) -> int:
        return self.env.size

    @property
    def cell_area_km2(self) -> float:
        return (self.env.cell_size_m * self.env.cell_size_m) / 1_000_000.0

    @classmethod
    def from_environment(
        cls,
        env: EnvironmentalGridData,
        initial_ignition: Iterable[Tuple[int, int]] = (),
        base_intensity: float = 1.0,
    ) -> "SimulationGrid":
        env.validate()
        n = env.size
        state = np.full((n, n), CellState.UNBURNED, dtype=np.uint8)
        non_fuel = env.fuel_type == 0
        state[non_fuel] = CellState.NON_FUEL

        fuel_remaining = env.fuel_load.astype(np.float32).copy()
        burn_age = np.zeros((n, n), dtype=np.int32)
        intensity = np.zeros((n, n), dtype=np.float32)
        suppression_progress = np.zeros((n, n), dtype=np.float32)
        burned_ever = np.zeros((n, n), dtype=bool)

        grid = cls(
            env=env,
            state=state,
            fuel_remaining=fuel_remaining,
            burn_age=burn_age,
            intensity=intensity,
            suppression_progress=suppression_progress,
            burned_ever=burned_ever,
        )
        for r, c in initial_ignition:
            grid.ignite(int(r), int(c), intensity_value=base_intensity)
        return grid

    def in_bounds(self, r: int, c: int) -> bool:
        return 0 <= r < self.size and 0 <= c < self.size

    def ignite(self, r: int, c: int, intensity_value: float = 1.0) -> bool:
        if not self.in_bounds(r, c):
            return False
        if self.state[r, c] != CellState.UNBURNED:
            return False
        if self.fuel_remaining[r, c] <= 0.0:
            return False
        self.state[r, c] = CellState.BURNING
        self.burn_age[r, c] = 0
        self.intensity[r, c] = float(max(0.1, intensity_value))
        self.burned_ever[r, c] = True
        return True

    def count_state(self, cell_state: CellState) -> int:
        return int(np.sum(self.state == cell_state))

    def burning_cells(self) -> list[Tuple[int, int]]:
        rs, cs = np.nonzero(self.state == CellState.BURNING)
        return [(int(r), int(c)) for r, c in zip(rs, cs)]

    def copy(self) -> "SimulationGrid":
        return SimulationGrid(
            env=self.env,
            state=self.state.copy(),
            fuel_remaining=self.fuel_remaining.copy(),
            burn_age=self.burn_age.copy(),
            intensity=self.intensity.copy(),
            suppression_progress=self.suppression_progress.copy(),
            burned_ever=self.burned_ever.copy(),
        )
