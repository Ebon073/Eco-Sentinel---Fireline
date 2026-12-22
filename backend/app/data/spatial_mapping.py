"""Spatial mapping helpers onto the 64 × 64 (100 m cell) simulation grid."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Tuple

import numpy as np


@dataclass(frozen=True)
class SpatialBounds:
    """Geographic bounding box covering 6.4 km × 6.4 km (64 × 64 at 100 m resolution)."""

    min_lat: float
    max_lat: float
    min_lon: float
    max_lon: float
    grid_size: int = 64
    cell_size_m: float = 100.0
    crs: str = "EPSG:4326"

    def lat_lon_to_cell(self, lat: float, lon: float) -> Tuple[int, int] | None:
        if not (self.min_lat <= lat <= self.max_lat and self.min_lon <= lon <= self.max_lon):
            return None
        row_norm = (self.max_lat - lat) / max(self.max_lat - self.min_lat, 1e-12)
        col_norm = (lon - self.min_lon) / max(self.max_lon - self.min_lon, 1e-12)
        r = min(self.grid_size - 1, max(0, int(row_norm * self.grid_size)))
        c = min(self.grid_size - 1, max(0, int(col_norm * self.grid_size)))
        return r, c

    def cell_centers(self) -> Tuple[np.ndarray, np.ndarray]:
        lats = np.linspace(self.max_lat, self.min_lat, self.grid_size, endpoint=False) - (
            (self.max_lat - self.min_lat) / (2 * self.grid_size)
        )
        lons = np.linspace(self.min_lon, self.max_lon, self.grid_size, endpoint=False) + (
            (self.max_lon - self.min_lon) / (2 * self.grid_size)
        )
        return np.meshgrid(lats, lons, indexing="ij")


def default_study_bounds(center_lat: float = 11.41, center_lon: float = 76.70, grid_size: int = 64, cell_size_m: float = 100.0) -> SpatialBounds:
    """Create a 6.4 km × 6.4 km reference bounding box centred on (center_lat, center_lon).

    Note: Used as the coordinate frame for synthetic development scenarios until
    real dataset bounding coordinates are supplied in datasets/raw/.
    """
    half_km = (grid_size * cell_size_m) / 2000.0
    dlat = half_km / 111.32
    dlon = half_km / max(111.32 * np.cos(np.radians(center_lat)), 1e-6)
    return SpatialBounds(
        min_lat=float(center_lat - dlat),
        max_lat=float(center_lat + dlat),
        min_lon=float(center_lon - dlon),
        max_lon=float(center_lon + dlon),
        grid_size=grid_size,
        cell_size_m=cell_size_m,
    )


def map_points_to_count_grid(
    lats: np.ndarray,
    lons: np.ndarray,
    bounds: SpatialBounds,
) -> np.ndarray:
    """Rasterise point observations (e.g., historical ignitions) onto the grid."""
    counts = np.zeros((bounds.grid_size, bounds.grid_size), dtype=np.float32)
    for lat, lon in zip(lats, lons):
        cell = bounds.lat_lon_to_cell(float(lat), float(lon))
        if cell is not None:
            counts[cell[0], cell[1]] += 1.0
    return counts
