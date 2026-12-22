# Firefighting Agent & Suppression Model

## State Machine

Each unit (`FirefightingUnit` in `backend/app/agents/unit.py`) follows an explicit lifecycle:

`AVAILABLE → ASSIGNED → MOVING → OPERATING → COOLDOWN → AVAILABLE`

Units that deplete their resource capacity or hit a scenario failure event transition to `UNAVAILABLE` and cannot be assigned new targets.

## Movement & Pathfinding

Units navigate the 64 × 64 grid using **8-connected A\*** (`backend/app/agents/movement.py`) with an octile heuristic and terrain-weighted step costs (`move_cost`). Non-fuel barriers are treated as impassable obstacles during transit.

## Suppression Mechanic

Once a unit reaches its assigned burning cell:

1. It consumes up to `resource_per_suppression_step` from `remaining_resource`.
2. Suppression progress increases by:
   $$\Delta s = \frac{\text{suppression\_power} \cdot (\text{used} / \text{resource\_per\_step})}{1 + c_{\text{int}} \cdot \text{intensity}}$$
3. Local fire intensity is attenuated by `0.72×`.
4. When `suppression_progress >= 1.0`, the cell becomes `CONTAINED` and the unit enters `COOLDOWN`.

> **Disclaimer:** This is a simplified operational abstraction for algorithmic comparison, not a complete physical representation of real wildland firefighting tactics.
