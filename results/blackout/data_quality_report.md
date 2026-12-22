# THE BLACKOUT — Data Quality & Cleaning Report

> **Synthetic Benchmark Notice:** All datasets are synthetic benchmark files supplied for the bonus mission.

## Summary of Cleaning Fixes

| Dataset | Raw Rows | Clean Rows | Key Fixes Applied |
|---|---:|---:|---|
| `terrain.csv` | 4186 | 4096 | 90 dup cells removed; 180 ft→m; 70 `-999` fuel sentinels fixed; 130 moisture NaNs imputed; 206 rock non-fuel |
| `thermal_packets.csv` | 60533 | 57256 | 1354 dup packet_ids removed; 27162 pct→fraction; 1923 NaNs dropped; 2405 `<0` & 684 `>1` clipped |
| `weather_packets.csv` | 4087 | 3916 | 1972 km/h→m/s; 99 `<0°` sentinel→NaN; 87 `>360°` wrapped |
| `core_reference/weather.csv` | 1571 | 1536 | 35 exact dups & 0 station-hour dups removed; 794 km/h→m/s; 75 speed NaNs retained (reference only, unused in checkpoints) |
| `historical_transitions.csv` | 12120 | 12000 | 120 exact dups removed; 300 moisture NaNs imputed (median 0.277); `scenario_id` = numeric IDs 0–119 |

Coordinate mapping check (`x_m == col*100` and `y_m == row*100`): **True**.
