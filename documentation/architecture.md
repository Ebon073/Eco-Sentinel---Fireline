# System Architecture — Eco Sentinel: The Fireline

## Overview

Eco Sentinel separates data engineering, wildfire simulation, autonomous agents, optimisation, predictive intelligence, benchmarking, API serving, and visualisation into modular packages:

```text
Datasets (raw/processed)
        │
        ▼
backend/app/data/           (inspect, clean, spatial map, 64×64 grid)
        │
        ▼
backend/app/simulation/     (synchronous 8-neighbour Cellular Automaton)
   ├── backend/app/prediction/    (Monte Carlo P_burn, vulnerability, ignition ML)
   ├── backend/app/agents/        (unit state machine, A* movement, suppression)
   └── backend/app/optimisation/  (none, random, greedy, risk-aware Hungarian)
        │
        ▼
backend/app/benchmarking/   (paired-seed trials, metrics, statistical comparisons)
        │
        ▼
results/ (frames, metrics, risk_map, metadata with SHA-256 config hash)
        │
        ▼
backend/app/api/            (FastAPI REST endpoints + Pydantic validation)
        │
        ▼
frontend/                   (React + TypeScript + Tailwind + Canvas + Recharts)
```

## Key Design Decisions

1. **Offline-first core:** The simulation, agent coordination, optimisation, benchmarking, and CLI run completely offline using Python + NumPy + PyYAML.
2. **Versioned frame contract (`schema_version: "1.0.0"`):** The frontend renders saved simulation frames verbatim and never re-simulates fire in JavaScript.
3. **Fair paired-seed RNG:** `np.random.SeedSequence(master_seed).spawn(3)` produces independent streams for fire propagation, agent decisions, and Monte Carlo risk estimation.
4. **Honest provenance & reporting:** Real datasets are pending; synthetic terrain is tagged `synthetic`, and heuristic ignition susceptibility is tagged `heuristic_pending_data`.
