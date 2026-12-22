"""Quantitative simulation metrics calculator (Milestone 5)."""

from __future__ import annotations

from typing import Any, Dict, List

from app.agents.unit import FirefightingUnit
from app.simulation.grid import CellState, SimulationGrid


def compute_step_metrics(
    grid: SimulationGrid,
    units: List[FirefightingUnit],
    step: int,
    timestep_minutes: int,
) -> Dict[str, Any]:
    burning = grid.count_state(CellState.BURNING)
    burned = grid.count_state(CellState.BURNED)
    contained = grid.count_state(CellState.CONTAINED)
    non_fuel = grid.count_state(CellState.NON_FUEL)
    unburned = grid.count_state(CellState.UNBURNED)

    total_burned_cells = burned + burning
    cell_area = grid.cell_area_km2
    total_capacity = sum(u.capacity for u in units)
    total_remaining = sum(u.remaining_resource for u in units)
    total_consumed = sum(u.resource_consumed for u in units)
    total_distance_m = sum(u.total_distance_m for u in units)
    active_units = sum(1 for u in units if u.status.value in {"ASSIGNED", "MOVING", "OPERATING"})

    return {
        "step": step,
        "time_minutes": step * timestep_minutes,
        "burning_cells": burning,
        "burned_cells": burned,
        "contained_cells": contained,
        "unburned_cells": unburned,
        "non_fuel_cells": non_fuel,
        "burned_area_km2": round(total_burned_cells * cell_area, 4),
        "contained_area_km2": round(contained * cell_area, 4),
        "active_units": active_units,
        "remaining_resources": round(total_remaining, 2),
        "total_capacity": round(total_capacity, 2),
        "resource_consumed": round(total_consumed, 2),
        "total_travel_distance_m": round(total_distance_m, 1),
    }


def compute_final_metrics(
    grid: SimulationGrid,
    units: List[FirefightingUnit],
    total_steps: int,
    timestep_minutes: int,
    first_suppression_step: int | None,
    containment_step: int | None,
    runtime_seconds: float,
    strategy: str,
    seed: int,
    scenario: str,
    reaction_time_steps: int | None = None,
    assignment_compute_time_ms: float = 0.0,
) -> Dict[str, Any]:
    burning = grid.count_state(CellState.BURNING)
    burned = grid.count_state(CellState.BURNED)
    contained = grid.count_state(CellState.CONTAINED)
    affected = burned + burning + contained
    cell_area = grid.cell_area_km2

    total_capacity = sum(u.capacity for u in units)
    total_consumed = sum(u.resource_consumed for u in units)
    total_remaining = sum(u.remaining_resource for u in units)
    total_distance_m = sum(u.total_distance_m for u in units)

    # Utilisation: fraction of unit-steps spent moving, operating, or refilling
    util_num = sum(u.steps_moving + u.steps_operating for u in units)
    util_den = sum(
        u.steps_available
        + u.steps_moving
        + u.steps_operating
        + u.steps_cooldown
        + u.steps_refilling
        + u.steps_unavailable
        for u in units
    )
    utilisation = (util_num / util_den) if util_den > 0 else 0.0
    total_refills = sum(u.refill_count for u in units)
    total_firebreaks = sum(u.firebreaks_built for u in units)

    # Unprotected high-risk area: high ecological/infrastructure value cells that burned or remain burning
    high_value_mask = (grid.env.ecological_value >= 0.7) | (grid.env.infrastructure_value >= 0.7)
    exposed_high_risk_cells = int(((grid.state == CellState.BURNING) | (grid.state == CellState.BURNED))[high_value_mask].sum())

    fire_status = "CONTAINED" if (burning == 0 and contained > 0) else (
        "EXTINGUISHED" if burning == 0 else "ACTIVE"
    )

    return {
        "strategy": strategy,
        "seed": seed,
        "scenario": scenario,
        "total_steps": total_steps,
        "simulated_hours": round((total_steps * timestep_minutes) / 60.0, 2),
        "final_burned_cells": burned,
        "final_burning_cells": burning,
        "final_burned_area_km2": round((burned + burning) * cell_area, 4),
        "fire_growth_rate_km2_per_hr": round(((burned + burning) * cell_area) / max((total_steps * timestep_minutes) / 60.0, 1e-6), 4),
        "total_affected_area_km2": round(affected * cell_area, 4),
        "unprotected_high_risk_area_km2": round(exposed_high_risk_cells * cell_area, 4),
        "assignment_compute_time_ms": round(assignment_compute_time_ms, 2),
        "contained_cells": contained,
        "contained_area_km2": round(contained * cell_area, 4),
        "first_suppression_time_min": (
            first_suppression_step * timestep_minutes if first_suppression_step is not None else None
        ),
        "containment_time_min": (
            containment_step * timestep_minutes if containment_step is not None else None
        ),
        "reaction_time_steps": reaction_time_steps,
        "reaction_time_min": (
            reaction_time_steps * timestep_minutes if reaction_time_steps is not None else None
        ),
        "fully_contained": burning == 0,
        "final_fire_status": fire_status,
        "total_resource_capacity": round(total_capacity, 2),
        "resource_consumed": round(total_consumed, 2),
        "remaining_resources": round(total_remaining, 2),
        "total_refills": total_refills,
        "total_firebreaks_built": total_firebreaks,
        "total_travel_distance_m": round(total_distance_m, 1),
        "total_travel_distance_km": round(total_distance_m / 1000.0, 3),
        "unit_utilisation": round(utilisation, 4),
        "runtime_seconds": round(runtime_seconds, 4),
        "unit_breakdown": [
            {
                "id": u.unit_id,
                "status": u.status.value,
                "resource_consumed": round(u.resource_consumed, 2),
                "total_distance_m": round(u.total_distance_m, 1),
                "cells_contained": u.cells_contained,
                "firebreaks_built": u.firebreaks_built,
                "refill_count": u.refill_count,
                "steps_available": u.steps_available,
                "steps_moving": u.steps_moving,
                "steps_operating": u.steps_operating,
                "steps_cooldown": u.steps_cooldown,
                "steps_refilling": u.steps_refilling,
                "steps_unavailable": u.steps_unavailable,
            }
            for u in units
        ],
    }
