# Wildfire Simulation Model

## Cellular Automaton State Space

Each `100 m × 100 m` cell holds one discrete state (`CellState` in `backend/app/simulation/grid.py`):

- `0` — `UNBURNED`: flammable fuel, untouched by fire
- `1` — `BURNING`: actively burning, radiating to neighbours
- `2` — `BURNED`: fuel depleted or burn duration expired (cannot re-ignite)
- `3` — `CONTAINED`: extinguished by a firefighting unit (cannot re-ignite)
- `4` — `NON_FUEL`: river, road, or barrier (cannot ignite or burn)

## Synchronous Spread Rule

At every 10-minute step, `FireEngine.step()` evaluates all currently `BURNING` cells against their 8 neighbours without mutating `grid.state` until all ignition draws complete. This eliminates iteration-order bias.

For each burning cell → unburned neighbour pair:

$$P_{\text{spread}} = \text{clip}\!\left(P_0 \cdot F_{\text{fuel}} \cdot F_{\text{moisture}} \cdot F_{\text{weather}} \cdot F_{\text{wind}} \cdot F_{\text{slope}} \cdot F_{\text{distance}} \cdot F_{\text{intensity}},\; 0,\; 1\right)$$

- **Distance factor:** Orthogonal neighbours = `100 m` (`F_distance = 1.0`); diagonal neighbours = `141.42 m` (`F_distance ≈ 0.707`).
- **Wind direction convention:** `wind_from_deg` is meteorological (direction *from* which wind blows); downwind spread uses `wind_to_deg = (wind_from_deg + 180) % 360`.
- **Combined ignition probability:** An unburned cell threatened by multiple burning neighbours ignites with probability $1 - \prod_i (1 - p_i)$.
- **Depletion:** Burning cells lose `fuel_depletion_per_step` each tick and transition to `BURNED` once `burn_age >= burn_duration_steps` or `fuel_remaining <= min_fuel_to_burn`.
