"""Weather model supporting dynamic shifts and meteorological wind conversion."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Tuple

import numpy as np


@dataclass
class WeatherState:
    temperature_c: float = 34.0
    humidity_pct: float = 28.0
    wind_speed_mps: float = 6.5
    # Meteorological wind direction: degrees FROM which wind blows (0=N, 90=E, 180=S, 270=W)
    wind_from_deg: float = 225.0

    @property
    def wind_to_deg(self) -> float:
        """Direction TOWARD which the wind blows (downwind propagation direction)."""
        return (self.wind_from_deg + 180.0) % 360.0

    def wind_to_vector(self) -> Tuple[float, float]:
        """Unit vector (dr, dc) in grid coordinates (row increases South, col increases East)."""
        rad = np.radians(self.wind_to_deg)
        # 0 deg (North) -> dr=-1, dc=0; 90 deg (East) -> dr=0, dc=+1
        dr = -float(np.cos(rad))
        dc = float(np.sin(rad))
        return dr, dc

    def humidity_moisture_modifier(self) -> float:
        """Higher temperature / lower humidity reduces effective spread damping."""
        rh_factor = np.clip((100.0 - self.humidity_pct) / 70.0, 0.35, 1.45)
        temp_factor = np.clip(1.0 + (self.temperature_c - 25.0) * 0.015, 0.75, 1.45)
        return float(np.clip(rh_factor * temp_factor, 0.35, 1.65))

    def to_dict(self) -> Dict[str, float]:
        return {
            "temperature_c": round(self.temperature_c, 2),
            "humidity_pct": round(self.humidity_pct, 2),
            "wind_speed_mps": round(self.wind_speed_mps, 2),
            "wind_from_deg": round(self.wind_from_deg, 1),
            "wind_to_deg": round(self.wind_to_deg, 1),
        }


@dataclass
class WeatherEvent:
    step: int
    temperature_c: float | None = None
    humidity_pct: float | None = None
    wind_speed_mps: float | None = None
    wind_from_deg: float | None = None


@dataclass
class WeatherTimeline:
    base: WeatherState
    events: List[WeatherEvent] = field(default_factory=list)
    series: List[WeatherState] = field(default_factory=list)

    @classmethod
    def from_time_series(
        cls,
        temps_c: List[float],
        humidities_pct: List[float],
        wind_speeds_mps: List[float],
        wind_from_degs: List[float],
        source_step_minutes: int = 60,
        target_step_minutes: int = 10,
    ) -> "WeatherTimeline":
        """Interpolate coarser weather observations into 10-minute WeatherState steps."""
        from app.data.preprocess import interpolate_weather_series

        t_arr = interpolate_weather_series(temps_c, source_step_minutes, target_step_minutes)
        h_arr = interpolate_weather_series(humidities_pct, source_step_minutes, target_step_minutes)
        w_arr = interpolate_weather_series(wind_speeds_mps, source_step_minutes, target_step_minutes)
        # Circular interpolation for wind angle via sin/cos
        rad = np.radians(np.asarray(wind_from_degs, dtype=float))
        sin_arr = interpolate_weather_series(np.sin(rad).tolist(), source_step_minutes, target_step_minutes)
        cos_arr = interpolate_weather_series(np.cos(rad).tolist(), source_step_minutes, target_step_minutes)
        deg_arr = (np.degrees(np.arctan2(sin_arr, cos_arr)) + 360.0) % 360.0

        states = [
            WeatherState(
                temperature_c=float(t),
                humidity_pct=float(h),
                wind_speed_mps=float(ws),
                wind_from_deg=float(wd),
            )
            for t, h, ws, wd in zip(t_arr, h_arr, w_arr, deg_arr)
        ]
        base = states[0] if states else WeatherState()
        return cls(base=base, series=states)

    def at_step(self, step: int) -> WeatherState:
        if self.series:
            idx = max(0, min(len(self.series) - 1, step))
            s = self.series[idx]
            w = WeatherState(
                temperature_c=s.temperature_c,
                humidity_pct=s.humidity_pct,
                wind_speed_mps=s.wind_speed_mps,
                wind_from_deg=s.wind_from_deg,
            )
        else:
            w = WeatherState(
                temperature_c=self.base.temperature_c,
                humidity_pct=self.base.humidity_pct,
                wind_speed_mps=self.base.wind_speed_mps,
                wind_from_deg=self.base.wind_from_deg,
            )
        for ev in sorted(self.events, key=lambda e: e.step):
            if ev.step <= step:
                if ev.temperature_c is not None:
                    w.temperature_c = ev.temperature_c
                if ev.humidity_pct is not None:
                    w.humidity_pct = ev.humidity_pct
                if ev.wind_speed_mps is not None:
                    w.wind_speed_mps = ev.wind_speed_mps
                if ev.wind_from_deg is not None:
                    w.wind_from_deg = ev.wind_from_deg
        return w
