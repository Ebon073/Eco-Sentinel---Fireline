"""64 × 64 Environmental grid builder with explicit data provenance tracking.

Provenance labels for every layer:
- observed  : directly measured in supplied datasets
- derived   : mathematically computed from observed/synthetic base layers (e.g. slope from elevation)
- imputed   : gap-filled from neighbouring or temporal observations
- synthetic : generated procedurally for development, testing, and offline scenarios
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict

import numpy as np

from app.config import load_config
from app.data.feature_engineering import compute_slope_and_aspect
from app.data.spatial_mapping import SpatialBounds, default_study_bounds


@dataclass
class EnvironmentalGridData:
    size: int
    cell_size_m: float
    bounds: SpatialBounds
    elevation: np.ndarray          # metres
    slope_deg: np.ndarray          # degrees
    aspect_deg: np.ndarray         # degrees
    fuel_type: np.ndarray          # uint8 fuel code (0=NON_FUEL, 1=GRASS, 2=SHRUB, 3=FOREST, 4=URBAN_INTERFACE)
    fuel_moisture: np.ndarray      # [0, 1] fraction
    fuel_load: np.ndarray          # relative fuel load
    ecological_value: np.ndarray   # [0, 1]
    infrastructure_value: np.ndarray  # [0, 1]
    move_cost: np.ndarray          # terrain movement cost multiplier
    passable: np.ndarray           # bool
    provenance: Dict[str, str] = field(default_factory=dict)

    def validate(self) -> None:
        shape = (self.size, self.size)
        for name in (
            "elevation",
            "slope_deg",
            "aspect_deg",
            "fuel_type",
            "fuel_moisture",
            "fuel_load",
            "ecological_value",
            "infrastructure_value",
            "move_cost",
            "passable",
        ):
            arr = getattr(self, name)
            if arr.shape != shape:
                raise ValueError(f"Layer '{name}' has shape {arr.shape}, expected {shape}")
            if np.issubdtype(arr.dtype, np.floating) and not np.all(np.isfinite(arr)):
                raise ValueError(f"Layer '{name}' contains NaN or Inf values")


def build_synthetic_environment(
    cfg: Dict[str, Any] | None = None,
    seed: int = 42,
) -> EnvironmentalGridData:
    """Build a clearly-labelled synthetic 64 × 64 terrain for offline development & testing."""
    cfg = cfg or load_config()
    size = int(cfg["simulation"]["grid_size"])
    cell_size_m = float(cfg["simulation"]["cell_size_m"])
    fuel_cfg = {int(k): v for k, v in cfg["fuel_types"].items()}

    rng = np.random.default_rng(seed)
    bounds = default_study_bounds(grid_size=size, cell_size_m=cell_size_m)

    yy, xx = np.mgrid[0:size, 0:size].astype(np.float64)
    ny = yy / size
    nx = xx / size

    # Smooth ridge + secondary hill (synthetic terrain elevation in metres)
    elevation = (
        180.0
        + 140.0 * np.exp(-(((nx - 0.65) ** 2) / 0.08 + ((ny - 0.32) ** 2) / 0.12))
        + 85.0 * np.exp(-(((nx - 0.25) ** 2) / 0.07 + ((ny - 0.72) ** 2) / 0.09))
        + 25.0 * np.sin(nx * np.pi * 2.5) * np.cos(ny * np.pi * 2.0)
        + rng.normal(0.0, 2.0, size=(size, size))
    ).astype(np.float32)

    slope_deg, aspect_deg = compute_slope_and_aspect(elevation, cell_size_m=cell_size_m)

    # Fuel types: baseline shrub/grass with forest patches, urban interface, and a river/road non-fuel break
    fuel_type = np.full((size, size), 2, dtype=np.uint8)  # SHRUB default

    # Grass valley
    grass_mask = (ny > 0.55) & (nx > 0.25) & (nx < 0.80)
    fuel_type[grass_mask] = 1

    # Dense forest on northern & eastern ridges
    forest_mask = ((nx - 0.62) ** 2 + (ny - 0.30) ** 2 < 0.075) | (
        (nx - 0.22) ** 2 + (ny - 0.24) ** 2 < 0.045
    )
    fuel_type[forest_mask] = 3

    # Urban-interface cluster in the north-east and south-west corners (high consequence assets)
    urban_mask = ((nx >= 0.76) & (nx <= 0.89) & (ny >= 0.12) & (ny <= 0.25)) | (
        (nx >= 0.10) & (nx <= 0.22) & (ny >= 0.74) & (ny <= 0.86)
    )
    fuel_type[urban_mask] = 4

    # Non-fuel river / firebreak winding through the west-central sector
    river_col = (18.0 + 3.5 * np.sin(np.arange(size) / 7.5)).astype(int)
    for r in range(6, size - 6):
        c = int(np.clip(river_col[r], 1, size - 2))
        fuel_type[r, c] = 0
        if r % 3 == 0:
            fuel_type[r, c + 1] = 0

    fuel_moisture = np.zeros((size, size), dtype=np.float32)
    fuel_load = np.zeros((size, size), dtype=np.float32)
    move_cost = np.ones((size, size), dtype=np.float32)
    passable = np.ones((size, size), dtype=bool)

    for code, props in fuel_cfg.items():
        mask = fuel_type == code
        if not np.any(mask):
            continue
        base_moist = float(props["moisture_default"])
        noise = rng.normal(0.0, 0.025, size=(size, size)).astype(np.float32)
        fuel_moisture[mask] = np.clip(base_moist + noise[mask], 0.05, 0.95)
        fuel_load[mask] = float(props["fuel_load"])
        move_cost[mask] = float(props["move_cost"])
        passable[mask] = bool(props["passable"])

    # Increase movement cost slightly on steep slopes
    move_cost = (move_cost * (1.0 + np.clip(slope_deg / 35.0, 0.0, 1.5))).astype(np.float32)
    move_cost[~passable] = 999.0

    # Ecological value (highest in forest) & infrastructure value (highest in urban interface)
    ecological_value = np.clip(
        0.25 + 0.65 * (fuel_type == 3).astype(np.float32) + 0.15 * (fuel_type == 2).astype(np.float32),
        0.0,
        1.0,
    ).astype(np.float32)
    infrastructure_value = np.clip(
        0.05 + 0.90 * (fuel_type == 4).astype(np.float32),
        0.0,
        1.0,
    ).astype(np.float32)

    data = EnvironmentalGridData(
        size=size,
        cell_size_m=cell_size_m,
        bounds=bounds,
        elevation=elevation,
        slope_deg=slope_deg,
        aspect_deg=aspect_deg,
        fuel_type=fuel_type,
        fuel_moisture=fuel_moisture,
        fuel_load=fuel_load,
        ecological_value=ecological_value,
        infrastructure_value=infrastructure_value,
        move_cost=move_cost,
        passable=passable,
        provenance={
            "elevation": "synthetic",
            "slope_deg": "derived (from synthetic elevation)",
            "aspect_deg": "derived (from synthetic elevation)",
            "fuel_type": "synthetic",
            "fuel_moisture": "synthetic",
            "fuel_load": "synthetic",
            "ecological_value": "synthetic",
            "infrastructure_value": "synthetic",
            "move_cost": "derived (from fuel_type and slope_deg)",
            "passable": "derived (from fuel_type)",
        },
    )
    data.validate()
    return data
