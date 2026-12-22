"""Deterministic data-quality cleaning and profiling for THE BLACKOUT datasets.

Handles every known anomaly explicitly and records before/after counts:
  - thermal_packets: dedupe duplicate packet_ids (latest available_step, highest quality_hint),
    convert pct -> fraction, drop NaNs, flag & clip values < 0 or > 1.
  - weather_packets: convert km/h -> m/s, flag wind_from_deg < 0 sentinel as NaN, wrap > 360 mod 360,
    keep NaNs missing for station fusion.
  - terrain.csv: dedupe duplicate cell_id rows, convert ft -> m, replace fuel_density -999 sentinel
    with land-cover median (0.0 for rock), impute missing fuel_moisture, mark rock non-burnable.
  - core_reference/weather.csv: convert km/h -> m/s.
  - historical_transitions.csv: impute missing moisture with median.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Tuple

import numpy as np
import pandas as pd

from app.blackout import GRID_SIZE, NUM_CELLS

FT_TO_M = 0.3048
KMH_TO_MS = 1.0 / 3.6


def cell_id_to_rc(cell_id: str) -> Tuple[int, int]:
    """Convert 'C####' cell identifier to (row, col) on the 64x64 grid."""
    idx = int(str(cell_id).strip()[1:])
    if idx < 0 or idx >= NUM_CELLS:
        raise ValueError(f"cell_id out of bounds: {cell_id}")
    return idx // GRID_SIZE, idx % GRID_SIZE


def rc_to_cell_id(row: int, col: int) -> str:
    """Convert (row, col) on the 64x64 grid to 'C####' cell identifier."""
    if not (0 <= row < GRID_SIZE and 0 <= col < GRID_SIZE):
        raise ValueError(f"(row, col) out of bounds: ({row}, {col})")
    return f"C{row * GRID_SIZE + col:04d}"


def clean_terrain(path: Path) -> Tuple[pd.DataFrame, Dict[str, Any]]:
    df = pd.read_csv(path)
    raw_rows = int(len(df))
    dups = int(df.duplicated(subset=["cell_id"]).sum())

    # Deterministic dedupe: sort by cell_id, prefer metric 'm' and non-sentinel fuel_density
    df = df.copy()
    df["_prefer_m"] = (df["elevation_unit"] == "m").astype(int)
    df["_valid_fd"] = (df["fuel_density"] >= 0).astype(int)
    df = (
        df.sort_values(
            by=["cell_id", "_valid_fd", "_prefer_m"],
            ascending=[True, False, False],
            kind="mergesort",
        )
        .drop_duplicates(subset=["cell_id"], keep="first")
        .drop(columns=["_prefer_m", "_valid_fd"])
    )

    # Convert elevation ft -> m
    ft_converted = int((df["elevation_unit"] == "ft").sum())
    df["elevation_m"] = np.where(
        df["elevation_unit"] == "ft", df["elevation"] * FT_TO_M, df["elevation"]
    ).astype(np.float64)

    # Fuel density -999 sentinel handling
    fd_sentinels = int((df["fuel_density"] < 0).sum())
    df.loc[df["fuel_density"] < 0, "fuel_density"] = np.nan
    global_fd_med = float(df.loc[df["land_cover"] != "rock", "fuel_density"].median())
    lc_fd_med = df.groupby("land_cover")["fuel_density"].median().to_dict()
    for lc, grp in df.groupby("land_cover"):
        fill_val = 0.0 if lc == "rock" else float(lc_fd_med.get(lc, global_fd_med))
        if np.isnan(fill_val):
            fill_val = global_fd_med
        df.loc[(df["land_cover"] == lc) & df["fuel_density"].isna(), "fuel_density"] = fill_val
    df["fuel_density"] = np.clip(df["fuel_density"].astype(np.float64), 0.0, 1.0)

    # Missing fuel_moisture imputation by land cover median
    fm_nulls = int(df["fuel_moisture"].isna().sum())
    global_fm_med = float(df["fuel_moisture"].median())
    lc_fm_med = df.groupby("land_cover")["fuel_moisture"].median().to_dict()
    for lc in df["land_cover"].unique():
        fill_val = float(lc_fm_med.get(lc, global_fm_med))
        if np.isnan(fill_val):
            fill_val = global_fm_med
        df.loc[(df["land_cover"] == lc) & df["fuel_moisture"].isna(), "fuel_moisture"] = fill_val
    df["fuel_moisture"] = np.clip(df["fuel_moisture"].astype(np.float64), 0.02, 0.95)

    # Indexing & burnable flag
    df["cell_idx"] = df["cell_id"].str[1:].astype(int)
    df["row"] = df["cell_idx"] // GRID_SIZE
    df["col"] = df["cell_idx"] % GRID_SIZE
    df["burnable"] = ((df["land_cover"] != "rock") & (df["fuel_density"] > 0.0)).astype(int)
    rock_cells = int((df["land_cover"] == "rock").sum())

    df = df.sort_values("cell_idx").reset_index(drop=True)
    # Verify cell_id == row*64+col matches x_m/y_m
    coord_ok = bool(
        (df["x_m"] == df["col"] * 100).all() and (df["y_m"] == df["row"] * 100).all()
    )

    report = {
        "file": path.name,
        "raw_rows": raw_rows,
        "clean_rows": int(len(df)),
        "duplicate_cells_removed": dups,
        "elevation_ft_converted_to_m": ft_converted,
        "fuel_density_sentinels_fixed": fd_sentinels,
        "fuel_moisture_nulls_imputed": fm_nulls,
        "rock_non_fuel_cells": rock_cells,
        "coord_mapping_verified": coord_ok,
    }
    return df, report


def clean_thermal_packets(path: Path) -> Tuple[pd.DataFrame, Dict[str, Any]]:
    df = pd.read_csv(path)
    raw_rows = int(len(df))
    dups = int(df.duplicated(subset=["packet_id"]).sum())

    # Deterministic dedupe: keep latest available_step, then highest quality_hint, then packet_id
    df = (
        df.sort_values(
            by=["packet_id", "available_step", "quality_hint"],
            ascending=[True, False, False],
            kind="mergesort",
        )
        .drop_duplicates(subset=["packet_id"], keep="first")
        .copy()
    )

    pct_converted = int((df["thermal_unit"] == "pct").sum())
    df["thermal_raw_frac"] = np.where(
        df["thermal_unit"] == "pct",
        df["thermal_value"] / 100.0,
        df["thermal_value"],
    ).astype(np.float64)

    nan_count = int(df["thermal_raw_frac"].isna().sum())
    df["is_missing"] = df["thermal_raw_frac"].isna().astype(int)
    below_zero = int((df["thermal_raw_frac"] < 0.0).sum())
    above_one = int((df["thermal_raw_frac"] > 1.0).sum())
    df["was_outlier"] = ((df["thermal_raw_frac"] < 0.0) | (df["thermal_raw_frac"] > 1.0)).astype(int)

    # Drop NaNs from observation stream (leaves missing cells uncertain)
    df = df.dropna(subset=["thermal_raw_frac"]).copy()
    df["thermal_frac"] = np.clip(df["thermal_raw_frac"], 0.0, 1.0)
    df["latency_steps"] = (df["available_step"] - df["event_step"]).astype(int)
    df["cell_idx"] = df["cell_id"].str[1:].astype(int)
    df["row"] = df["cell_idx"] // GRID_SIZE
    df["col"] = df["cell_idx"] % GRID_SIZE
    df["quality_hint"] = np.clip(df["quality_hint"].fillna(0.5).astype(np.float64), 0.0, 1.0)

    df = df.sort_values(["scenario_id", "available_step", "event_step", "packet_id"]).reset_index(drop=True)

    per_scenario: Dict[str, Any] = {}
    for sc, grp in df.groupby("scenario_id"):
        per_scenario[str(sc)] = {
            "clean_rows": int(len(grp)),
            "outliers_flagged_clipped": int(grp["was_outlier"].sum()),
            "pct_converted": int((grp["thermal_unit"] == "pct").sum()),
            "mean_latency_steps": round(float(grp["latency_steps"].mean()), 2),
            "max_latency_steps": int(grp["latency_steps"].max()),
        }

    report = {
        "file": path.name,
        "raw_rows": raw_rows,
        "clean_rows": int(len(df)),
        "duplicate_packet_ids_removed": dups,
        "dedupe_rule": "keep latest available_step, then highest quality_hint",
        "pct_converted_to_fraction": pct_converted,
        "nan_values_dropped": nan_count,
        "values_below_zero_clipped": below_zero,
        "values_above_one_clipped": above_one,
        "per_scenario": per_scenario,
    }
    return df, report


def clean_weather_packets(path: Path) -> Tuple[pd.DataFrame, Dict[str, Any]]:
    df = pd.read_csv(path)
    raw_rows = int(len(df))
    dups = int(df.duplicated(subset=["packet_id"]).sum())
    df = (
        df.sort_values(by=["packet_id", "available_step"], ascending=[True, False], kind="mergesort")
        .drop_duplicates(subset=["packet_id"], keep="first")
        .copy()
    )

    kmh_converted = int((df["speed_unit"] == "km/h").sum())
    df["wind_speed_ms"] = np.where(
        df["speed_unit"] == "km/h", df["wind_speed"] * KMH_TO_MS, df["wind_speed"]
    ).astype(np.float64)
    ws_neg = int((df["wind_speed_ms"] < 0).sum())
    df.loc[df["wind_speed_ms"] < 0, "wind_speed_ms"] = np.nan

    deg_neg = int((df["wind_from_deg"] < 0).sum())
    deg_over = int((df["wind_from_deg"] > 360).sum())
    # Negative values (e.g. -999) are sentinels -> NaN; values > 360 wrap mod 360
    df.loc[df["wind_from_deg"] < 0, "wind_from_deg"] = np.nan
    df["wind_from_deg_clean"] = df["wind_from_deg"] % 360.0
    df["latency_steps"] = (df["available_step"] - df["event_step"]).astype(int)

    # Flag physically implausible temp/humidity as NaN
    df.loc[(df["humidity_pct"] < 0) | (df["humidity_pct"] > 100), "humidity_pct"] = np.nan
    df.loc[(df["temp_c"] < -20) | (df["temp_c"] > 65), "temp_c"] = np.nan

    null_counts = {
        c: int(df[c].isna().sum())
        for c in ("wind_speed_ms", "wind_from_deg_clean", "temp_c", "humidity_pct")
    }

    report = {
        "file": path.name,
        "raw_rows": raw_rows,
        "clean_rows": int(len(df)),
        "duplicate_packet_ids_removed": dups,
        "kmh_converted_to_ms": kmh_converted,
        "wind_speed_neg_flagged": ws_neg,
        "wind_deg_neg_sentinel_to_nan": deg_neg,
        "wind_deg_over_360_wrapped": deg_over,
        "remaining_nulls_ignored_in_fusion": null_counts,
    }
    return df, report


def clean_reference_weather(path: Path) -> Tuple[pd.DataFrame, Dict[str, Any]]:
    df = pd.read_csv(path)
    raw_rows = int(len(df))
    exact_dups = int(df.duplicated().sum())
    # Deterministic deduplication of exact duplicate rows (then station_id + hour preferring non-null wind_speed)
    df = df.drop_duplicates(keep="first").copy()
    key_dups = int(df.duplicated(subset=["station_id", "hour"]).sum())
    df["_has_ws"] = df["wind_speed"].notna().astype(int)
    df = (
        df.sort_values(
            by=["station_id", "hour", "_has_ws"],
            ascending=[True, True, False],
            kind="mergesort",
        )
        .drop_duplicates(subset=["station_id", "hour"], keep="first")
        .drop(columns=["_has_ws"])
        .copy()
    )
    kmh_converted = int((df["speed_unit"] == "km/h").sum())
    df["wind_speed_ms"] = np.where(
        df["speed_unit"] == "km/h", df["wind_speed"] * KMH_TO_MS, df["wind_speed"]
    ).astype(np.float64)
    ws_nulls = int(df["wind_speed_ms"].isna().sum())
    df["wind_from_deg_clean"] = df["wind_from_deg"] % 360.0
    return df, {
        "file": path.name,
        "raw_rows": raw_rows,
        "clean_rows": int(len(df)),
        "exact_duplicates_removed": exact_dups,
        "station_hour_duplicates_removed": key_dups,
        "dedupe_rule": "drop exact duplicates, then keep first non-null wind_speed per (station_id, hour)",
        "kmh_converted_to_ms": kmh_converted,
        "wind_speed_nulls": ws_nulls,
        "usage_note": "Intentionally NOT used as per-checkpoint observations (no arrival timestamp); documented as climatological reference only to prevent future weather leakage.",
    }


def clean_historical_transitions(path: Path) -> Tuple[pd.DataFrame, Dict[str, Any]]:
    df = pd.read_csv(path)
    raw_rows = int(len(df))
    exact_dups = int(df.duplicated().sum())
    df = df.drop_duplicates(keep="first").reset_index(drop=True).copy()
    moist_nulls = int(df["moisture"].isna().sum())
    med_m = float(df["moisture"].median())
    df["moisture"] = df["moisture"].fillna(med_m).astype(np.float64)
    return df, {
        "file": path.name,
        "raw_rows": raw_rows,
        "clean_rows": int(len(df)),
        "exact_duplicates_removed": exact_dups,
        "dedupe_rule": "drop exact duplicate rows deterministically (keep first)",
        "moisture_nulls_imputed": moist_nulls,
        "moisture_fill_median": round(med_m, 4),
        "scenario_id_note": "scenario_id column holds numeric synthetic record/group IDs 0-119, NOT mission scenario names (CAL01/BLIND01/BLIND02).",
    }


def run_all_cleaning(
    data_dir: Path,
    out_dir: Path,
) -> Dict[str, Any]:
    """Run all cleaners and persist JSON + markdown data-quality reports."""
    terrain_df, terrain_rep = clean_terrain(data_dir / "core_reference" / "terrain.csv")
    thermal_df, thermal_rep = clean_thermal_packets(data_dir / "thermal_packets.csv")
    wp_df, wp_rep = clean_weather_packets(data_dir / "weather_packets.csv")
    rw_df, rw_rep = clean_reference_weather(data_dir / "core_reference" / "weather.csv")
    ht_df, ht_rep = clean_historical_transitions(data_dir / "core_reference" / "historical_transitions.csv")

    processed_dir = data_dir / "processed"
    processed_dir.mkdir(parents=True, exist_ok=True)
    terrain_df.to_csv(processed_dir / "terrain_clean.csv", index=False)
    thermal_df.to_csv(processed_dir / "thermal_packets_clean.csv", index=False)
    wp_df.to_csv(processed_dir / "weather_packets_clean.csv", index=False)
    rw_df.to_csv(processed_dir / "ref_weather_clean.csv", index=False)
    ht_df.to_csv(processed_dir / "historical_transitions_clean.csv", index=False)

    full_report = {
        "dataset_type": "synthetic_benchmark_the_blackout",
        "terrain": terrain_rep,
        "thermal_packets": thermal_rep,
        "weather_packets": wp_rep,
        "core_reference_weather": rw_rep,
        "historical_transitions": ht_rep,
    }

    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "data_quality_report.json").write_text(
        json.dumps(full_report, indent=2), encoding="utf-8"
    )

    md_lines = [
        "# THE BLACKOUT — Data Quality & Cleaning Report",
        "",
        "> **Synthetic Benchmark Notice:** All datasets are synthetic benchmark files supplied for the bonus mission.",
        "",
        "## Summary of Cleaning Fixes",
        "",
        "| Dataset | Raw Rows | Clean Rows | Key Fixes Applied |",
        "|---|---:|---:|---|",
        f"| `terrain.csv` | {terrain_rep['raw_rows']} | {terrain_rep['clean_rows']} | {terrain_rep['duplicate_cells_removed']} dup cells removed; {terrain_rep['elevation_ft_converted_to_m']} ft→m; {terrain_rep['fuel_density_sentinels_fixed']} `-999` fuel sentinels fixed; {terrain_rep['fuel_moisture_nulls_imputed']} moisture NaNs imputed; {terrain_rep['rock_non_fuel_cells']} rock non-fuel |",
        f"| `thermal_packets.csv` | {thermal_rep['raw_rows']} | {thermal_rep['clean_rows']} | {thermal_rep['duplicate_packet_ids_removed']} dup packet_ids removed; {thermal_rep['pct_converted_to_fraction']} pct→fraction; {thermal_rep['nan_values_dropped']} NaNs dropped; {thermal_rep['values_below_zero_clipped']} `<0` & {thermal_rep['values_above_one_clipped']} `>1` clipped |",
        f"| `weather_packets.csv` | {wp_rep['raw_rows']} | {wp_rep['clean_rows']} | {wp_rep['kmh_converted_to_ms']} km/h→m/s; {wp_rep['wind_deg_neg_sentinel_to_nan']} `<0°` sentinel→NaN; {wp_rep['wind_deg_over_360_wrapped']} `>360°` wrapped |",
        f"| `core_reference/weather.csv` | {rw_rep['raw_rows']} | {rw_rep['clean_rows']} | {rw_rep['exact_duplicates_removed']} exact dups & {rw_rep['station_hour_duplicates_removed']} station-hour dups removed; {rw_rep['kmh_converted_to_ms']} km/h→m/s; {rw_rep['wind_speed_nulls']} speed NaNs retained (reference only, unused in checkpoints) |",
        f"| `historical_transitions.csv` | {ht_rep['raw_rows']} | {ht_rep['clean_rows']} | {ht_rep['exact_duplicates_removed']} exact dups removed; {ht_rep['moisture_nulls_imputed']} moisture NaNs imputed (median {ht_rep['moisture_fill_median']}); `scenario_id` = numeric IDs 0–119 |",
        "",
        f"Coordinate mapping check (`x_m == col*100` and `y_m == row*100`): **{terrain_rep['coord_mapping_verified']}**.",
    ]
    (out_dir / "data_quality_report.md").write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    return full_report
