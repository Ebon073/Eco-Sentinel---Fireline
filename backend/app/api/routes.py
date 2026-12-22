"""FastAPI routes for Eco Sentinel — The Fireline."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Literal, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.benchmarking.experiments import run_benchmark_suite
from app.benchmarking.scenarios import SCENARIO_NAMES
from app.config import load_config, resolve_path
from app.optimisation.optimiser import VALID_STRATEGIES
from app.simulation.simulation_runner import run_simulation

router = APIRouter()


class ExperimentRequest(BaseModel):
    strategy: Literal["none", "random", "greedy", "greedy_firebreak", "hungarian"] = "greedy_firebreak"
    seed: int = Field(default=42, ge=0, le=10_000_000)
    scenario: Literal[
        "normal",
        "wind_shift",
        "wind_surge",
        "low_humidity",
        "second_ignition",
        "unit_unavailable",
    ] = "normal"
    num_units: Optional[int] = Field(default=4, ge=0, le=16)
    duration_hours: Optional[float] = Field(default=12.0, gt=0.0, le=48.0)
    compute_risk_maps: bool = True
    experiment_id: Optional[str] = None


class BenchmarkRequest(BaseModel):
    trials: int = Field(default=10, ge=2, le=100)
    base_seed: int = Field(default=1000, ge=0, le=10_000_000)
    scenario: Literal[
        "normal",
        "wind_shift",
        "wind_surge",
        "low_humidity",
        "second_ignition",
        "unit_unavailable",
    ] = "normal"
    duration_hours: float = Field(default=10.0, gt=0.0, le=48.0)
    num_units: Optional[int] = Field(default=4, ge=1, le=16)


def _experiments_dir():
    cfg = load_config()
    return resolve_path(cfg["storage"]["results_dir"]) / "experiments"


def _metrics_dir():
    cfg = load_config()
    return resolve_path(cfg["storage"]["results_dir"]) / "metrics"


@router.get("/health")
def health() -> Dict[str, Any]:
    return {
        "status": "ok",
        "service": "Eco Sentinel — The Fireline API",
        "strategies": list(VALID_STRATEGIES),
        "scenarios": list(SCENARIO_NAMES),
    }


@router.post("/experiments")
def create_experiment(req: ExperimentRequest) -> Dict[str, Any]:
    try:
        res = run_simulation(
            strategy=req.strategy,
            seed=req.seed,
            scenario=req.scenario,
            num_units=req.num_units,
            duration_hours=req.duration_hours,
            record_frames=True,
            compute_risk_maps=req.compute_risk_maps,
            save_outputs=True,
            experiment_id=req.experiment_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {
        "experiment_id": res["experiment_id"],
        "config_hash": res["config_hash"],
        "strategy": res["strategy"],
        "seed": res["seed"],
        "scenario": res["scenario"],
        "frame_count": res["frame_count"],
        "metrics": res["metrics"],
    }


@router.get("/experiments")
def list_experiments() -> Dict[str, List[Dict[str, Any]]]:
    exp_root = _experiments_dir()
    if not exp_root.exists():
        return {"experiments": []}
    items: List[Dict[str, Any]] = []
    for meta_path in sorted(exp_root.glob("*/metadata.json"), reverse=True):
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            mtime = meta_path.stat().st_mtime
            items.append(
                {
                    "experiment_id": meta.get("experiment_id"),
                    "strategy": meta.get("strategy"),
                    "seed": meta.get("seed"),
                    "scenario": meta.get("scenario"),
                    "num_units": meta.get("num_units"),
                    "duration_hours": meta.get("duration_hours"),
                    "frame_count": meta.get("frame_count"),
                    "config_hash": meta.get("config_hash"),
                    "created_at": mtime,
                    "metrics": meta.get("metrics"),
                }
            )
        except Exception:
            continue
    return {"experiments": items}


@router.get("/experiments/{experiment_id}")
def get_experiment(experiment_id: str) -> Dict[str, Any]:
    meta_path = _experiments_dir() / experiment_id / "metadata.json"
    if not meta_path.exists():
        raise HTTPException(status_code=404, detail=f"Experiment '{experiment_id}' not found")
    return json.loads(meta_path.read_text(encoding="utf-8"))


@router.get("/experiments/{experiment_id}/frames")
def get_experiment_frames(experiment_id: str) -> Dict[str, Any]:
    frames_path = _experiments_dir() / experiment_id / "frames.json"
    if not frames_path.exists():
        raise HTTPException(status_code=404, detail=f"Frames for '{experiment_id}' not found")
    frames = json.loads(frames_path.read_text(encoding="utf-8"))
    return {"experiment_id": experiment_id, "frames": frames}


@router.get("/experiments/{experiment_id}/metrics")
def get_experiment_metrics(experiment_id: str) -> Dict[str, Any]:
    metrics_path = _experiments_dir() / experiment_id / "metrics.json"
    if not metrics_path.exists():
        raise HTTPException(status_code=404, detail=f"Metrics for '{experiment_id}' not found")
    return json.loads(metrics_path.read_text(encoding="utf-8"))


@router.get("/experiments/{experiment_id}/risk-map")
def get_experiment_risk_map(experiment_id: str) -> Dict[str, Any]:
    risk_path = _experiments_dir() / experiment_id / "risk_map.json"
    if not risk_path.exists():
        raise HTTPException(status_code=404, detail=f"Risk map for '{experiment_id}' not found")
    return json.loads(risk_path.read_text(encoding="utf-8"))


@router.get("/benchmarks")
def list_benchmarks() -> Dict[str, Any]:
    m_dir = _metrics_dir()
    if not m_dir.exists():
        return {"benchmarks": []}
    reports = []
    for p in sorted(m_dir.glob("benchmark_*.json"), reverse=True):
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            reports.append(
                {
                    "filename": p.name,
                    "scenario": data.get("scenario"),
                    "trials": data.get("trials"),
                    "base_seed": data.get("base_seed"),
                    "strategies": data.get("strategies"),
                    "summaries": data.get("summaries"),
                    "comparisons": data.get("comparisons"),
                }
            )
        except Exception:
            continue
    return {"benchmarks": reports}


@router.get("/benchmarks/unit-sweep")
def get_unit_sweep() -> Dict[str, Any]:
    path = _metrics_dir() / "unit_sweep.json"
    if not path.exists():
        raise HTTPException(status_code=404, detail="Unit sweep results not yet generated")
    return json.loads(path.read_text(encoding="utf-8"))


@router.get("/benchmarks/scenario-suite")
def get_scenario_suite() -> Dict[str, Any]:
    ms_path = _metrics_dir() / "scenario_multiseed_current.json"
    if ms_path.exists():
        data = json.loads(ms_path.read_text(encoding="utf-8"))
        data["mode"] = "multiseed"
        return data
    path = _metrics_dir() / "scenario_suite.json"
    if not path.exists():
        raise HTTPException(status_code=404, detail="Scenario suite results not yet generated")
    data = json.loads(path.read_text(encoding="utf-8"))
    data["mode"] = "single_seed"
    return data


@router.get("/benchmarks/heldout")
def get_heldout_benchmark(trials: int | None = None) -> Dict[str, Any]:
    if trials is not None:
        path = _metrics_dir() / f"benchmark_heldout_{trials}t.json"
        if not path.exists():
            raise HTTPException(status_code=404, detail=f"Held-out {trials}-seed benchmark not yet generated")
        return json.loads(path.read_text(encoding="utf-8"))
    for fname in ("benchmark_heldout_100t.json", "benchmark_heldout_50t.json"):
        path = _metrics_dir() / fname
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))
    raise HTTPException(status_code=404, detail="Held-out benchmark not yet generated")


@router.get("/benchmarks/sensitivity-robustness")
def get_sensitivity_robustness(mode: str | None = None) -> Dict[str, Any]:
    if mode == "exploratory":
        path = _metrics_dir() / "sensitivity_robustness.json"
        if not path.exists():
            raise HTTPException(status_code=404, detail="Exploratory 10-seed sensitivity suite not yet generated")
        return json.loads(path.read_text(encoding="utf-8"))
    if mode == "confirmatory":
        path = _metrics_dir() / "sensitivity_robustness_50t.json"
        if not path.exists():
            raise HTTPException(status_code=404, detail="Confirmatory 50-seed sensitivity suite not yet generated")
        return json.loads(path.read_text(encoding="utf-8"))
    for fname in ("sensitivity_robustness_50t.json", "sensitivity_robustness.json"):
        path = _metrics_dir() / fname
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))
    raise HTTPException(status_code=404, detail="Sensitivity & robustness suite not yet generated")


@router.get("/ml/report")
def get_ml_report() -> Dict[str, Any]:
    real_path = _metrics_dir() / "ignition_ml_report.json"
    if real_path.exists():
        return json.loads(real_path.read_text(encoding="utf-8"))
    ver_path = _metrics_dir() / "ml_pipeline_verification.json"
    if ver_path.exists():
        return json.loads(ver_path.read_text(encoding="utf-8"))
    raise HTTPException(status_code=404, detail="No ML evaluation report available yet")


@router.post("/benchmarks/run")
def trigger_benchmark(req: BenchmarkRequest) -> Dict[str, Any]:
    report = run_benchmark_suite(
        trials=req.trials,
        base_seed=req.base_seed,
        scenario=req.scenario,
        duration_hours=req.duration_hours,
        num_units=req.num_units,
        save_report=True,
    )
    return {
        "scenario": report["scenario"],
        "trials": report["trials"],
        "summaries": report["summaries"],
        "comparisons": report["comparisons"],
    }


def _blackout_dir() -> Path:
    return resolve_path("results/blackout")


def _read_blackout_json(path: Path, detail: str) -> Dict[str, Any]:
    if not path.exists():
        raise HTTPException(status_code=404, detail=detail)
    return json.loads(path.read_text(encoding="utf-8"))


@router.get("/blackout/scenarios")
def get_blackout_scenarios() -> Dict[str, Any]:
    bdir = _blackout_dir()
    scenarios = []
    for sc in ("CAL01", "BLIND01", "BLIND02"):
        meta_path = bdir / "scenarios" / sc / "meta.json"
        if meta_path.exists():
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            meta["has_truth"] = bool(sc == "CAL01" and meta.get("has_truth"))
            scenarios.append(meta)
    return {
        "dataset_type": "synthetic_benchmark_the_blackout",
        "scenarios": scenarios,
    }


@router.get("/blackout/quality/{scenario}")
def get_blackout_quality(scenario: str) -> Dict[str, Any]:
    data = _read_blackout_json(
        _blackout_dir() / "data_quality_report.json",
        "Blackout data quality report not generated yet",
    )
    return {"scenario": scenario, **data}


@router.get("/blackout/state/{scenario}/{checkpoint}")
def get_blackout_state(scenario: str, checkpoint: int) -> Dict[str, Any]:
    data = _read_blackout_json(
        _blackout_dir() / "scenarios" / scenario / f"state_ck{checkpoint}.json",
        f"Blackout state for {scenario} checkpoint {checkpoint} not found",
    )
    # Defense-in-depth: never return truth for BLIND scenarios
    if scenario != "CAL01":
        data.pop("truth", None)
    return data


@router.get("/blackout/forecast/{scenario}/{checkpoint}/{horizon}")
def get_blackout_forecast(scenario: str, checkpoint: int, horizon: int) -> Dict[str, Any]:
    if horizon not in (3, 6):
        raise HTTPException(status_code=400, detail="horizon must be 3 (+30m) or 6 (+60m)")
    data = _read_blackout_json(
        _blackout_dir() / "scenarios" / scenario / f"state_ck{checkpoint}.json",
        f"Blackout forecast for {scenario} checkpoint {checkpoint} not found",
    )
    key = f"p_new_affected_{horizon}"
    out: Dict[str, Any] = {
        "scenario_id": scenario,
        "cutoff_step": checkpoint,
        "horizon_steps": horizon,
        "horizon_minutes": horizon * 10,
        "grid_size": data.get("grid_size", 64),
        "probabilities": data[key],
    }
    if scenario == "CAL01" and "truth" in data:
        out["truth"] = data["truth"].get(f"new_affected_{horizon}")
    return out


@router.get("/blackout/trust/{scenario}/{checkpoint}")
def get_blackout_trust(scenario: str, checkpoint: int) -> Dict[str, Any]:
    return _read_blackout_json(
        _blackout_dir() / "scenarios" / scenario / f"trust_ck{checkpoint}.json",
        f"Blackout trust report for {scenario} checkpoint {checkpoint} not found",
    )


@router.get("/blackout/weather/{scenario}/{checkpoint}")
def get_blackout_weather(scenario: str, checkpoint: int) -> Dict[str, Any]:
    return _read_blackout_json(
        _blackout_dir() / "scenarios" / scenario / f"weather_ck{checkpoint}.json",
        f"Blackout weather report for {scenario} checkpoint {checkpoint} not found",
    )


@router.get("/blackout/plan/{scenario}/{checkpoint}")
def get_blackout_plan(scenario: str, checkpoint: int) -> Dict[str, Any]:
    return _read_blackout_json(
        _blackout_dir() / "scenarios" / scenario / f"plan_ck{checkpoint}.json",
        f"Blackout containment plan for {scenario} checkpoint {checkpoint} not found",
    )


@router.get("/blackout/evaluation")
def get_blackout_evaluation() -> Dict[str, Any]:
    return _read_blackout_json(
        _blackout_dir() / "evaluation_cal01.json",
        "Blackout CAL01 evaluation not generated yet",
    )


@router.get("/blackout/evaluation/strict")
def get_blackout_evaluation_strict() -> Dict[str, Any]:
    return _read_blackout_json(
        _blackout_dir() / "evaluation_cal01_strict_temporal.json",
        "Blackout strict temporal evaluation not generated yet",
    )


@router.get("/blackout/closed-loop")
def get_blackout_closed_loop() -> Dict[str, Any]:
    return _read_blackout_json(
        _blackout_dir() / "closed_loop_cal01.json",
        "Blackout closed-loop CAL01 containment report not generated yet",
    )


@router.get("/blackout/sensors/{scenario}/{checkpoint}")
def get_blackout_sensors(scenario: str, checkpoint: int) -> Dict[str, Any]:
    data = _read_blackout_json(
        _blackout_dir() / "scenarios" / scenario / f"trust_ck{checkpoint}.json",
        f"Blackout sensors for {scenario} checkpoint {checkpoint} not found",
    )
    return {
        "scenario_id": scenario,
        "cutoff_step": checkpoint,
        "sources": data.get("sources", {}),
        "pairwise_conflicts": data.get("pairwise_conflicts", {}),
        "conflict_cells": data.get("conflict_cells", []),
    }


@router.get("/blackout/conflicts/{scenario}")
def get_blackout_conflicts(scenario: str) -> Dict[str, Any]:
    return _read_blackout_json(
        _blackout_dir() / "scenarios" / scenario / "conflicts_timeline.json",
        f"Blackout conflicts timeline for {scenario} not found",
    )


@router.get("/blackout/forecast-compare/{scenario}/{checkpoint}")
def get_blackout_forecast_compare(scenario: str, checkpoint: int) -> Dict[str, Any]:
    data = _read_blackout_json(
        _blackout_dir() / "scenarios" / scenario / f"state_ck{checkpoint}.json",
        f"Blackout state for {scenario} checkpoint {checkpoint} not found",
    )
    # Defense-in-depth: never return truth for BLIND scenarios
    if scenario != "CAL01":
        data.pop("truth", None)
    return {
        "scenario_id": scenario,
        "cutoff_step": checkpoint,
        "grid_size": data.get("grid_size", 64),
        "p_burning_now": data.get("p_burning_now"),
        "p_affected_now": data.get("p_affected_now"),
        "p_new_affected_3": data.get("p_new_affected_3"),
        "p_new_affected_6": data.get("p_new_affected_6"),
        "coverage": data.get("coverage"),
        "coverage_pct": data.get("coverage_pct"),
        "entropy": data.get("entropy"),
    }
