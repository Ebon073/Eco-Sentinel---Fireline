"""Dataset inspection utility for Eco Sentinel (Milestone 1).

Supports CSV, JSON, GeoJSON natively using the Python stdlib, and reports
presence/availability for TIFF/GeoTIFF, Shapefile, NetCDF, and Parquet files.
Generates documentation/dataset_inventory.md and documentation/data_quality_report.md.
Never invents contents for missing datasets.
"""

from __future__ import annotations

import csv
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List

from app.config import REPO_ROOT

SUPPORTED_EXTENSIONS = {
    ".csv": "CSV",
    ".json": "JSON",
    ".geojson": "GeoJSON",
    ".tif": "TIFF/GeoTIFF",
    ".tiff": "TIFF/GeoTIFF",
    ".shp": "Shapefile",
    ".nc": "NetCDF",
    ".parquet": "Parquet",
}

LAT_CANDIDATES = {"lat", "latitude", "y"}
LON_CANDIDATES = {"lon", "lng", "longitude", "x"}
TIME_CANDIDATES = {"timestamp", "time", "date", "datetime", "acq_date"}


@dataclass
class DatasetReport:
    filename: str
    path: str
    file_format: str
    size_bytes: int
    row_count: int | None = None
    col_count: int | None = None
    columns: List[str] = field(default_factory=list)
    dtypes: Dict[str, str] = field(default_factory=dict)
    missing_values: Dict[str, int] = field(default_factory=dict)
    duplicate_rows: int = 0
    invalid_coordinates: int = 0
    invalid_values: List[str] = field(default_factory=list)
    crs: str = "unknown"
    spatial_resolution: str = "unknown"
    temporal_resolution: str = "unknown"
    timestamp_columns: List[str] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)


def _infer_dtype(values: List[str]) -> str:
    non_empty = [v.strip() for v in values if v is not None and str(v).strip() != ""]
    if not non_empty:
        return "empty"
    int_ok = True
    float_ok = True
    for v in non_empty[:200]:
        try:
            int(v)
        except ValueError:
            int_ok = False
        try:
            float(v)
        except ValueError:
            float_ok = False
    if int_ok:
        return "int"
    if float_ok:
        return "float"
    return "string"


def inspect_csv(file_path: Path) -> DatasetReport:
    report = DatasetReport(
        filename=file_path.name,
        path=str(file_path),
        file_format="CSV",
        size_bytes=file_path.stat().st_size,
    )
    with file_path.open("r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        cols = list(reader.fieldnames or [])
        report.columns = cols
        report.col_count = len(cols)
        rows = list(reader)
        report.row_count = len(rows)

    missing: Dict[str, int] = {c: 0 for c in report.columns}
    col_samples: Dict[str, List[str]] = {c: [] for c in report.columns}
    seen = set()
    dups = 0
    invalid_coords = 0

    lat_col = next((c for c in report.columns if c.lower() in LAT_CANDIDATES), None)
    lon_col = next((c for c in report.columns if c.lower() in LON_CANDIDATES), None)
    report.timestamp_columns = [c for c in report.columns if c.lower() in TIME_CANDIDATES]

    for row in rows:
        key = tuple(row.get(c, "") for c in report.columns)
        if key in seen:
            dups += 1
        else:
            seen.add(key)

        for c in report.columns:
            val = row.get(c, "")
            if val is None or str(val).strip() in {"", "NaN", "nan", "null", "NULL", "None"}:
                missing[c] += 1
            else:
                col_samples[c].append(str(val))

        if lat_col and lon_col:
            lv, ov = row.get(lat_col, ""), row.get(lon_col, "")
            if lv not in ("", None) and ov not in ("", None):
                try:
                    lat, lon = float(lv), float(ov)
                    if not (-90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0):
                        invalid_coords += 1
                except ValueError:
                    invalid_coords += 1

    report.missing_values = missing
    report.duplicate_rows = dups
    report.invalid_coordinates = invalid_coords
    report.dtypes = {c: _infer_dtype(col_samples[c]) for c in report.columns}
    if lat_col and lon_col:
        report.crs = "EPSG:4326 (assumed from lat/lon columns)"
    if invalid_coords > 0:
        report.invalid_values.append(f"{invalid_coords} rows with out-of-range or non-numeric coordinates")
    return report


def inspect_json(file_path: Path) -> DatasetReport:
    fmt = "GeoJSON" if file_path.suffix.lower() == ".geojson" else "JSON"
    report = DatasetReport(
        filename=file_path.name,
        path=str(file_path),
        file_format=fmt,
        size_bytes=file_path.stat().st_size,
    )
    with file_path.open("r", encoding="utf-8") as fh:
        payload = json.load(fh)

    if isinstance(payload, dict) and payload.get("type") == "FeatureCollection":
        features = payload.get("features", [])
        report.file_format = "GeoJSON"
        report.row_count = len(features)
        report.crs = str(payload.get("crs", "EPSG:4326 (RFC 7946 default)"))
        prop_keys = set()
        for feat in features[:500]:
            if isinstance(feat, dict) and isinstance(feat.get("properties"), dict):
                prop_keys.update(feat["properties"].keys())
        report.columns = sorted(prop_keys)
        report.col_count = len(report.columns)
    elif isinstance(payload, list):
        report.row_count = len(payload)
        if payload and isinstance(payload[0], dict):
            report.columns = sorted(payload[0].keys())
            report.col_count = len(report.columns)
    elif isinstance(payload, dict):
        report.row_count = 1
        report.columns = sorted(payload.keys())
        report.col_count = len(report.columns)
    return report


def inspect_binary_dataset(file_path: Path) -> DatasetReport:
    ext = file_path.suffix.lower()
    fmt = SUPPORTED_EXTENSIONS.get(ext, "Unknown")
    report = DatasetReport(
        filename=file_path.name,
        path=str(file_path),
        file_format=fmt,
        size_bytes=file_path.stat().st_size,
    )
    if ext in {".tif", ".tiff"}:
        try:
            import rasterio  # type: ignore

            with rasterio.open(file_path) as src:
                report.row_count = src.height
                report.col_count = src.width
                report.crs = str(src.crs)
                report.spatial_resolution = str(src.res)
                report.notes.append(f"Bands: {src.count}, dtypes: {src.dtypes}")
        except ImportError:
            report.notes.append("rasterio not installed; install optional GIS stack to inspect GeoTIFF metadata.")
    elif ext == ".shp":
        try:
            import geopandas as gpd  # type: ignore

            gdf = gpd.read_file(file_path)
            report.row_count = len(gdf)
            report.col_count = len(gdf.columns)
            report.columns = list(gdf.columns)
            report.crs = str(gdf.crs)
        except ImportError:
            report.notes.append("geopandas not installed; install optional GIS stack to inspect Shapefile.")
    elif ext == ".parquet":
        try:
            import pandas as pd  # type: ignore

            df = pd.read_parquet(file_path)
            report.row_count = len(df)
            report.col_count = len(df.columns)
            report.columns = list(df.columns)
            report.dtypes = {k: str(v) for k, v in df.dtypes.items()}
            report.missing_values = {k: int(v) for k, v in df.isna().sum().items()}
            report.duplicate_rows = int(df.duplicated().sum())
        except ImportError:
            report.notes.append("pandas/pyarrow not installed; install optional stack to inspect Parquet.")
    elif ext == ".nc":
        report.notes.append("NetCDF detected; requires netCDF4/xarray for full variable inspection.")
    return report


def inspect_directory(data_dir: Path | None = None) -> List[DatasetReport]:
    raw_dir = data_dir or (REPO_ROOT / "datasets" / "raw")
    if not raw_dir.exists():
        return []
    reports: List[DatasetReport] = []
    for path in sorted(raw_dir.rglob("*")):
        if not path.is_file():
            continue
        ext = path.suffix.lower()
        if ext not in SUPPORTED_EXTENSIONS:
            continue
        if ext == ".csv":
            reports.append(inspect_csv(path))
        elif ext in {".json", ".geojson"}:
            reports.append(inspect_json(path))
        else:
            reports.append(inspect_binary_dataset(path))
    return reports


def write_reports(reports: List[DatasetReport], docs_dir: Path | None = None) -> None:
    out_dir = docs_dir or (REPO_ROOT / "documentation")
    out_dir.mkdir(parents=True, exist_ok=True)

    inv_lines = [
        "# Dataset Inventory",
        "",
        "Generated automatically by `backend/app/data/inspect_data.py`.",
        "",
    ]
    qual_lines = [
        "# Data Quality Report",
        "",
        "Generated automatically by `backend/app/data/inspect_data.py`.",
        "",
    ]

    if not reports:
        status_note = (
            "> **Status: Pending Real-Data Integration.** No raw dataset files were found in `datasets/raw/`.\n"
            "> Eco Sentinel has **not** invented or fabricated real dataset contents. "
            "Place supplied hackathon datasets (CSV, JSON, GeoJSON, GeoTIFF, Shapefile, NetCDF, or Parquet) "
            "inside `datasets/raw/` and re-run `python -m app.data.inspect_data`.\n"
        )
        inv_lines.append(status_note)
        qual_lines.append(status_note)
        qual_lines.extend([
            "## Development & Test Data Provenance",
            "",
            "- Until real datasets are supplied, development scenarios and automated tests use explicitly labelled **synthetic** environmental grids generated by `backend/app/data/grid_builder.py`.",
            "- Every grid layer tracks provenance metadata (`observed`, `derived`, `imputed`, or `synthetic`).",
            "- Synthetic values are never presented as real field measurements.",
            "",
        ])
    else:
        inv_lines.append("| Filename | Format | Size (bytes) | Rows | Cols | CRS | Temporal Res | Spatial Res |")
        inv_lines.append("|---|---|---:|---:|---:|---|---|---|")
        for r in reports:
            inv_lines.append(
                f"| `{r.filename}` | {r.file_format} | {r.size_bytes} | {r.row_count} | {r.col_count} | {r.crs} | {r.temporal_resolution} | {r.spatial_resolution} |"
            )
        inv_lines.append("")

        for r in reports:
            qual_lines.extend([
                f"## `{r.filename}` ({r.file_format})",
                "",
                f"- Rows: `{r.row_count}` | Columns: `{r.col_count}`",
                f"- Duplicate rows: `{r.duplicate_rows}`",
                f"- Invalid coordinates: `{r.invalid_coordinates}`",
                f"- Timestamp columns: `{', '.join(r.timestamp_columns) or 'none detected'}`",
            ])
            if r.missing_values:
                missing_nonzero = {k: v for k, v in r.missing_values.items() if v > 0}
                qual_lines.append(f"- Missing values: `{missing_nonzero or 'none'}`")
            if r.invalid_values:
                qual_lines.append(f"- Invalid values: `{'; '.join(r.invalid_values)}`")
            for note in r.notes:
                qual_lines.append(f"- Note: {note}")
            qual_lines.append("")

    (out_dir / "dataset_inventory.md").write_text("\n".join(inv_lines), encoding="utf-8")
    (out_dir / "data_quality_report.md").write_text("\n".join(qual_lines), encoding="utf-8")


def main() -> None:
    reports = inspect_directory()
    write_reports(reports)
    print(f"Inspected {len(reports)} raw dataset(s). Reports written to documentation/.")


if __name__ == "__main__":
    main()
