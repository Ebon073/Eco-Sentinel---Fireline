"""Milestone 5, 6 & 9 — Metrics, paired-seed reproducibility, prediction & API smoke tests."""

from __future__ import annotations

import numpy as np

from app.api.routes import health
from app.prediction.evaluation import evaluate_binary_predictions
from app.simulation.simulation_runner import run_simulation


def test_paired_seed_reproducibility_across_runs():
    r1 = run_simulation(
        strategy="greedy",
        seed=42,
        scenario="normal",
        duration_hours=2.0,
        record_frames=True,
        compute_risk_maps=False,
        save_outputs=False,
    )
    r2 = run_simulation(
        strategy="greedy",
        seed=42,
        scenario="normal",
        duration_hours=2.0,
        record_frames=True,
        compute_risk_maps=False,
        save_outputs=False,
    )
    assert r1["metrics"]["final_burned_area_km2"] == r2["metrics"]["final_burned_area_km2"]
    assert r1["metrics"]["total_travel_distance_m"] == r2["metrics"]["total_travel_distance_m"]
    assert r1["metrics"]["resource_consumed"] == r2["metrics"]["resource_consumed"]
    assert r1["config_hash"] == r2["config_hash"]
    assert len(r1["frames"]) == len(r2["frames"])


def test_burned_area_calculation_matches_cell_area():
    r = run_simulation(
        strategy="none",
        seed=7,
        scenario="normal",
        duration_hours=1.5,
        record_frames=False,
        compute_risk_maps=False,
        save_outputs=False,
    )
    m = r["metrics"]
    expected_km2 = round((m["final_burned_cells"] + m["final_burning_cells"]) * 0.01, 4)
    assert m["final_burned_area_km2"] == expected_km2


def test_binary_evaluation_metrics():
    y_true = np.array([0, 0, 1, 1])
    y_prob = np.array([0.1, 0.3, 0.7, 0.9])
    metrics = evaluate_binary_predictions(y_true, y_prob)
    assert metrics["roc_auc"] == 1.0
    assert metrics["pr_auc"] == 1.0
    assert metrics["precision"] == 1.0
    assert metrics["recall"] == 1.0
    assert metrics["brier_score"] < 0.06


def test_api_health_endpoint():
    body = health()
    assert body["status"] == "ok"
    assert "hungarian" in body["strategies"]
