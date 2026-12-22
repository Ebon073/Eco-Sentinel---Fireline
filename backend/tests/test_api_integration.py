"""FastAPI integration tests for benchmark, ML report, experiment, and risk-map endpoints."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi import HTTPException

from app.api import routes
from app.api.main import app
from app.api.routes import ExperimentRequest
from app.benchmarking.comparison import holm_bonferroni_adjust, paired_comparison, summarise_metric


def test_statistical_iqr_p95_and_effect_sizes():
    vals = [1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 10.0]
    s = summarise_metric(vals)
    assert s["q25"] < s["median"] < s["q75"]
    assert abs(s["iqr"] - (s["q75"] - s["q25"])) <= 1e-3
    assert s["p95"] >= s["q75"] and s["p95"] <= s["max"]

    base = [{"seed": i, "final_burned_area_km2": 10.0 + i * 0.2} for i in range(12)]
    cand = [{"seed": i, "final_burned_area_km2": 7.0 + i * 0.1} for i in range(12)]
    comp = paired_comparison(base, cand, "final_burned_area_km2")
    assert comp["cohens_d"] < 0
    assert comp["rank_biserial_r"] == -1.0

    adj = holm_bonferroni_adjust([0.001, 0.04, 0.03, None])
    assert adj[0] == 0.003
    assert adj[2] == 0.06
    assert adj[1] == 0.06
    assert adj[3] is None


def test_api_routes_registered():
    paths = {getattr(r, "path", "") for r in routes.router.routes}
    for expected in (
        "/health",
        "/benchmarks/heldout",
        "/ml/report",
        "/experiments",
        "/experiments/{experiment_id}/risk-map",
    ):
        assert expected in paths


def test_heldout_benchmark_endpoint_and_missing_handling(monkeypatch, tmp_path: Path):
    data = routes.get_heldout_benchmark(trials=50)
    assert data["trials"] == 50
    assert "summaries" in data and "comparisons" in data
    for s in data["strategies"]:
        sm = data["summaries"][s]["final_burned_area_km2"]
        assert "mean" in sm and "median" in sm and "ci95_low" in sm

    with pytest.raises(HTTPException) as exc_missing:
        routes.get_heldout_benchmark(trials=999)
    assert exc_missing.value.status_code == 404

    monkeypatch.setattr(routes, "_metrics_dir", lambda: tmp_path)
    with pytest.raises(HTTPException) as exc_empty:
        routes.get_heldout_benchmark()
    assert exc_empty.value.status_code == 404


def test_ml_report_endpoint_and_missing_handling(monkeypatch, tmp_path: Path):
    data = routes.get_ml_report()
    assert data["data_provenance"] in ("synthetic_sample_verification", "real_historical_data")
    assert "models" in data and "disclaimer" in data
    assert "feature_ablation" in data
    sel = data.get("selected_model_by_validation", "logreg")
    assert "spatial_generalization" in data["models"][sel]["with_weather"]

    monkeypatch.setattr(routes, "_metrics_dir", lambda: tmp_path)
    with pytest.raises(HTTPException) as exc_empty:
        routes.get_ml_report()
    assert exc_empty.value.status_code == 404


def test_sensitivity_robustness_endpoint(monkeypatch, tmp_path: Path):
    data = routes.get_sensitivity_robustness()
    assert data["suite_type"] == "sensitivity_and_robustness"
    assert "sensitivity" in data and "robustness" in data

    monkeypatch.setattr(routes, "_metrics_dir", lambda: tmp_path)
    with pytest.raises(HTTPException) as exc_empty:
        routes.get_sensitivity_robustness()
    assert exc_empty.value.status_code == 404


def test_experiments_and_risk_map_endpoints():
    listed = routes.list_experiments()
    assert "experiments" in listed

    with pytest.raises(HTTPException) as exc_bad:
        routes.get_experiment_risk_map("nonexistent_exp_id_999")
    assert exc_bad.value.status_code == 404

    exp = routes.create_experiment(
        ExperimentRequest(
            strategy="greedy",
            seed=42,
            scenario="normal",
            num_units=2,
            duration_hours=1.0,
        )
    )
    exp_id = exp["experiment_id"]
    assert exp["frame_count"] >= 1

    rm = routes.get_experiment_risk_map(exp_id)
    for key in (
        "ignition_mode",
        "ignition_model_name",
        "ignition_probability",
        "propagation_probability",
        "vulnerability",
        "provenance",
    ):
        assert key in rm
