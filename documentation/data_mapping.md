# Data Mapping — 64 × 64 Spatial Grid

## Target Grid Specification

- Dimensions: `64 × 64` (`4,096` cells)
- Cell resolution: `100 m × 100 m` (`10,000 m²` = `0.01 km²` per cell)
- Total geographical area: `6.4 km × 6.4 km`
- Temporal step: `10 minutes` per simulation step
- Reference CRS: `EPSG:4326` (mapped via `SpatialBounds` in `backend/app/data/spatial_mapping.py`)

## Layer Provenance Schema

Every environmental layer stored in `EnvironmentalGridData` carries explicit provenance metadata:

| Layer | Type / Range | Current Provenance | Mapping Method (when real data provided) |
|---|---|---|---|
| `elevation` | `float32` (m) | `synthetic` | Resample DEM raster (GeoTIFF) via bilinear interpolation |
| `slope_deg` | `float32` (deg) | `derived` | `np.gradient` of `elevation` with 100 m spacing |
| `aspect_deg` | `float32` (deg) | `derived` | `arctan2(dz/dx, -dz/dy)` clockwise from North |
| `fuel_type` | `uint8` (`0..4`) | `synthetic` | Nearest-neighbour / majority class from land-cover raster |
| `fuel_moisture` | `float32` (`0..1`) | `synthetic` | Spatial interpolation + temporal alignment to 10-min step |
| `fuel_load` | `float32` | `synthetic` | Lookup table keyed by `fuel_type` from `config/simulation.yaml` |
| `ecological_value` | `float32` (`0..1`) | `synthetic` | Normalised habitat/forest raster or polygon mask |
| `infrastructure_value` | `float32` (`0..1`) | `synthetic` | Rasterised settlement/road/asset GeoJSON/Shapefile |
| `move_cost` | `float32` | `derived` | Fuel traversal cost × slope difficulty multiplier |
| `passable` | `bool` | `derived` | `fuel_type != 0` (non-fuel barriers impassable) |

> **Temporal alignment note:** Coarser weather observations (e.g., hourly) are linearly interpolated to 10-minute steps via `interpolate_weather_series()` in `backend/app/data/preprocess.py`. Interpolated points are not raw 10-minute sensor measurements.
