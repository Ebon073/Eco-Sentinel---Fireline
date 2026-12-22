"""Feature engineering helpers for terrain, wind, fuel, and moisture layers."""

from __future__ import annotations

from typing import Tuple

import numpy as np


def compute_slope_and_aspect(elevation_m: np.ndarray, cell_size_m: float = 100.0) -> Tuple[np.ndarray, np.ndarray]:
    """Compute terrain slope (degrees) and aspect (degrees clockwise from north) from elevation."""
    dz_dy, dz_dx = np.gradient(elevation_m.astype(np.float64), cell_size_m)
    slope_rad = np.arctan(np.hypot(dz_dx, dz_dy))
    slope_deg = np.degrees(slope_rad).astype(np.float32)
    # Aspect: direction of steepest descent clockwise from North
    aspect_rad = np.arctan2(dz_dx, -dz_dy)
    aspect_deg = (np.degrees(aspect_rad) + 360.0) % 360.0
    return slope_deg, aspect_deg.astype(np.float32)


def encode_circular_direction(angle_deg: float | np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    """Encode wind or aspect direction using sine/cosine to avoid 0/360 discontinuity."""
    rad = np.radians(angle_deg)
    return np.sin(rad), np.cos(rad)


def normalise_layer(arr: np.ndarray) -> np.ndarray:
    """Min-max normalise an array into [0, 1]. Returns zeros if constant."""
    a = np.asarray(arr, dtype=np.float32)
    lo = float(np.nanmin(a))
    hi = float(np.nanmax(a))
    if hi - lo < 1e-8:
        return np.zeros_like(a, dtype=np.float32)
    return np.clip((a - lo) / (hi - lo), 0.0, 1.0)
