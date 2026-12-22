"""End-to-end simulation runner with depot refill, firebreaks, reaction-time metric, and paired SeedSequence streams."""

from __future__ import annotations

import json
import math
import time
import uuid
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from app.agents.movement import advance_unit_along_path, astar_path
from app.agents.suppression import SuppressionModel
from app.agents.unit import FirefightingUnit, UnitStatus
from app.benchmarking.metrics import compute_final_metrics, compute_step_metrics
from app.benchmarking.scenarios import build_scenario
from app.config import config_hash, deep_merge, load_config, resolve_path
from app.data.grid_builder import EnvironmentalGridData, build_synthetic_environment
from app.optimisation.optimiser import StrategyOptimiser
from app.prediction.ignition_model import compute_heuristic_ignition_susceptibility
from app.prediction.propagation_model import estimate_burn_probability
from app.prediction.vulnerability import compute_vulnerability_map
from app.simulation.fire_engine import FireEngine
from app.simulation.grid import CellState, SimulationGrid
from app.simulation.weather_model import WeatherTimeline

FRAME_SCHEMA_VERSION = "1.1.0"


def _create_units(cfg: Dict[str, Any], num_units: int | None = None) -> List[FirefightingUnit]:
    ag_cfg = cfg["agents"]
    count = int(num_units if num_units is not None else ag_cfg["initial_units"])
    positions = ag_cfg.get("default_positions", [[8, 8], [8, 55], [55, 8], [55, 55]])
    size = int(cfg["simulation"]["grid_size"])
    units: List[FirefightingUnit] = []
    for i in range(count):
        if i < len(positions):
            pos = (int(positions[i][0]), int(positions[i][1]))
        else:
            pos = (min(size - 2, 6 + (i * 9) % (size - 12)), 6 if i % 2 == 0 else size - 7)
        units.append(
            FirefightingUnit(
                unit_id=f"U{i + 1}",
                position=pos,
                speed_m_per_step=float(ag_cfg["speed_m_per_step"]),
                capacity=float(ag_cfg["resource_capacity"]),
                cooldown_duration=int(ag_cfg["cooldown_steps"]),
                refill_duration=int(ag_cfg.get("refill_steps", 2)),
            )
        )
    return units


def _nearest_depot(pos: Tuple[int, int], depots: List[Tuple[int, int]]) -> Tuple[int, int]:
    return min(depots, key=lambda d: math.hypot(pos[0] - d[0], pos[1] - d[1]))


def _build_frame(
    experiment_id: str,
    step: int,
    timestep_minutes: int,
    grid: SimulationGrid,
    units: List[FirefightingUnit],
    weather_dict: Dict[str, float],
    depots: List[Tuple[int, int]],
) -> Dict[str, Any]:
    return {
        "schema_version": FRAME_SCHEMA_VERSION,
        "experiment_id": experiment_id,
        "step": step,
        "time_minutes": step * timestep_minutes,
        "weather": weather_dict,
        "depots": [[d[0], d[1]] for d in depots],
        "grid_state": grid.state.astype(int).tolist(),
        "units": [u.to_dict() for u in units],
        "metrics": compute_step_metrics(grid, units, step, timestep_minutes),
    }


def run_simulation(
    strategy: str = "greedy",
    seed: int = 42,
    scenario: str = "normal",
    num_units: int | None = None,
    duration_hours: float | None = None,
    cfg_overrides: Dict[str, Any] | None = None,
    record_frames: bool = True,
    compute_risk_maps: bool = True,
    save_outputs: bool = True,
    experiment_id: str | None = None,
    env_data: Optional[EnvironmentalGridData] = None,
    mc_runs_override: int | None = None,
) -> Dict[str, Any]:
    """Execute one deterministic wildfire simulation experiment."""
    t_start = time.perf_counter()
    cfg = load_config()
    if cfg_overrides:
        cfg = deep_merge(cfg, cfg_overrides)

    timestep_min = int(cfg["simulation"]["timestep_minutes"])
    dur_hours = float(duration_hours if duration_hours is not None else cfg["simulation"]["duration_hours"])
    max_steps = max(1, int(round((dur_hours * 60.0) / timestep_min)))
    c_hash = config_hash(cfg)

    exp_id = experiment_id or f"{strategy}_{scenario}_s{seed}_{uuid.uuid4().hex[:6]}"
    env = env_data if env_data is not None else build_synthetic_environment(cfg, seed=101)
    scen = build_scenario(scenario, cfg)

    ag_cfg = cfg["agents"]
    depots = [
        (int(d[0]), int(d[1]))
        for d in ag_cfg.get("depot_positions", [[8, 8], [8, 55], [55, 8], [55, 55]])
    ]
    refill_threshold = float(ag_cfg.get("refill_threshold_ratio", 0.10))

    # Separate random streams: fire RNG is identical across strategies for the same seed!
    ss = np.random.SeedSequence(seed)
    fire_seed, agent_seed, pred_seed = ss.spawn(3)
    fire_rng = np.random.default_rng(fire_seed)
    agent_rng = np.random.default_rng(agent_seed)

    initial_ignition = [tuple(pt) for pt in cfg["simulation"]["initial_ignition"]]
    grid = SimulationGrid.from_environment(
        env,
        initial_ignition=initial_ignition,
        base_intensity=float(cfg["fire"].get("intensity_base", 1.0)),
    )

    fire_engine = FireEngine(cfg)
    units = [] if strategy.lower() == "none" else _create_units(cfg, num_units=num_units)
    suppression = SuppressionModel(ag_cfg)
    optimiser = StrategyOptimiser(strategy, cfg)

    risk_maps: Dict[str, Any] = {}
    burn_prob_map: Optional[np.ndarray] = None
    vulnerability_map: Optional[np.ndarray] = None
    if compute_risk_maps:
        base_weather = scen.weather_timeline.at_step(0)
        # Use persistence weather forecast at t=0 so the optimiser never leaks future wind shifts/surges
        forecast_timeline = WeatherTimeline(base=base_weather)
        ign_res = compute_heuristic_ignition_susceptibility(env, base_weather)
        mc_runs = mc_runs_override if mc_runs_override is not None else int(cfg["prediction"]["monte_carlo_runs"])
        horizon = min(max_steps, int(cfg["prediction"]["horizon_steps"]))
        burn_prob = estimate_burn_probability(
            grid,
            forecast_timeline,
            cfg,
            seed=int(pred_seed.generate_state(1)[0]),
            num_runs=mc_runs,
            horizon_steps=horizon,
            start_step=0,
        )
        burn_prob_map = burn_prob
        vulnerability_map = compute_vulnerability_map(
            burn_prob,
            env,
            weights=cfg["prediction"].get("vulnerability_weights"),
        )
        risk_maps = {
            "ignition_mode": ign_res.mode,
            "ignition_model_name": ign_res.model_name,
            "ignition_limitations": ign_res.limitations,
            "ignition_probability": np.round(ign_res.probability_map, 3).tolist(),
            "propagation_probability": np.round(burn_prob, 3).tolist(),
            "vulnerability": np.round(vulnerability_map, 3).tolist(),
            "fuel_type": env.fuel_type.astype(int).tolist(),
            "elevation": np.round(env.elevation, 1).tolist(),
            "provenance": env.provenance,
            "monte_carlo_runs": mc_runs,
            "horizon_steps": horizon,
        }

    frames: List[Dict[str, Any]] = []
    if record_frames:
        frames.append(
            _build_frame(
                exp_id, 0, timestep_min, grid, units, scen.weather_timeline.at_step(0).to_dict(), depots
            )
        )

    first_suppression_step: int | None = None
    containment_step: int | None = None
    steps_executed = 0
    assignment_compute_ms = 0.0

    # Track reaction time after the first scenario disruption event
    disruption_steps = sorted(
        set(
            [ev.step for ev in scen.weather_timeline.events]
            + [ev[0] for ev in scen.secondary_ignitions]
            + [ev[0] for ev in scen.unit_failure_events]
        )
    )
    pending_disruption_step: int | None = None
    reaction_time_steps: int | None = None

    for step in range(1, max_steps + 1):
        steps_executed = step
        weather = scen.weather_timeline.at_step(step)

        if step in disruption_steps and pending_disruption_step is None and reaction_time_steps is None:
            pending_disruption_step = step

        for ev_step, ir, ic in scen.secondary_ignitions:
            if ev_step == step:
                grid.ignite(ir, ic, intensity_value=float(cfg["fire"].get("intensity_base", 1.0)))

        for ev_step, u_idx in scen.unit_failure_events:
            if ev_step == step and 0 <= u_idx < len(units):
                units[u_idx].mark_unavailable()

        # Recompute Monte Carlo P_burn and vulnerability when weather shifts or new ignition occurs
        # (uses persistence forecast of CURRENT weather only — zero future forecast leakage)
        weather_or_ignition_event = (
            any(ev.step == step for ev in scen.weather_timeline.events)
            or any(ev[0] == step for ev in scen.secondary_ignitions)
        )
        if compute_risk_maps and weather_or_ignition_event:
            current_forecast = WeatherTimeline(base=weather)
            mc_runs = mc_runs_override if mc_runs_override is not None else int(cfg["prediction"]["monte_carlo_runs"])
            horizon = min(max_steps - step + 1, int(cfg["prediction"]["horizon_steps"]))
            burn_prob_map = estimate_burn_probability(
                grid,
                current_forecast,
                cfg,
                seed=int(pred_seed.generate_state(1)[0]) + step,
                num_runs=mc_runs,
                horizon_steps=max(1, horizon),
                start_step=0,
            )
            vulnerability_map = compute_vulnerability_map(
                burn_prob_map,
                env,
                weights=cfg["prediction"].get("vulnerability_weights"),
            )

        # Synchronous vectorised wildfire step
        fire_engine.step(grid, weather, fire_rng)

        if strategy.lower() != "none" and units:
            assignment_changed = False

            for u in units:
                if u.status == UnitStatus.UNAVAILABLE:
                    continue
                if u.status == UnitStatus.REFILLING:
                    u.tick_refill()
                    continue
                u.tick_cooldown()

                # Trigger return to depot when low on water
                if (
                    u.status not in {UnitStatus.RETURNING_TO_DEPOT, UnitStatus.REFILLING}
                    and u.needs_refill(refill_threshold)
                ):
                    depot = _nearest_depot(u.position, depots)
                    path = astar_path(u.position, depot, grid.env.move_cost, grid.env.passable) or []
                    u.send_to_depot(depot, path)
                    continue

                # Release if target is no longer valid
                if u.target is not None and u.status not in {UnitStatus.RETURNING_TO_DEPOT, UnitStatus.REFILLING}:
                    tr, tc = u.target
                    if u.action_mode == "suppress" and grid.state[tr, tc] != CellState.BURNING:
                        u.release(enter_cooldown=False)
                    elif u.action_mode == "firebreak" and grid.state[tr, tc] not in {CellState.UNBURNED, CellState.BURNING}:
                        u.release(enter_cooldown=False)

            replan_due = (step == 1) or (step % max(1, optimiser.replan_interval) == 0)
            if replan_due and optimiser.strategy == "hungarian":
                replan_units = [u for u in units if u.can_be_reassigned]
                locked_targets = {
                    u.target
                    for u in units
                    if u.status == UnitStatus.OPERATING and u.target is not None
                }
                t_assign = time.perf_counter()
                new_assign = optimiser.compute_assignments(
                    replan_units,
                    grid,
                    agent_rng,
                    vulnerability_map=vulnerability_map,
                    claimed_targets=locked_targets,
                    weather=weather,
                    burn_prob_map=burn_prob_map,
                )
                assignment_compute_ms += (time.perf_counter() - t_assign) * 1000.0
                for u in replan_units:
                    if u.unit_id in new_assign:
                        tgt, mode = new_assign[u.unit_id]
                        if tgt != u.target or mode != u.action_mode:
                            path = astar_path(u.position, tgt, grid.env.move_cost, grid.env.passable)
                            if path is not None:
                                u.assign(tgt, path, action_mode=mode)
                                assignment_changed = True
            else:
                avail_units = [u for u in units if u.is_available]
                claimed = {
                    u.target
                    for u in units
                    if u.target is not None and u.status != UnitStatus.RETURNING_TO_DEPOT
                }
                t_assign = time.perf_counter()
                new_assign = optimiser.compute_assignments(
                    avail_units,
                    grid,
                    agent_rng,
                    vulnerability_map=vulnerability_map,
                    claimed_targets=claimed,
                    weather=weather,
                    burn_prob_map=burn_prob_map,
                )
                assignment_compute_ms += (time.perf_counter() - t_assign) * 1000.0
                for u in avail_units:
                    if u.unit_id in new_assign:
                        tgt, mode = new_assign[u.unit_id]
                        path = astar_path(u.position, tgt, grid.env.move_cost, grid.env.passable)
                        if path is not None:
                            u.assign(tgt, path, action_mode=mode)
                            assignment_changed = True

            if pending_disruption_step is not None and assignment_changed and reaction_time_steps is None:
                reaction_time_steps = step - pending_disruption_step
                pending_disruption_step = None

            # Move, refill, and suppress/build firebreaks
            for u in units:
                if u.status == UnitStatus.RETURNING_TO_DEPOT:
                    advance_unit_along_path(u, grid)
                elif u.status in {UnitStatus.ASSIGNED, UnitStatus.MOVING} and u.target is not None:
                    reached = advance_unit_along_path(u, grid)
                    if reached:
                        res = suppression.operate(u, grid, weather=weather)
                        if res["contained"] and first_suppression_step is None:
                            first_suppression_step = step
                elif u.status == UnitStatus.OPERATING and u.target is not None:
                    res = suppression.operate(u, grid, weather=weather)
                    if res["contained"] and first_suppression_step is None:
                        first_suppression_step = step
                u.record_step_status()

        if record_frames:
            frames.append(
                _build_frame(exp_id, step, timestep_min, grid, units, weather.to_dict(), depots)
            )

        if grid.count_state(CellState.BURNING) == 0:
            containment_step = step
            break

    runtime = time.perf_counter() - t_start
    metrics = compute_final_metrics(
        grid=grid,
        units=units,
        total_steps=steps_executed,
        timestep_minutes=timestep_min,
        first_suppression_step=first_suppression_step,
        containment_step=containment_step,
        runtime_seconds=runtime,
        strategy=strategy.lower(),
        seed=seed,
        scenario=scenario.lower(),
        reaction_time_steps=reaction_time_steps,
        assignment_compute_time_ms=assignment_compute_ms,
    )

    result: Dict[str, Any] = {
        "schema_version": FRAME_SCHEMA_VERSION,
        "experiment_id": exp_id,
        "config_hash": c_hash,
        "config": cfg,
        "strategy": strategy.lower(),
        "seed": seed,
        "scenario": scenario.lower(),
        "num_units": len(units),
        "duration_hours": dur_hours,
        "metrics": metrics,
        "frame_count": len(frames),
    }

    if save_outputs:
        results_root = resolve_path(cfg["storage"]["results_dir"])
        exp_dir = results_root / "experiments" / exp_id
        exp_dir.mkdir(parents=True, exist_ok=True)
        (exp_dir / "metadata.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
        (exp_dir / "metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")
        if record_frames:
            (exp_dir / "frames.json").write_text(json.dumps(frames), encoding="utf-8")
            frames_dir = results_root / "frames"
            frames_dir.mkdir(parents=True, exist_ok=True)
            (frames_dir / f"{exp_id}.json").write_text(json.dumps(frames), encoding="utf-8")
        if compute_risk_maps and risk_maps:
            (exp_dir / "risk_map.json").write_text(json.dumps(risk_maps), encoding="utf-8")
        metrics_dir = results_root / "metrics"
        metrics_dir.mkdir(parents=True, exist_ok=True)
        (metrics_dir / f"{exp_id}.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")

    result["frames"] = frames if record_frames else []
    result["risk_maps"] = risk_maps if compute_risk_maps else {}
    return result
