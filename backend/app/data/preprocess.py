"""Data cleaning, unit normalisation, outlier flagging, and temporal alignment."""

from __future__ import annotations

import csv
import math
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Tuple

import numpy as np


@dataclass
class CleaningSummary:
    input_rows: int
    output_rows: int
    duplicates_removed: int = 0
    invalid_coordinates_flagged: int = 0
    missing_values_imputed: int = 0
    outliers_flagged: Dict[str, int] = field(default_factory=dict)
    unit_conversions: List[str] = field(default_factory=list)


def is_valid_lat_lon(lat: float, lon: float) -> bool:
    return (
        math.isfinite(lat)
        and math.isfinite(lon)
        and -90.0 <= lat <= 90.0
        and -180.0 <= lon <= 180.0
    )


def convert_wind_speed_to_mps(value: float, unit: str) -> float:
    """Convert wind speed to metres per second."""
    u = unit.strip().lower()
    if u in {"m/s", "mps"}:
        return value
    if u in {"km/h", "kmh", "kph"}:
        return value / 3.6
    if u in {"mph"}:
        return value * 0.44704
    if u in {"kn", "kt", "knots"}:
        return value * 0.514444
    raise ValueError(f"Unsupported wind speed unit: {unit}")


def parse_timestamp(value: str) -> datetime | None:
    if not value:
        return None
    for fmt in (
        "%Y-%m-%dT%H:%M:%S",
        "%Y-%m-%dT%H:%M:%SZ",
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d %H:%M",
        "%Y-%m-%d",
    ):
        try:
            return datetime.strptime(value.strip(), fmt)
        except ValueError:
            continue
    return None


def flag_iqr_outliers(values: List[float]) -> List[bool]:
    """Flag statistical outliers via Tukey's 1.5*IQR rule without deleting them."""
    if len(values) < 4:
        return [False] * len(values)
    arr = np.asarray(values, dtype=float)
    q1, q3 = np.percentile(arr, [25.0, 75.0])
    iqr = q3 - q1
    if iqr == 0.0:
        return [False] * len(values)
    lo, hi = q1 - 1.5 * iqr, q3 + 1.5 * iqr
    return [bool(v < lo or v > hi) for v in arr]


def clean_tabular_records(
    rows: List[Dict[str, Any]],
    numeric_cols: List[str],
    lat_col: str | None = "latitude",
    lon_col: str | None = "longitude",
    wind_speed_col: str | None = None,
    wind_unit: str = "m/s",
) -> Tuple[List[Dict[str, Any]], CleaningSummary]:
    """Clean records while preserving extreme values with outlier flags."""
    summary = CleaningSummary(input_rows=len(rows), output_rows=0)
    seen = set()
    cleaned: List[Dict[str, Any]] = []

    for row in rows:
        key = tuple(sorted((k, str(v)) for k, v in row.items()))
        if key in seen:
            summary.duplicates_removed += 1
            continue
        seen.add(key)

        new_row = dict(row)
        coord_valid = True
        if lat_col and lon_col and lat_col in new_row and lon_col in new_row:
            try:
                lat = float(new_row[lat_col])
                lon = float(new_row[lon_col])
                coord_valid = is_valid_lat_lon(lat, lon)
                new_row[lat_col] = lat
                new_row[lon_col] = lon
            except (TypeError, ValueError):
                coord_valid = False
            if not coord_valid:
                summary.invalid_coordinates_flagged += 1
        new_row["_valid_coord"] = coord_valid
        cleaned.append(new_row)

    # Convert wind speed units consistently if requested
    if wind_speed_col and wind_unit.lower() not in {"m/s", "mps"}:
        converted = 0
        for row in cleaned:
            raw = row.get(wind_speed_col)
            if raw not in (None, ""):
                try:
                    row[wind_speed_col] = convert_wind_speed_to_mps(float(raw), wind_unit)
                    converted += 1
                except (TypeError, ValueError):
                    pass
        if converted:
            summary.unit_conversions.append(f"{wind_speed_col}: {wind_unit} -> m/s ({converted} rows)")

    # Median imputation for numeric columns + IQR outlier flagging
    for col in numeric_cols:
        valid_vals: List[float] = []
        for row in cleaned:
            val = row.get(col)
            if val not in (None, "", "NaN", "nan"):
                try:
                    fval = float(val)
                    if math.isfinite(fval):
                        valid_vals.append(fval)
                        row[col] = fval
                    else:
                        row[col] = None
                except (TypeError, ValueError):
                    row[col] = None
            else:
                row[col] = None

        if not valid_vals:
            continue
        median_val = float(np.median(valid_vals))
        for row in cleaned:
            if row[col] is None:
                row[col] = median_val
                row[f"_{col}_imputed"] = True
                summary.missing_values_imputed += 1
            else:
                row[f"_{col}_imputed"] = False

        flags = flag_iqr_outliers([float(r[col]) for r in cleaned])
        summary.outliers_flagged[col] = sum(flags)
        for row, is_out in zip(cleaned, flags):
            row[f"_{col}_outlier"] = is_out

    summary.output_rows = len(cleaned)
    return cleaned, summary


def interpolate_weather_series(
    hourly_values: List[float],
    source_step_minutes: int = 60,
    target_step_minutes: int = 10,
) -> np.ndarray:
    """Linearly interpolate coarser weather observations to 10-minute simulation steps."""
    if not hourly_values:
        return np.array([], dtype=float)
    if len(hourly_values) == 1:
        return np.array(hourly_values, dtype=float)
    src_t = np.arange(len(hourly_values), dtype=float) * source_step_minutes
    total_t = src_t[-1]
    tgt_t = np.arange(0.0, total_t + 1e-9, target_step_minutes)
    return np.interp(tgt_t, src_t, np.asarray(hourly_values, dtype=float))


def load_csv_rows(csv_path: Path) -> List[Dict[str, Any]]:
    with csv_path.open("r", encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def save_csv_rows(csv_path: Path, rows: List[Dict[str, Any]]) -> None:
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        return
    fieldnames = list(rows[0].keys())
    with csv_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
