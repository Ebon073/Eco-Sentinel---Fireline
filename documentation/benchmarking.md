# Benchmarking Results — Unified Config (`monte_carlo_runs = 12`, No Forecast Leak)

Saved primary artifacts:
- `results/metrics/benchmark_heldout_100t.json` & `.csv` (100 paired seeds `5000–5099`, primary reference)
- `results/metrics/benchmark_heldout_50t.json` & `.csv` (50 paired seeds `5000–5049`, preserved reference)
- `results/metrics/sensitivity_robustness_50t.json` (50 paired seeds `7000–7049`, Holm-Bonferroni corrected confirmatory suite)
- `results/metrics/sensitivity_robustness.json` (10 paired seeds `6000–6009`, exploratory suite)

All tables, sweeps, CLI runs, and dashboard playback share a **single** `prediction.monte_carlo_runs: 12` setting in `config/simulation.yaml`, use a **persistence weather forecast** (no future wind leakage), and **dynamically recompute** Monte Carlo `P_burn` and `vulnerability_map` whenever a weather shift, wind surge, or secondary ignition occurs.

---

## 1. Primary 100-Seed Held-Out Benchmark (`normal`, 12 h, seeds `5000–5099`)

| Strategy | Burned Area (km²) | 95% CI (km²) | Growth-Rate Reduction | First Suppression (min) | Assign Time (ms) | Full Containment |
|---|---:|---:|---:|---:|---:|---:|
| `none` | `10.040 ± 1.867` | `[9.669, 10.410]` | `0.00%` | `—` | `0.0` | `0/100` |
| `greedy` (suppress only) | `8.919 ± 2.173` | `[8.488, 9.350]` | `11.16%` | `122.0` | `19.4` | `0/100` |
| `greedy_firebreak` (fair baseline) | `6.760 ± 3.187` | `[6.127, 7.392]` | `32.62%` | `101.3` | `21.7` | `6/100` |
| **`hungarian` (MC + counterfactual)** | **`5.519 ± 3.172`** | **`[4.890, 6.148]`** | **`44.86%`** | **`98.6`** | `4380.0` | **`10/100`** |

### Paired Wilcoxon Signed-Rank Tests (`seeds 5000–5099`, SciPy 1.18.0)

| Comparison | Mean Diff (km²) | 95% CI | Cohen's *d* | W / T / L | p-value |
|---|---:|---:|---:|---:|---:|
| `greedy` vs `none` | `-1.1208` | `[-1.4190, -0.8226]` | `-0.7462` | `81 / 0 / 19` | `< 0.0001` |
| `greedy_firebreak` vs `greedy` | `-2.1592` | `[-2.5973, -1.7211]` | `-0.9781` | `85 / 1 / 14` | `< 0.0001` |
| **`hungarian` vs `greedy_firebreak`** | **`-1.2407`** | **`[-1.7383, -0.7431]`** | **`-0.4948`** | `67 / 2 / 31` | **`0.000005`** |
| **`hungarian` vs `none`** | **`-4.5207`** | **`[-4.9870, -4.0544]`** | **`-1.9234`** | **`98 / 0 / 2`** | **`< 0.0001`** |

---

## 2. Unit-Count Sweep (`10` paired seeds, `normal`, 12 h)

| Units | `greedy` (km²) | `greedy_firebreak` (km²) | `hungarian` (km²) | H vs G+FB | Wilcoxon p |
|---:|---:|---:|---:|---:|---:|
| `2` | `8.67` | `8.27` | `8.44` | `+2.03%` | `0.921875` (not significant) |
| `4` | `8.26` | `6.64` | `5.23` | `-21.17%` | `0.193359` |
| **`8`** | `6.87` | `4.66` | **`1.37`** | **`-70.60%`** | **`0.003906`** |

---

## 3. Multi-Seed Adaptability Scenario Suite (`8` paired seeds `3000–3007`, `4` units, `12 h`)

Saved in `results/metrics/scenario_multiseed_current.json` (served by `GET /benchmarks/scenario-suite`):

| Scenario | `none` (km²) | `greedy_firebreak` (km²) | **`hungarian` (km²)** |
|---|---:|---:|---:|
| `normal` | `9.803 ± 1.674` | `8.134 ± 2.375` | **`5.907 ± 3.364`** |
| `wind_shift` | `12.259 ± 1.139` | `9.334 ± 3.609` | **`6.878 ± 3.346`** |
| `wind_surge` | `10.731 ± 1.265` | `8.372 ± 1.862` | **`7.147 ± 2.644`** |
| `low_humidity` | `17.616 ± 0.989` | `15.890 ± 3.542` | **`13.680 ± 2.175`** |
| `second_ignition` | `14.335 ± 1.532` | `11.758 ± 1.875` | **`11.405 ± 1.991`** |
| `unit_unavailable` | `9.803 ± 1.674` | `8.562 ± 1.188` | **`5.555 ± 3.066`** |

Across all 6 adaptability scenarios averaged over 8 paired seeds, `hungarian` beats both `none` and `greedy_firebreak`.

### Single-Seed Trace (`seed 42`, dynamic MC recomputation, reaction times)

| Scenario | `none` | `random` | `greedy` | `greedy_fb` | `hungarian` | Reaction Time (`hungarian`) |
|---|---:|---:|---:|---:|---:|---:|
| `normal` | `11.17` | `9.45` | `10.37` | `10.11` | **`5.60`** | — |
| `wind_shift` | `12.86` | `11.15` | `11.85` | `11.68` | **`10.04`** | `0 steps (0 min)` |
| `wind_surge` | `9.65` | `9.77` | `11.12` | `5.82` | **`2.90`** | `1 step (10 min)` |
| `low_humidity` | `18.76` | `19.59` | `17.09` | `18.02` | **`16.68`** | — |
| `second_ignition` | `10.04` | `11.99` | `12.47` | **`10.15`** | `14.10` | `2 steps (20 min)` |
| `unit_unavailable` | `11.17` | `12.19` | `9.87` | `9.99` | **`8.72`** | `1 step (10 min)` |

> **Honest reporting note:**
> - With only 2 units, Hungarian shows no advantage over `greedy_firebreak` (`p = 0.922`).
> - On the single-seed `second_ignition` run, `greedy_firebreak` (`10.15 km²`) outperformed `hungarian` (`14.10 km²`).
> - Across all 30 paired trials in `normal`, Hungarian beats both `none` (**30/0/0**, `-35.02%`, `p < 0.0001`) and `greedy_firebreak` (**19/1/10**, `-11.18%`, `p = 0.0282`).
