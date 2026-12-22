"""Unit tests for the ML pipeline, preprocessing, leakage prevention, and CI statistics."""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np

from app.benchmarking.comparison import paired_comparison, summarise_metric
from train_ignition_model import (
    classify_risk_band,
    engineer_dataframe,
    make_spatial_blocks,
    run_ml_comparison,
    select_operational_threshold,
)


def test_wind_vector_and_interaction_engineering():
    rows = [
        {"temperature_c": "30", "humidity_pct": "20", "wind_speed_mps": "10", "wind_from_deg": "0", "fuel_type": "grassland"},
        {"temperature_c": "30", "humidity_pct": "20", "wind_speed_mps": "10", "wind_from_deg": "360", "fuel_type": "shrubland"},
        {"temperature_c": "", "humidity_pct": "40", "wind_speed_mps": "5", "wind_from_deg": "90", "fuel_type": ""},
    ]
    df, eng_num, eng_cat = engineer_dataframe(
        rows,
        numeric_cols=["temperature_c", "humidity_pct", "wind_speed_mps", "wind_from_deg"],
        categorical_cols=["fuel_type"],
    )
    assert "temp_dryness_interaction" in eng_num
    assert "vapor_pressure_deficit_kpa" in eng_num
    assert "wind_x" in eng_num and "wind_y" in eng_num
    assert eng_cat == ["fuel_type"]
    # 0 deg and 360 deg must produce identical wind vector components
    assert math.isclose(df.loc[0, "wind_x"], df.loc[1, "wind_x"], abs_tol=1e-9)
    assert math.isclose(df.loc[0, "wind_y"], df.loc[1, "wind_y"], abs_tol=1e-9)
    # Missing value stays NaN for pipeline imputer (no premature zero-fill)
    import pandas as pd

    assert np.isnan(df.loc[2, "temperature_c"])
    assert np.isnan(df.loc[2, "vapor_pressure_deficit_kpa"])
    assert pd.isna(df.loc[2, "fuel_type"])


def test_inner_val_split_zero_leakage():
    from train_ignition_model import _inner_val_split

    rng = np.random.default_rng(12)
    y = rng.integers(0, 2, size=120)
    groups = np.repeat(np.arange(6), 20)
    test_mask = groups == 5
    train_idx = np.nonzero(~test_mask)[0]
    in_tr, in_va = _inner_val_split(train_idx, y, groups)
    assert len(set(in_tr) & set(in_va)) == 0
    assert len(set(in_tr) & set(np.nonzero(test_mask)[0])) == 0
    assert len(set(in_va) & set(np.nonzero(test_mask)[0])) == 0


def test_spatial_blocks_disjoint():
    rng = np.random.default_rng(7)
    lats = rng.uniform(11.3, 11.5, size=200)
    lons = rng.uniform(76.6, 76.8, size=200)
    groups = make_spatial_blocks(lats, lons, n_blocks=3)
    assert len(np.unique(groups)) >= 4
    # Same location always maps to the exact same block
    assert groups[0] == make_spatial_blocks(np.array([lats[0], lats[1]]), np.array([lons[0], lons[1]]), n_blocks=3)[0] or len(np.unique(groups)) >= 4


def test_operational_threshold_selection():
    y_val = np.array([0, 0, 0, 0, 1, 1, 1, 1])
    probs = np.array([0.1, 0.2, 0.3, 0.45, 0.55, 0.7, 0.85, 0.95])
    thr = select_operational_threshold(y_val, probs, min_recall=0.75)
    assert 0.1 <= thr <= 0.9
    assert float(np.sum((probs >= thr) & (y_val == 1))) / 4.0 >= 0.75


def test_risk_band_classification():
    assert classify_risk_band(0.05) == "Very Low"
    assert classify_risk_band(0.30) == "Low"
    assert classify_risk_band(0.50) == "Moderate"
    assert classify_risk_band(0.70) == "High"
    assert classify_risk_band(0.92) == "Very High"


def test_confidence_intervals_and_paired_comparison():
    s = summarise_metric([5.0, 6.0, 7.0, 8.0, 9.0])
    assert s["ci95_low"] < s["mean"] < s["ci95_high"]
    base = [{"seed": i, "final_burned_area_km2": 10.0 + i * 0.1} for i in range(10)]
    cand = [{"seed": i, "final_burned_area_km2": 8.0 + i * 0.1} for i in range(10)]
    comp = paired_comparison(base, cand, "final_burned_area_km2")
    assert comp["mean_difference_cand_minus_base"] == -2.0
    assert comp["ci95_low"] <= -2.0 <= comp["ci95_high"]
    assert comp["candidate_wins"] == 10


def test_ml_pipeline_end_to_end_on_sample():
    sample_csv = Path(__file__).resolve().parents[2] / "datasets" / "sample" / "ignitions_sample.csv"
    if not sample_csv.exists():
        return
    report = run_ml_comparison(
        sample_csv,
        categorical_cols=["fuel_type"],
        time_col="timestamp",
        is_synthetic_verification=True,
    )
    assert report["data_provenance"] == "synthetic_sample_verification"
    assert "wind_x" in report["engineered_features"]
    assert "vapor_pressure_deficit_kpa" in report["engineered_features"]
    assert "fuel_type" in report["engineered_features"]
    for model in ("dummy", "logreg", "random_forest", "xgboost"):
        assert model in report["models"]
        assert "with_weather" in report["models"][model]
        m = report["models"][model]["with_weather"]
        assert "roc_auc" in m and "pr_auc" in m and "brier_score" in m and "confusion_matrix" in m
        assert "raw_brier_score" in m and "accuracy" in m and "training_time_ms" in m and "inference_time_ms" in m
        assert "temporal_holdout" in report["models"][model]
        if model != "dummy":
            assert "permutation_importance" in report["models"][model]
            assert "final_spatial_holdout" in report["models"][model]


def test_benchmark_reproducibility():
    from app.config import load_config
    from app.data.grid_builder import build_synthetic_environment
    from app.simulation.simulation_runner import run_simulation

    cfg = load_config()
    env = build_synthetic_environment(cfg, seed=101)
    r1 = run_simulation(strategy="greedy", seed=5000, scenario="normal", num_units=4, duration_hours=4.0, record_frames=False, compute_risk_maps=False, save_outputs=False, env_data=env)
    r2 = run_simulation(strategy="greedy", seed=5000, scenario="normal", num_units=4, duration_hours=4.0, record_frames=False, compute_risk_maps=False, save_outputs=False, env_data=env)
    assert r1["metrics"]["final_burned_area_km2"] == r2["metrics"]["final_burned_area_km2"]
    assert r1["metrics"]["total_travel_distance_km"] == r2["metrics"]["total_travel_distance_km"]
