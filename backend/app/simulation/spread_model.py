"""Physics-informed stochastic spread probability model.

Conceptual equation:
    P_spread = clamp(P_base * F_fuel * F_moisture * F_wind * F_slope * F_distance * F_weather, 0, 1)

Distance awareness:
    Orthogonal neighbours (N, S, E, W) are 100.0 m apart (F_distance = 1.0).
    Diagonal neighbours (NE, NW, SE, SW) are ~141.42 m apart (F_distance = 100 / 141.42).
"""

from __future__ import annotations

import math
from typing import List, Tuple

import numpy as np

from app.simulation.fuel_model import FuelModel
from app.simulation.weather_model import WeatherState

# (dr, dc, distance_m)
NEIGHBOURS_8: List[Tuple[int, int, float]] = [
    (-1, 0, 100.0),
    (1, 0, 100.0),
    (0, -1, 100.0),
    (0, 1, 100.0),
    (-1, -1, 141.421356),
    (-1, 1, 141.421356),
    (1, -1, 141.421356),
    (1, 1, 141.421356),
]

NEIGHBOURS_4: List[Tuple[int, int, float]] = NEIGHBOURS_8[:4]


class SpreadModel:
    def __init__(
        self,
        fuel_model: FuelModel,
        base_prob: float = 0.28,
        wind_coeff: float = 0.045,
        slope_coeff: float = 0.06,
        orthogonal_distance_m: float = 100.0,
        distance_exponent: float = 1.0,
        neighbour_model: int = 8,
    ):
        self.fuel_model = fuel_model
        self.base_prob = float(base_prob)
        self.wind_coeff = float(wind_coeff)
        self.slope_coeff = float(slope_coeff)
        self.orthogonal_distance_m = float(orthogonal_distance_m)
        self.distance_exponent = float(distance_exponent)
        self.neighbours = NEIGHBOURS_8 if neighbour_model == 8 else NEIGHBOURS_4

    def spread_probability(
        self,
        dr: int,
        dc: int,
        dist_m: float,
        target_fuel_code: int,
        target_moisture: float,
        source_elevation: float,
        target_elevation: float,
        source_intensity: float,
        weather: WeatherState,
    ) -> float:
        f_fuel = self.fuel_model.fuel_factor(target_fuel_code)
        if f_fuel <= 0.0:
            return 0.0

        f_moisture = self.fuel_model.moisture_factor(target_moisture)
        f_weather = weather.humidity_moisture_modifier()

        # Directional wind alignment: dot product of unit spread vector and downwind vector
        w_dr, w_dc = weather.wind_to_vector()
        step_norm = math.hypot(dr, dc)
        u_dr, u_dc = dr / step_norm, dc / step_norm
        alignment = u_dr * w_dr + u_dc * w_dc  # [-1, +1]
        # Asymmetric exponential boost downwind, moderate suppression upwind
        f_wind = math.exp(self.wind_coeff * weather.wind_speed_mps * (alignment * 1.65))
        f_wind = float(np.clip(f_wind, 0.25, 3.2))

        # Upslope spread accelerates; downslope decelerates
        slope_rad = math.atan2(target_elevation - source_elevation, max(dist_m, 1.0))
        slope_deg = math.degrees(slope_rad)
        f_slope = math.exp(self.slope_coeff * slope_deg)
        f_slope = float(np.clip(f_slope, 0.45, 2.5))

        # Distance-aware scaling: orthogonal = 1.0, diagonal ~= 0.707
        f_distance = (self.orthogonal_distance_m / max(dist_m, 1.0)) ** self.distance_exponent

        # Fire intensity scales spread potential moderately
        f_intensity = float(np.clip(0.7 + 0.3 * source_intensity, 0.5, 1.6))

        p = (
            self.base_prob
            * f_fuel
            * f_moisture
            * f_weather
            * f_wind
            * f_slope
            * f_distance
            * f_intensity
        )
        return float(np.clip(p, 0.0, 1.0))
