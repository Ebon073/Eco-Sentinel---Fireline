"""Generate clearly-labelled SAMPLE datasets in datasets/sample/ to test the M1/ML pipeline offline.

NOTE: These are procedurally generated SAMPLE files for end-to-end verification ONLY.
They are NOT real field measurements and must never be placed in datasets/raw/ or
presented as organiser-supplied hackathon datasets.
"""

from __future__ import annotations

import csv
import math
import sys
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

from app.config import REPO_ROOT, load_config
from app.data.grid_builder import build_synthetic_environment


def generate_sample_datasets() -> None:
    sample_dir = REPO_ROOT / "datasets" / "sample"
    sample_dir.mkdir(parents=True, exist_ok=True)
    cfg = load_config()
    env = build_synthetic_environment(cfg, seed=101)
    bounds = env.bounds
    lats, lons = bounds.cell_centers()
    rng = np.random.default_rng(2026)

    # 1. Sample hourly weather time series (24 hours)
    weather_path = sample_dir / "weather_hourly_sample.csv"
    t0 = datetime(2026, 6, 15, 6, 0, 0)
    with weather_path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["timestamp", "temperature_c", "humidity_pct", "wind_speed_mps", "wind_from_deg", "provenance"])
        for h in range(25):
            ts = (t0 + timedelta(hours=h)).strftime("%Y-%m-%dT%H:%M:%S")
            temp = round(24.0 + 13.0 * math.sin((h - 2) * math.pi / 20.0) + float(rng.normal(0, 0.5)), 2)
            hum = round(float(np.clip(58.0 - 30.0 * math.sin((h - 2) * math.pi / 20.0) + rng.normal(0, 2.0), 12, 88)), 2)
            ws = round(float(np.clip(5.2 + 2.8 * math.sin(h * math.pi / 12.0) + rng.normal(0, 0.4), 1.5, 14.0)), 2)
            wd = round(float((225.0 + 18.0 * math.sin(h / 4.0) + rng.normal(0, 3.0)) % 360.0), 1)
            w.writerow([ts, temp, hum, ws, wd, "synthetic_sample"])

    # 2. Sample terrain & land-cover grid CSV (4,096 cells)
    terrain_path = sample_dir / "terrain_grid_sample.csv"
    with terrain_path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["row", "col", "latitude", "longitude", "elevation_m", "slope_deg", "aspect_deg", "fuel_type", "fuel_moisture", "fuel_load", "provenance"])
        for r in range(env.size):
            for c in range(env.size):
                w.writerow([
                    r,
                    c,
                    round(float(lats[r, c]), 6),
                    round(float(lons[r, c]), 6),
                    round(float(env.elevation[r, c]), 2),
                    round(float(env.slope_deg[r, c]), 2),
                    round(float(env.aspect_deg[r, c]), 2),
                    int(env.fuel_type[r, c]),
                    round(float(env.fuel_moisture[r, c]), 4),
                    round(float(env.fuel_load[r, c]), 2),
                    "synthetic_sample",
                ])

    # 3. Sample labelled ignition CSV (~1,000 rows) for testing train_ignition_model.py
    fuel_names = {1: "grassland", 2: "shrubland", 3: "dense_forest", 4: "urban_interface"}
    ign_path = sample_dir / "ignitions_sample.csv"
    with ign_path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow([
            "timestamp", "latitude", "longitude", "fuel_type", "fuel_moisture", "elevation", "slope_deg",
            "fuel_load", "temperature_c", "humidity_pct", "wind_speed_mps", "wind_from_deg", "label", "provenance",
        ])
        for idx in range(1200):
            r = int(rng.integers(0, env.size))
            c = int(rng.integers(0, env.size))
            ftype = int(env.fuel_type[r, c])
            if ftype == 0:
                continue
            ts = (t0 + timedelta(hours=idx * 2)).strftime("%Y-%m-%dT%H:%M:%S")
            temp = float(np.clip(rng.normal(33.0, 5.5), 18.0, 44.0))
            hum = float(np.clip(rng.normal(30.0, 14.0), 8.0, 80.0))
            ws = float(np.clip(rng.normal(6.8, 3.0), 0.5, 16.0))
            wd = float(rng.uniform(0.0, 360.0))
            moist = float(env.fuel_moisture[r, c])
            elev = float(env.elevation[r, c])
            slope = float(env.slope_deg[r, c])
            fload = float(env.fuel_load[r, c])
            logit = (
                -1.2
                - 6.5 * (moist - 0.16)
                + 0.10 * (temp - 30.0)
                - 0.04 * (hum - 30.0)
                + 0.12 * (ws - 6.0)
                + 0.45 * (fload - 1.0)
                + 0.03 * slope
            )
            prob = 1.0 / (1.0 + math.exp(-logit))
            label = 1 if rng.random() < prob else 0
            # Inject ~2% realistic missingness so imputer pipelines are exercised end-to-end
            temp_out: Any = "" if rng.random() < 0.02 else round(temp, 2)
            hum_out: Any = "" if rng.random() < 0.02 else round(hum, 2)
            ftype_out = "" if rng.random() < 0.02 else fuel_names.get(ftype, "shrubland")
            w.writerow([
                ts,
                round(float(lats[r, c]), 6),
                round(float(lons[r, c]), 6),
                ftype_out,
                round(moist, 4),
                round(elev, 2),
                round(slope, 2),
                round(fload, 2),
                temp_out,
                hum_out,
                round(ws, 2),
                round(wd, 1),
                label,
                "synthetic_sample",
            ])

    # 4. Demo sample: Extreme fire-weather series (wind surge + 90-deg shift)
    extreme_weather_path = sample_dir / "weather_extreme_demo_sample.csv"
    with extreme_weather_path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["timestamp", "temperature_c", "humidity_pct", "wind_speed_mps", "wind_from_deg", "provenance"])
        for h in range(25):
            ts = (t0 + timedelta(hours=h)).strftime("%Y-%m-%dT%H:%M:%S")
            temp = round(31.0 + 10.0 * math.sin((h - 1) * math.pi / 18.0) + float(rng.normal(0, 0.4)), 2)
            hum = round(float(np.clip(28.0 - 15.0 * math.sin((h - 1) * math.pi / 18.0) + rng.normal(0, 1.5), 8, 55)), 2)
            ws = round(float(np.clip(9.5 + (4.5 if 6 <= h <= 14 else 0.0) + rng.normal(0, 0.5), 4.0, 18.0)), 2)
            wd = round(float((220.0 + (90.0 if h >= 8 else 0.0) + rng.normal(0, 2.5)) % 360.0), 1)
            w.writerow([ts, temp, hum, ws, wd, "synthetic_sample"])

    # 5. Demo sample: Imbalanced ignition dataset (~12% positive rate) for PR-curve & threshold demos
    imb_path = sample_dir / "ignitions_imbalanced_demo_sample.csv"
    with imb_path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow([
            "timestamp", "latitude", "longitude", "fuel_type", "fuel_moisture", "elevation", "slope_deg",
            "fuel_load", "temperature_c", "humidity_pct", "wind_speed_mps", "wind_from_deg", "label", "provenance",
        ])
        for idx in range(1000):
            r = int(rng.integers(0, env.size))
            c = int(rng.integers(0, env.size))
            ftype = int(env.fuel_type[r, c])
            if ftype == 0:
                continue
            ts = (t0 + timedelta(hours=idx * 2)).strftime("%Y-%m-%dT%H:%M:%S")
            temp = float(np.clip(rng.normal(31.0, 5.5), 16.0, 44.0))
            hum = float(np.clip(rng.normal(36.0, 15.0), 8.0, 85.0))
            ws = float(np.clip(rng.normal(6.0, 2.8), 0.5, 16.0))
            wd = float(rng.uniform(0.0, 360.0))
            moist = float(env.fuel_moisture[r, c])
            elev = float(env.elevation[r, c])
            slope = float(env.slope_deg[r, c])
            fload = float(env.fuel_load[r, c])
            logit = (
                -2.6
                - 6.5 * (moist - 0.16)
                + 0.11 * (temp - 30.0)
                - 0.045 * (hum - 35.0)
                + 0.12 * (ws - 6.0)
                + 0.45 * (fload - 1.0)
                + 0.03 * slope
            )
            prob = 1.0 / (1.0 + math.exp(-logit))
            label = 1 if rng.random() < prob else 0
            w.writerow([
                ts,
                round(float(lats[r, c]), 6),
                round(float(lons[r, c]), 6),
                fuel_names.get(ftype, "shrubland"),
                round(moist, 4),
                round(elev, 2),
                round(slope, 2),
                round(fload, 2),
                round(temp, 2),
                round(hum, 2),
                round(ws, 2),
                round(wd, 1),
                label,
                "synthetic_sample",
            ])

    print(f"Generated sample datasets in {sample_dir}:")
    for p in sorted(sample_dir.glob("*.csv")):
        print(f"  - {p.name} ({p.stat().st_size} bytes)")


if __name__ == "__main__":
    generate_sample_datasets()
