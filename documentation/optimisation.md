# Optimisation & Assignment Strategies

Eco Sentinel implements four strategies sharing the same simulation engine, units, and paired fire RNG streams:

1. **`none` (Unmitigated Reference):** Zero units deployed.
2. **`random` (Baseline B):** Seeded random unique assignment of available units to candidate burning targets.
3. **`greedy` (Baseline C):** Iterative nearest-target assignment minimising Euclidean travel distance (metres).
4. **`hungarian` (Advanced Optimiser):** Minimum-cost matching solved via `scipy.optimize.linear_sum_assignment` (with an exact pure-NumPy Kuhn-Munkres fallback when SciPy is unavailable) over a risk-aware cost matrix incorporating:
   - Normalised travel distance
   - Fire intensity penalty
   - Vulnerability threat (`P_burn × consequence`)
   - Ecological and infrastructure consequence priority
   - Unit remaining-resource penalty

The `hungarian` strategy also performs periodic dynamic replanning every `replan_interval` steps (default: `3`) to adapt to wind shifts, secondary ignitions, and unit unavailability.
