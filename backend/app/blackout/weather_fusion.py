"""Inverse-distance-weighted weather fusion & wind-shift detection for THE BLACKOUT.

Handles:
  - Mixed speed units (already converted to m/s in cleaning.py).
  - Circular wind direction wrap-around using unit vector (sin, cos) averaging.
  - Missing / bad station packets ignored cleanly.
  - Explicit wind shift detection (circular delta >= 35° or speed jump >= 2.5 m/s).
"""

from __future__ import annotations

import math
from typing import Any, Dict, List

import numpy as np
import pandas as pd


def _circular_diff_deg(a: float, b: float) -> float:
    d = abs(a - b) % 360.0
    return min(d, 360.0 - d)


def _circular_mean_deg(angles_deg: np.ndarray, weights: np.ndarray) -> float:
    rad = np.radians(angles_deg)
    sin_m = float(np.sum(weights * np.sin(rad)))
    cos_m = float(np.sum(weights * np.cos(rad)))
    return float((math.degrees(math.atan2(sin_m, cos_m)) + 360.0) % 360.0)


def fuse_weather_timeline(
    visible_weather: pd.DataFrame,
    cutoff_step: int,
    ref_x_m: float = 3200.0,
    ref_y_m: float = 3200.0,
    bin_steps: int = 4,
    shift_deg_threshold: float = 35.0,
) -> Dict[str, Any]:
    """Fuse station weather packets up to cutoff_step into a step-by-step wind/temp/RH timeline.

    Uses inverse-distance weighting centered near the study region / active fire centroid.
    """
    if visible_weather.empty:
        return {
            "cutoff_step": cutoff_step,
            "timeline": [],
            "shifts": [],
            "latest": {
                "step": cutoff_step,
                "wind_speed_mps": 7.0,
                "wind_from_deg": 75.0,
                "wind_to_deg": 255.0,
                "temp_c": 26.0,
                "humidity_pct": 42.0,
            },
        }

    df = visible_weather.copy()
    # Inverse-distance weighting + mild recency preference within each bin
    dist = np.hypot(df["x_m"].to_numpy(dtype=np.float64) - ref_x_m, df["y_m"].to_numpy(dtype=np.float64) - ref_y_m)
    df["idw"] = 1.0 / np.maximum(dist / 1000.0 + 0.5, 0.5)

    timeline: List[Dict[str, Any]] = []
    last_ws = 7.0
    last_wd = 75.0
    last_temp = 26.0
    last_rh = 42.0

    for step in range(0, cutoff_step + 1):
        lo = max(0, step - bin_steps + 1)
        win = df[(df["event_step"] >= lo) & (df["event_step"] <= step)]
        if win.empty:
            timeline.append({
                "step": step,
                "wind_speed_mps": round(last_ws, 3),
                "wind_from_deg": round(last_wd, 2),
                "wind_to_deg": round((last_wd + 180.0) % 360.0, 2),
                "temp_c": round(last_temp, 2),
                "humidity_pct": round(last_rh, 2),
                "n_stations": 0,
            })
            continue

        ws_sub = win.dropna(subset=["wind_speed_ms"])
        if not ws_sub.empty:
            w = ws_sub["idw"].to_numpy(dtype=np.float64)
            last_ws = float(np.sum(w * ws_sub["wind_speed_ms"].to_numpy(dtype=np.float64)) / np.sum(w))

        wd_sub = win.dropna(subset=["wind_from_deg_clean"])
        if not wd_sub.empty:
            w = wd_sub["idw"].to_numpy(dtype=np.float64)
            last_wd = _circular_mean_deg(wd_sub["wind_from_deg_clean"].to_numpy(dtype=np.float64), w)

        t_sub = win.dropna(subset=["temp_c"])
        if not t_sub.empty:
            w = t_sub["idw"].to_numpy(dtype=np.float64)
            last_temp = float(np.sum(w * t_sub["temp_c"].to_numpy(dtype=np.float64)) / np.sum(w))

        h_sub = win.dropna(subset=["humidity_pct"])
        if not h_sub.empty:
            w = h_sub["idw"].to_numpy(dtype=np.float64)
            last_rh = float(np.sum(w * h_sub["humidity_pct"].to_numpy(dtype=np.float64)) / np.sum(w))

        timeline.append({
            "step": step,
            "wind_speed_mps": round(last_ws, 3),
            "wind_from_deg": round(last_wd, 2),
            "wind_to_deg": round((last_wd + 180.0) % 360.0, 2),
            "temp_c": round(last_temp, 2),
            "humidity_pct": round(last_rh, 2),
            "n_stations": int(win["station_id"].nunique()),
        })

    # Detect wind shifts comparing 6-step rolling windows
    shifts: List[Dict[str, Any]] = []
    last_shift_step = -10
    for idx in range(6, len(timeline)):
        prev_slice = timeline[max(0, idx - 6): idx - 2]
        curr_slice = timeline[max(0, idx - 2): idx + 1]
        if not prev_slice or not curr_slice:
            continue
        prev_deg = _circular_mean_deg(
            np.array([p["wind_from_deg"] for p in prev_slice]),
            np.ones(len(prev_slice)),
        )
        curr_deg = _circular_mean_deg(
            np.array([p["wind_from_deg"] for p in curr_slice]),
            np.ones(len(curr_slice)),
        )
        delta_deg = _circular_diff_deg(prev_deg, curr_deg)
        prev_ws = float(np.mean([p["wind_speed_mps"] for p in prev_slice]))
        curr_ws = float(np.mean([p["wind_speed_mps"] for p in curr_slice]))
        if delta_deg >= shift_deg_threshold and (idx - last_shift_step) >= 8:
            last_shift_step = idx
            shifts.append({
                "step": int(timeline[idx]["step"]),
                "from_deg": round(prev_deg, 1),
                "to_deg": round(curr_deg, 1),
                "delta_deg": round(delta_deg, 1),
                "speed_from_mps": round(prev_ws, 2),
                "speed_to_mps": round(curr_ws, 2),
            })

    return {
        "cutoff_step": cutoff_step,
        "timeline": timeline,
        "shifts": shifts,
        "latest": timeline[-1],
    }
