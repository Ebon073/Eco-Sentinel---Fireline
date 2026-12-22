"""Milestone 1 & grid validation tests."""

from __future__ import annotations

import csv
from pathlib import Path

import numpy as np

from app.config import load_config
from app.data.feature_engineering import compute_slope_and_aspect, encode_circular_direction
from app.data.grid_builder import build_synthetic_environment
from app.data.inspect_data import inspect_csv
from app.data.preprocess import clean_tabular_records, convert_wind_speed_to_mps, interpolate_weather_series
from app.data.spatial_mapping import default_study_bounds


def test_grid_dimensions_and_finite_layers():
    cfg = load_config()
    env = build_synthetic_environment(cfg, seed=42)
    env.validate()
    assert env.size == 64
    assert env.elevation.shape == (64, 64)
    assert env.fuel_type.shape == (64, 64)
    assert env.provenance["elevation"] == "synthetic"
    assert env.provenance["slope_deg"].startswith("derived")
    assert np.any(env.fuel_type == 0)  # non-fuel river/firebreak exists


def test_slope_aspect_and_circular_wind():
    elev = np.tile(np.arange(10, dtype=np.float32) * 10.0, (10, 1))
    slope, aspect = compute_slope_and_aspect(elev, cell_size_m=100.0)
    assert slope.shape == (10, 10)
    assert np.all(slope > 0)
    s1, c1 = encode_circular_direction(359.0)
    s2, c2 = encode_circular_direction(1.0)
    # 359° and 1° are ~2° apart, so cosines are both near +1
    assert c1 > 0.99 and c2 > 0.99
    assert abs(s1 - s2) < 0.1


def test_inspect_and_clean_csv(tmp_path: Path):
    sample = tmp_path / "weather.csv"
    with sample.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["latitude", "longitude", "temperature", "wind_speed", "timestamp"])
        w.writerow(["11.41", "76.70", "35.0", "18.0", "2026-01-01 10:00:00"])
        w.writerow(["11.41", "76.70", "35.0", "18.0", "2026-01-01 10:00:00"])  # duplicate
        w.writerow(["95.00", "76.70", "", "21.6", "2026-01-01 11:00:00"])      # invalid lat + missing temp
    report = inspect_csv(sample)
    assert report.row_count == 3
    assert report.duplicate_rows == 1
    assert report.invalid_coordinates == 1
    assert report.missing_values["temperature"] == 1

    rows = [
        {"latitude": "11.41", "longitude": "76.70", "temperature": "35.0", "wind_speed": "18.0"},
        {"latitude": "11.41", "longitude": "76.70", "temperature": "35.0", "wind_speed": "18.0"},
        {"latitude": "95.00", "longitude": "76.70", "temperature": "", "wind_speed": "21.6"},
    ]
    cleaned, summary = clean_tabular_records(
        rows,
        numeric_cols=["temperature", "wind_speed"],
        wind_speed_col="wind_speed",
        wind_unit="km/h",
    )
    assert summary.duplicates_removed == 1
    assert summary.invalid_coordinates_flagged == 1
    assert summary.missing_values_imputed == 1
    assert abs(cleaned[0]["wind_speed"] - 5.0) < 1e-6


def test_weather_unit_conversion_and_interpolation():
    assert abs(convert_wind_speed_to_mps(36.0, "km/h") - 10.0) < 1e-6
    interp = interpolate_weather_series([20.0, 26.0], source_step_minutes=60, target_step_minutes=10)
    assert len(interp) == 7
    assert abs(interp[0] - 20.0) < 1e-6
    assert abs(interp[3] - 23.0) < 1e-6
    assert abs(interp[-1] - 26.0) < 1e-6


def test_spatial_bounds_mapping():
    bounds = default_study_bounds(center_lat=11.41, center_lon=76.70)
    cell = bounds.lat_lon_to_cell(11.41, 76.70)
    assert cell is not None
    assert 28 <= cell[0] <= 35 and 28 <= cell[1] <= 35
    assert bounds.lat_lon_to_cell(80.0, 80.0) is None
