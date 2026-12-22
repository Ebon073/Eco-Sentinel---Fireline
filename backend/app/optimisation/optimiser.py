"""Unified strategy optimiser supporting:
- none             : unmitigated reference
- random           : seeded random assignment (suppress only)
- greedy           : nearest-target Euclidean distance (suppress only)
- greedy_firebreak : nearest-target Euclidean distance with 2-cell downwind firebreaks
- hungarian        : risk-aware A* Hungarian assignment with MC burn-probability firebreaks
                     and counterfactual expected-area-saved scoring
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from app.agents.assignment import (
    assign_random_strategy,
    select_candidate_targets,
    select_firebreak_targets,
    select_mc_firebreak_targets,
)
from app.agents.unit import FirefightingUnit
from app.optimisation.cost_function import (
    build_distance_cost_matrix,
    build_risk_aware_cost_matrix,
)
from app.optimisation.greedy import solve_greedy_assignment
from app.optimisation.hungarian import solve_hungarian_assignment
from app.simulation.grid import SimulationGrid
from app.simulation.weather_model import WeatherState

VALID_STRATEGIES = ("none", "random", "greedy", "greedy_firebreak", "hungarian")


class StrategyOptimiser:
    def __init__(self, strategy: str, cfg: Dict[str, Any]):
        strat = strategy.strip().lower()
        if strat not in VALID_STRATEGIES:
            raise ValueError(f"Unknown strategy '{strategy}'. Expected one of {VALID_STRATEGIES}")
        self.strategy = strat
        opt_cfg = cfg.get("optimisation", {})
        self.max_candidate_targets = int(opt_cfg.get("max_candidate_targets", 24))
        self.weights = opt_cfg.get("weights", {})
        self.replan_interval = int(opt_cfg.get("replan_interval", 3))

    def compute_assignments(
        self,
        units: List[FirefightingUnit],
        grid: SimulationGrid,
        agent_rng: np.random.Generator,
        vulnerability_map: Optional[np.ndarray] = None,
        claimed_targets: Optional[set[Tuple[int, int]]] = None,
        weather: Optional[WeatherState] = None,
        burn_prob_map: Optional[np.ndarray] = None,
    ) -> Dict[str, Tuple[Tuple[int, int], str]]:
        """Return mapping unit_id -> (target_cell, action_mode)."""
        if self.strategy == "none" or not units:
            return {}

        eligible_units = [
            u
            for u in units
            if u.remaining_resource > 0.0
            and u.status.value not in {"UNAVAILABLE", "RETURNING_TO_DEPOT", "REFILLING"}
        ]
        if not eligible_units:
            return {}

        if self.strategy == "greedy_firebreak":
            fb_targets: List[Tuple[int, int]] = []
            if weather is not None:
                fb_targets = select_firebreak_targets(
                    grid,
                    weather.wind_to_vector(),
                    max_targets=max(6, self.max_candidate_targets // 2),
                    vulnerability_map=None,
                    already_claimed=claimed_targets,
                )
            direct_targets = select_candidate_targets(
                grid,
                max_targets=self.max_candidate_targets,
                vulnerability_map=None,
                already_claimed=(claimed_targets or set()) | set(fb_targets),
            )
            combined_targets = fb_targets + direct_targets
            if not combined_targets:
                return {}
            fb_set = set(fb_targets)
            cost_mat = build_distance_cost_matrix(eligible_units, combined_targets, grid)
            raw = solve_greedy_assignment(eligible_units, combined_targets, cost_mat)
            return {
                uid: (cell, "firebreak" if cell in fb_set else "suppress")
                for uid, cell in raw.items()
            }

        if self.strategy == "hungarian":
            fb_targets = []
            expected_saved: Dict[Tuple[int, int], float] = {}
            if weather is not None:
                if burn_prob_map is not None:
                    fb_targets, expected_saved = select_mc_firebreak_targets(
                        grid,
                        burn_prob_map,
                        weather.wind_to_vector(),
                        max_targets=max(8, self.max_candidate_targets // 2),
                        vulnerability_map=vulnerability_map,
                        already_claimed=claimed_targets,
                    )
                else:
                    fb_targets = select_firebreak_targets(
                        grid,
                        weather.wind_to_vector(),
                        max_targets=max(6, self.max_candidate_targets // 2),
                        vulnerability_map=vulnerability_map,
                        already_claimed=claimed_targets,
                    )
            direct_targets = select_candidate_targets(
                grid,
                max_targets=self.max_candidate_targets,
                vulnerability_map=vulnerability_map,
                already_claimed=(claimed_targets or set()) | set(fb_targets),
            )
            combined_targets = fb_targets + direct_targets
            if not combined_targets:
                return {}
            fb_set = set(fb_targets)
            cost_mat = build_risk_aware_cost_matrix(
                eligible_units,
                combined_targets,
                grid,
                weights=self.weights,
                vulnerability_map=vulnerability_map,
                use_astar_cost=True,
                expected_saved_map=expected_saved if expected_saved else None,
            )
            raw = solve_hungarian_assignment(eligible_units, combined_targets, cost_mat)
            return {
                uid: (cell, "firebreak" if cell in fb_set else "suppress")
                for uid, cell in raw.items()
            }

        targets = select_candidate_targets(
            grid,
            max_targets=self.max_candidate_targets,
            vulnerability_map=None,
            already_claimed=claimed_targets,
        )
        if not targets:
            return {}

        if self.strategy == "random":
            raw = assign_random_strategy(eligible_units, targets, agent_rng)
            return {uid: (cell, "suppress") for uid, cell in raw.items()}

        if self.strategy == "greedy":
            cost_mat = build_distance_cost_matrix(eligible_units, targets, grid)
            raw = solve_greedy_assignment(eligible_units, targets, cost_mat)
            return {uid: (cell, "suppress") for uid, cell in raw.items()}

        return {}
