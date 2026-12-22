"""Standardised evaluation scenarios for paired-seed benchmarking."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Tuple

from app.simulation.weather_model import WeatherEvent, WeatherState, WeatherTimeline


@dataclass
class ScenarioDefinition:
    name: str
    description: str
    weather_timeline: WeatherTimeline
    secondary_ignitions: List[Tuple[int, int, int]] = field(default_factory=list)  # (step, row, col)
    unit_failure_events: List[Tuple[int, int]] = field(default_factory=list)       # (step, unit_index)


SCENARIO_NAMES = (
    "normal",
    "wind_shift",
    "wind_surge",
    "low_humidity",
    "second_ignition",
    "unit_unavailable",
)


def build_scenario(name: str, cfg: Dict[str, Any]) -> ScenarioDefinition:
    w_cfg = cfg["weather"]
    base = WeatherState(
        temperature_c=float(w_cfg["temperature_c"]),
        humidity_pct=float(w_cfg["humidity_pct"]),
        wind_speed_mps=float(w_cfg["wind_speed_mps"]),
        wind_from_deg=float(w_cfg["wind_from_deg"]),
    )

    key = name.strip().lower()
    if key == "normal":
        return ScenarioDefinition(
            name="normal",
            description="Steady baseline weather conditions across the full simulation horizon.",
            weather_timeline=WeatherTimeline(base=base),
        )

    if key == "wind_shift":
        return ScenarioDefinition(
            name="wind_shift",
            description="Wind direction shifts 90° at step 12 (2 hours), testing dynamic replanning.",
            weather_timeline=WeatherTimeline(
                base=base,
                events=[WeatherEvent(step=12, wind_from_deg=(base.wind_from_deg + 90.0) % 360.0)],
            ),
        )

    if key == "wind_surge":
        return ScenarioDefinition(
            name="wind_surge",
            description="Wind speed surges to 13 m/s between steps 8 and 36.",
            weather_timeline=WeatherTimeline(
                base=base,
                events=[
                    WeatherEvent(step=8, wind_speed_mps=13.0),
                    WeatherEvent(step=36, wind_speed_mps=base.wind_speed_mps),
                ],
            ),
        )

    if key == "low_humidity":
        return ScenarioDefinition(
            name="low_humidity",
            description="Severe dry spell: humidity drops to 12% and temperature rises to 40°C.",
            weather_timeline=WeatherTimeline(
                base=WeatherState(
                    temperature_c=40.0,
                    humidity_pct=12.0,
                    wind_speed_mps=base.wind_speed_mps,
                    wind_from_deg=base.wind_from_deg,
                )
            ),
        )

    if key == "second_ignition":
        return ScenarioDefinition(
            name="second_ignition",
            description="Secondary wildfire ignites near the north-east urban interface at step 10.",
            weather_timeline=WeatherTimeline(base=base),
            secondary_ignitions=[(10, 14, 48), (10, 15, 48)],
        )

    if key == "unit_unavailable":
        return ScenarioDefinition(
            name="unit_unavailable",
            description="Unit U1 becomes unavailable at step 8, testing resource resilience.",
            weather_timeline=WeatherTimeline(base=base),
            unit_failure_events=[(8, 0)],
        )

    raise ValueError(f"Unknown scenario '{name}'. Expected one of {SCENARIO_NAMES}")
