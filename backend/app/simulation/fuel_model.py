"""Fuel behaviour model: flammability, moisture damping, and depletion."""

from __future__ import annotations

from typing import Any, Dict

import numpy as np


class FuelModel:
    def __init__(self, fuel_types_cfg: Dict[int | str, Dict[str, Any]], moisture_extinction: float = 0.45):
        self.flammability: Dict[int, float] = {}
        self.moisture_extinction = float(moisture_extinction)
        for k, props in fuel_types_cfg.items():
            self.flammability[int(k)] = float(props.get("flammability", 0.0))

    def fuel_factor(self, fuel_type_code: int) -> float:
        return self.flammability.get(int(fuel_type_code), 0.0)

    def fuel_factor_grid(self, fuel_type: np.ndarray) -> np.ndarray:
        out = np.zeros_like(fuel_type, dtype=np.float32)
        for code, val in self.flammability.items():
            out[fuel_type == code] = val
        return out

    def moisture_factor(self, fuel_moisture: float) -> float:
        if fuel_moisture >= self.moisture_extinction:
            return 0.05
        ratio = np.clip(fuel_moisture / max(self.moisture_extinction, 1e-6), 0.0, 1.0)
        return float(np.clip(1.0 - 0.85 * ratio, 0.08, 1.0))
