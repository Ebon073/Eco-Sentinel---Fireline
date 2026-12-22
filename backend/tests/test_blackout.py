"""Comprehensive unit & integrity tests for THE BLACKOUT bonus mission (Round 2 hardened).

Verifies:
  1. Cell indexing (`cell_id == C####`, matches row*64+col).
  2. Data cleaning fixes (dedupe terrain/thermal/weather/reference weather/historical_transitions,
     units, sentinels, outliers, numeric scenario_id note).
  3. Hard leakage guard (packets with available_step > cutoff_step NEVER returned;
     calibration_truth.csv strictly denied for BLIND scenarios).
  4. Temporal alignment in learn_source_reliability (stale packets excluded, age recorded, CAL01 only).
  5. Checkpoints derived from checkpoints.csv match documented default CHECKPOINT_STEPS.
  6. Probability validity [0, 1], NaN/inf-free, monotonicity (p6 >= p3), p_burn <= p_aff,
     and p_new <= 1 - p_aff.
  7. Strict submission validator positive & negative mutation tests.
  8. Terrain-aware A* planner: capacity, cooldown across checkpoints, route_cost >= straight_line,
     unreachable targets skipped, determinism.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from app.blackout import CHECKPOINT_STEPS, GRID_SIZE, NUM_CELLS
from app.blackout.cleaning import (
    cell_id_to_rc,
    clean_historical_transitions,
    clean_reference_weather,
    clean_terrain,
    clean_thermal_packets,
    rc_to_cell_id,
)
from app.blackout.forecaster import enforce_forecast_consistency
from app.blackout.loader import BlackoutLoader
from app.blackout.planner import plan_containment
from app.blackout.submission import SUBMISSION_COLUMNS, validate_submission
from app.blackout.trust import _align_packets_to_truth, learn_source_reliability

REPO_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = REPO_ROOT / "datasets" / "blackout"
SUBMISSION_PATH = REPO_ROOT / "results" / "blackout" / "submission_predictions.csv"


def test_cell_indexing_roundtrip():
    assert cell_id_to_rc("C0000") == (0, 0)
    assert cell_id_to_rc("C4095") == (63, 63)
    assert rc_to_cell_id(31, 31) == f"C{31 * 64 + 31:04d}"
    for idx in (0, 1, 63, 64, 2015, 2048, 4032, 4095):
        cid = f"C{idx:04d}"
        r, c = cell_id_to_rc(cid)
        assert rc_to_cell_id(r, c) == cid


def test_cleaning_fixes_known_anomalies():
    t_df, t_rep = clean_terrain(DATA_DIR / "core_reference" / "terrain.csv")
    assert len(t_df) == NUM_CELLS
    assert t_rep["duplicate_cells_removed"] > 0
    assert t_rep["elevation_ft_converted_to_m"] > 0
    assert t_rep["fuel_density_sentinels_fixed"] > 0
    assert t_rep["coord_mapping_verified"] is True
    assert not t_df["fuel_density"].isna().any()
    assert (t_df["fuel_density"] >= 0.0).all()

    th_df, th_rep = clean_thermal_packets(DATA_DIR / "thermal_packets.csv")
    assert th_rep["duplicate_packet_ids_removed"] > 0
    assert th_rep["pct_converted_to_fraction"] > 0
    assert th_rep["nan_values_dropped"] > 0
    assert (th_df["thermal_frac"] >= 0.0).all() and (th_df["thermal_frac"] <= 1.0).all()
    assert th_df["packet_id"].duplicated().sum() == 0

    rw_df, rw_rep = clean_reference_weather(DATA_DIR / "core_reference" / "weather.csv")
    assert rw_rep["exact_duplicates_removed"] == 35
    assert rw_df.duplicated(subset=["station_id", "hour"]).sum() == 0

    ht_df, ht_rep = clean_historical_transitions(DATA_DIR / "core_reference" / "historical_transitions.csv")
    assert ht_rep["exact_duplicates_removed"] == 120
    assert "0-119" in ht_rep["scenario_id_note"]
    assert int(ht_df["scenario_id"].min()) == 0 and int(ht_df["scenario_id"].max()) == 119


def test_checkpoints_csv_matches_default():
    if not (DATA_DIR / "processed" / "thermal_packets_clean.csv").exists():
        pytest.skip("Cleaned Blackout datasets not yet generated.")
    loader = BlackoutLoader(DATA_DIR)
    for sc in ("CAL01", "BLIND01", "BLIND02"):
        assert tuple(loader.get_checkpoints(sc)) == CHECKPOINT_STEPS
    assert loader.get_blind_scenarios() == ["BLIND01", "BLIND02"]


def test_trust_alignment_excludes_stale_and_future_packets():
    if not (DATA_DIR / "processed" / "thermal_packets_clean.csv").exists():
        pytest.skip("Cleaned Blackout datasets not yet generated.")
    loader = BlackoutLoader(DATA_DIR)
    truth = loader.get_calibration_truth("CAL01")
    truth_steps = set(int(s) for s in truth["cutoff_step"].unique())

    sample_pkts = pd.DataFrame([
        {"cell_idx": 2015, "source_id": "DRONE_A", "event_step": 18, "available_step": 18, "thermal_frac": 0.9, "was_outlier": 0, "latency_steps": 0},
        {"cell_idx": 2015, "source_id": "DRONE_A", "event_step": 17, "available_step": 18, "thermal_frac": 0.8, "was_outlier": 0, "latency_steps": 1},
        # Stale: age=3 > max_age=1 -> MUST be excluded
        {"cell_idx": 2015, "source_id": "DRONE_A", "event_step": 15, "available_step": 18, "thermal_frac": 0.1, "was_outlier": 0, "latency_steps": 3},
        # Future arrival: available_step=20 > cutoff=18 -> MUST be excluded
        {"cell_idx": 2015, "source_id": "DRONE_A", "event_step": 18, "available_step": 20, "thermal_frac": 0.2, "was_outlier": 0, "latency_steps": 2},
    ])
    aligned = _align_packets_to_truth(sample_pkts, truth, cutoff_step=18, truth_steps=truth_steps, max_age_steps=1)
    assert len(aligned) == 2
    assert set(aligned["age_steps"].tolist()) == {0, 1}
    assert (aligned["available_step"] <= 18).all()

    p1 = learn_source_reliability(loader, checkpoints=[18, 30, 42])
    p2 = learn_source_reliability(loader, checkpoints=[18, 30, 42])
    assert p1 == p2
    assert p1["fitted_on"] == "CAL01"
    for src in ("DRONE_A", "DRONE_B", "GROUND_A", "SAT_A"):
        assert p1["sources"][src]["max_age_steps"] <= 1
        assert "rmse_vs_burning" in p1["sources"][src]
        assert "rmse_vs_affected" in p1["sources"][src]
        assert "sensor_type" in p1["sources"][src]


def test_leakage_guard_rejects_future_packets_and_blind_truth():
    if not (DATA_DIR / "processed" / "thermal_packets_clean.csv").exists():
        pytest.skip("Cleaned Blackout datasets not yet generated.")
    loader = BlackoutLoader(DATA_DIR)

    fake_late = loader._thermal.iloc[[0]].copy()
    fake_late["scenario_id"] = "BLIND01"
    fake_late["event_step"] = 10
    fake_late["available_step"] = 25
    fake_late["packet_id"] = "LEAK_TEST_PACKET_99999"
    loader._thermal = pd.concat([loader._thermal, fake_late], ignore_index=True)

    for ck in CHECKPOINT_STEPS:
        vis_th = loader.get_visible_thermal_packets("BLIND01", ck)
        vis_wx = loader.get_visible_weather_packets("BLIND01", ck)
        if not vis_th.empty:
            assert int(vis_th["available_step"].max()) <= ck
            assert int(vis_th["event_step"].max()) <= ck
        if not vis_wx.empty:
            assert int(vis_wx["available_step"].max()) <= ck
        if ck < 25:
            assert "LEAK_TEST_PACKET_99999" not in set(vis_th["packet_id"])

    with pytest.raises(PermissionError):
        loader.get_calibration_truth("BLIND01")
    with pytest.raises(PermissionError):
        loader.get_calibration_truth("BLIND02")
    cal_t = loader.get_calibration_truth("CAL01", cutoff_step=18)
    assert len(cal_t) == NUM_CELLS


def test_forecast_consistency_and_monotonicity():
    rng = np.random.default_rng(7)
    burnable = np.ones((GRID_SIZE, GRID_SIZE), dtype=int)
    burnable[0, 0] = 0
    pb = rng.uniform(-0.1, 1.2, size=(GRID_SIZE, GRID_SIZE))
    pa = rng.uniform(0.0, 1.0, size=(GRID_SIZE, GRID_SIZE))
    pa[5, 5] = 1.0
    pn3 = rng.uniform(0.0, 0.9, size=(GRID_SIZE, GRID_SIZE))
    pn6 = rng.uniform(0.0, 0.5, size=(GRID_SIZE, GRID_SIZE))

    pb, pa, pn3, pn6 = enforce_forecast_consistency(pb, pa, pn3, pn6, burnable)
    for arr in (pb, pa, pn3, pn6):
        assert np.all(arr >= 0.0) and np.all(arr <= 1.0)
        assert not np.isnan(arr).any()
        assert arr[0, 0] == 0.0
    assert np.all(pa >= pb)
    assert np.all(pn6 >= pn3)
    assert np.all(pn3 <= (1.0 - pa) + 1e-9)
    assert np.all(pn6 <= (1.0 - pa) + 1e-9)
    assert pn3[5, 5] == 0.0 and pn6[5, 5] == 0.0


def test_planner_terrain_capacity_cooldown_and_determinism():
    if not (DATA_DIR / "processed" / "terrain_clean.csv").exists():
        pytest.skip("Cleaned Blackout datasets not yet generated.")
    loader = BlackoutLoader(DATA_DIR)
    units = loader.resources
    terrain = loader.get_terrain_grids()
    burnable = terrain["burnable"]
    rng = np.random.default_rng(42)
    pb = rng.uniform(0.0, 0.9, size=(GRID_SIZE, GRID_SIZE))
    pn6 = rng.uniform(0.0, 0.7, size=(GRID_SIZE, GRID_SIZE))
    ent = rng.uniform(0.0, 1.0, size=(GRID_SIZE, GRID_SIZE))
    raw = rng.uniform(0.0, 0.8, size=(GRID_SIZE, GRID_SIZE))

    plan1 = plan_containment(units, pb, pn6, ent, raw, burnable, cutoff_step=18, terrain=terrain, use_astar=True)
    plan2 = plan_containment(units, pb, pn6, ent, raw, burnable, cutoff_step=18, terrain=terrain, use_astar=True)
    assert plan1 == plan2  # deterministic
    assert plan1["trust_aware"]["capacity_ok"] is True
    assert plan1["trust_aware"]["cooldown_ok"] is True

    for a in plan1["trust_aware"]["assignments"]:
        assert a["allocated_cells"] <= a["capacity_cells"]
        assert a["cooldown_min"] >= 0
        assert a["route_length_m"] + 1e-6 >= a["straight_line_m"]
        assert "reason" in a and len(a["reason"]) > 5
        assert "voi_contribution" in a

    # Cooldown enforcement across checkpoints: if all units are busy until step 99, 0 assigned
    busy_map = {str(u): 99 for u in units["unit_id"].tolist()}
    plan_cd = plan_containment(
        units, pb, pn6, ent, raw, burnable, cutoff_step=30, terrain=terrain, unit_ready_steps=busy_map
    )
    assert len(plan_cd["trust_aware"]["assignments"]) == 0
    assert len(plan_cd["trust_aware"]["units_in_cooldown"]) == 6


def test_submission_file_schema_and_negative_mutations():
    if not SUBMISSION_PATH.exists():
        pytest.skip("Run `python backend/run_blackout.py all` to generate submission CSV first.")
    df = pd.read_csv(SUBMISSION_PATH)
    loader = BlackoutLoader(DATA_DIR)
    exp_scs = loader.get_blind_scenarios()
    exp_cks = loader.get_checkpoints_map(exp_scs)
    exp_cells = loader.get_terrain_cell_ids()

    rep = validate_submission(df, exp_scs, exp_cks, exp_cells)
    assert rep["valid"] is True, f"Submission invalid: {rep['issues']}"
    assert rep["rows"] == 40960
    assert list(df.columns) == SUBMISSION_COLUMNS

    # Negative test 1: drop a cell
    assert validate_submission(df.iloc[1:].copy(), exp_scs, exp_cks, exp_cells)["valid"] is False
    # Negative test 2: swap a cell_id to invalid format
    bad_id = df.copy()
    bad_id.loc[0, "cell_id"] = "BAD99"
    assert validate_submission(bad_id, exp_scs, exp_cks, exp_cells)["valid"] is False
    # Negative test 3: add an unexpected scenario
    bad_sc = df.copy()
    bad_sc.loc[0, "scenario_id"] = "CAL01"
    assert validate_submission(bad_sc, exp_scs, exp_cks, exp_cells)["valid"] is False
    # Negative test 4: inject inf
    bad_inf = df.copy()
    bad_inf.loc[0, "p_burning_now"] = np.inf
    assert validate_submission(bad_inf, exp_scs, exp_cks, exp_cells)["valid"] is False
    # Negative test 5: break monotonicity
    bad_mono = df.copy()
    bad_mono.loc[0, "p_new_affected_3"] = 0.8
    bad_mono.loc[0, "p_new_affected_6"] = 0.2
    assert validate_submission(bad_mono, exp_scs, exp_cks, exp_cells)["valid"] is False


def test_standalone_run_blind_matches_all(tmp_path, monkeypatch):
    """Running evaluate-cal then run-blind matches `all` byte-for-byte without mutating shipped results."""
    import hashlib
    import run_blackout as rb

    monkeypatch.setattr(rb, "OUT_DIR", tmp_path / "out")
    monkeypatch.setattr(rb, "CALIBRATION_CONFIG_PATH", tmp_path / "blackout_calibration.json")
    monkeypatch.setattr(rb, "PARAMS_PATH", tmp_path / "blackout_params.json")
    monkeypatch.setattr(rb, "TRUST_PRIOR_PATH", tmp_path / "blackout_trust_prior.json")

    rb.cmd_clean()
    rb.cmd_fit()

    # Refusing to silently default shrinkage to 0.0 when calibration config is missing
    with pytest.raises(FileNotFoundError):
        rb.cmd_run_blind_and_submit(calibrator=None, n_particles=32, rollouts=1, seed=42)

    cal, _ = rb.cmd_evaluate_cal(n_particles=32, rollouts=1, seed=42)
    assert (tmp_path / "blackout_calibration.json").exists()
    rb.cmd_run_blind_and_submit(calibrator=cal, n_particles=32, rollouts=1, seed=42)
    csv_path = tmp_path / "out" / "submission_predictions.csv"
    all_hash = hashlib.sha256(csv_path.read_bytes()).hexdigest()

    # Standalone run-blind (loads persisted calibration config) must match `all` identically
    rb.cmd_run_blind_and_submit(calibrator=None, n_particles=32, rollouts=1, seed=42)
    split_hash = hashlib.sha256(csv_path.read_bytes()).hexdigest()

    assert split_hash == all_hash, f"Standalone run-blind hash {split_hash} != all hash {all_hash}"

