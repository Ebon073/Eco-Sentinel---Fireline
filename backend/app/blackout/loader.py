"""Single central leakage-safe data loader for THE BLACKOUT.

Hard rules enforced here:
  1. Only packets with `available_step <= cutoff_step` (and `event_step <= cutoff_step`)
     are EVER returned for a checkpoint.
  2. `calibration_truth.csv` can ONLY be read for `scenario_id == 'CAL01'`. Any attempt
     to request truth for a BLIND scenario raises PermissionError.
"""

from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

from app.blackout import GRID_SIZE


class BlackoutLoader:
    def __init__(self, data_dir: Path):
        self.data_dir = Path(data_dir)
        self.processed_dir = self.data_dir / "processed"
        self._scenarios = pd.read_csv(self.data_dir / "scenario_catalog.csv")
        self._checkpoints = pd.read_csv(self.data_dir / "checkpoints.csv")
        self._sources = pd.read_csv(self.data_dir / "sensor_sources.csv")
        self._resources = pd.read_csv(self.data_dir / "core_reference" / "resources.csv")

        terrain_path = self.processed_dir / "terrain_clean.csv"
        thermal_path = self.processed_dir / "thermal_packets_clean.csv"
        weather_path = self.processed_dir / "weather_packets_clean.csv"
        hist_path = self.processed_dir / "historical_transitions_clean.csv"

        if not (terrain_path.exists() and thermal_path.exists() and weather_path.exists()):
            raise FileNotFoundError(
                "Cleaned Blackout files missing in datasets/blackout/processed/. Run `python backend/run_blackout.py clean` first."
            )

        self._terrain = pd.read_csv(terrain_path)
        self._thermal = pd.read_csv(thermal_path)
        self._weather = pd.read_csv(weather_path)
        self._hist = pd.read_csv(hist_path) if hist_path.exists() else None
        self._cal_truth: Optional[pd.DataFrame] = None

    @property
    def scenarios(self) -> pd.DataFrame:
        return self._scenarios.copy()

    @property
    def sources(self) -> pd.DataFrame:
        return self._sources.copy()

    @property
    def resources(self) -> pd.DataFrame:
        return self._resources.copy()

    @property
    def terrain(self) -> pd.DataFrame:
        return self._terrain.copy()

    @property
    def historical_transitions(self) -> Optional[pd.DataFrame]:
        return self._hist.copy() if self._hist is not None else None

    def get_checkpoints(self, scenario_id: str) -> List[int]:
        sub = self._checkpoints[self._checkpoints["scenario_id"] == scenario_id]
        return sorted(int(x) for x in sub["cutoff_step"].unique())

    def get_blind_scenarios(self) -> List[str]:
        """Derive blind scenario IDs strictly from scenario_catalog.csv."""
        sub = self._scenarios[self._scenarios["split"].str.lower() == "blind"]
        return sorted(str(x) for x in sub["scenario_id"].unique())

    def get_checkpoints_map(self, scenarios: Optional[List[str]] = None) -> Dict[str, List[int]]:
        """Return {scenario_id: sorted checkpoint steps} derived from checkpoints.csv."""
        target_scs = scenarios if scenarios is not None else sorted(str(x) for x in self._scenarios["scenario_id"].unique())
        return {sc: self.get_checkpoints(sc) for sc in target_scs}

    def get_terrain_cell_ids(self) -> List[str]:
        """Return sorted canonical cell_id list from cleaned terrain."""
        return self._terrain.sort_values("cell_idx")["cell_id"].astype(str).tolist()

    def get_sensor_sources_map(self) -> Dict[str, Dict[str, str]]:
        """Return metadata from sensor_sources.csv keyed by source_id."""
        out: Dict[str, Dict[str, str]] = {}
        for row in self._sources.to_dict(orient="records"):
            sid = str(row["source_id"])
            out[sid] = {
                "source_id": sid,
                "sensor_type": str(row.get("sensor_type", "unknown")),
                "thermal_units": str(row.get("thermal_units", "fraction or pct")),
                "description": str(row.get("description", "")),
            }
        return out

    def get_terrain_grids(self) -> Dict[str, np.ndarray]:
        """Return 64x64 NumPy arrays for elevation, slope, fuel_density, fuel_moisture, burnable."""
        t = self._terrain.sort_values("cell_idx")
        elev = t["elevation_m"].to_numpy(dtype=np.float64).reshape(GRID_SIZE, GRID_SIZE)
        dy, dx = np.gradient(elev, 100.0)
        slope_deg = np.degrees(np.arctan(np.hypot(dx, dy)))
        return {
            "elevation_m": elev,
            "slope_deg": slope_deg,
            "fuel_density": t["fuel_density"].to_numpy(dtype=np.float64).reshape(GRID_SIZE, GRID_SIZE),
            "fuel_moisture": t["fuel_moisture"].to_numpy(dtype=np.float64).reshape(GRID_SIZE, GRID_SIZE),
            "burnable": t["burnable"].to_numpy(dtype=np.int64).reshape(GRID_SIZE, GRID_SIZE),
            "land_cover": t["land_cover"].to_numpy().reshape(GRID_SIZE, GRID_SIZE),
        }

    def get_visible_thermal_packets(self, scenario_id: str, cutoff_step: int) -> pd.DataFrame:
        """Leakage-safe gate: return ONLY thermal packets with available_step <= cutoff_step."""
        mask = (
            (self._thermal["scenario_id"] == scenario_id)
            & (self._thermal["available_step"] <= cutoff_step)
            & (self._thermal["event_step"] <= cutoff_step)
        )
        out = self._thermal.loc[mask].copy()
        if not out.empty:
            assert int(out["available_step"].max()) <= cutoff_step, "LEAKAGE VIOLATION: future thermal packet"
            assert int(out["event_step"].max()) <= cutoff_step, "LEAKAGE VIOLATION: future thermal event"
        return out

    def get_visible_weather_packets(self, scenario_id: str, cutoff_step: int) -> pd.DataFrame:
        """Leakage-safe gate: return ONLY weather packets with available_step <= cutoff_step."""
        mask = (
            (self._weather["scenario_id"] == scenario_id)
            & (self._weather["available_step"] <= cutoff_step)
            & (self._weather["event_step"] <= cutoff_step)
        )
        out = self._weather.loc[mask].copy()
        if not out.empty:
            assert int(out["available_step"].max()) <= cutoff_step, "LEAKAGE VIOLATION: future weather packet"
            assert int(out["event_step"].max()) <= cutoff_step, "LEAKAGE VIOLATION: future weather event"
        return out

    def get_calibration_truth(self, scenario_id: str, cutoff_step: Optional[int] = None) -> pd.DataFrame:
        """Strictly refuse to load truth for any BLIND scenario."""
        if scenario_id != "CAL01":
            raise PermissionError(
                f"Access denied: ground truth is strictly forbidden for scenario '{scenario_id}'."
            )
        if self._cal_truth is None:
            self._cal_truth = pd.read_csv(self.data_dir / "calibration_truth.csv")
            self._cal_truth["cell_idx"] = self._cal_truth["cell_id"].str[1:].astype(int)
        sub = self._cal_truth[self._cal_truth["scenario_id"] == "CAL01"]
        if cutoff_step is not None:
            sub = sub[sub["cutoff_step"] == cutoff_step]
        return sub.sort_values(["cutoff_step", "cell_idx"]).copy()
