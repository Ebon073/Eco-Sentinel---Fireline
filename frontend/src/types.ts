export type Strategy =
  | "none"
  | "random"
  | "greedy"
  | "greedy_firebreak"
  | "hungarian";

export type Scenario =
  | "normal"
  | "wind_shift"
  | "wind_surge"
  | "low_humidity"
  | "second_ignition"
  | "unit_unavailable";

export type MapLayer = "fire" | "ignition" | "propagation" | "vulnerability";

export type NavPage =
  | "command"
  | "blackout"
  | "units"
  | "results"
  | "experiments"
  | "system"
  | "about";

export interface UnitSnapshot {
  id: string;
  position: [number, number];
  status: string;
  action_mode?: string;
  target: [number, number] | null;
  path: [number, number][];
  remaining_resource: number;
  capacity: number;
  resource_consumed: number;
  total_distance_m: number;
  cells_contained: number;
  firebreaks_built?: number;
  refill_count?: number;
  cooldown_remaining: number;
  refill_remaining?: number;
}

export interface StepMetrics {
  step: number;
  time_minutes: number;
  burning_cells: number;
  burned_cells: number;
  contained_cells: number;
  unburned_cells: number;
  non_fuel_cells: number;
  burned_area_km2: number;
  contained_area_km2: number;
  active_units: number;
  remaining_resources: number;
  total_capacity: number;
  resource_consumed: number;
  total_travel_distance_m: number;
}

export interface WeatherInfo {
  temperature_c: number;
  humidity_pct: number;
  wind_speed_mps: number;
  wind_from_deg: number;
  wind_to_deg: number;
}

export interface SimulationFrame {
  schema_version: string;
  experiment_id: string;
  step: number;
  time_minutes: number;
  weather: WeatherInfo;
  depots?: [number, number][];
  grid_state: number[][];
  units: UnitSnapshot[];
  metrics: StepMetrics;
}

export interface UnitBreakdown {
  id: string;
  status: string;
  resource_consumed: number;
  total_distance_m: number;
  cells_contained: number;
  firebreaks_built?: number;
  refill_count?: number;
  steps_available: number;
  steps_moving: number;
  steps_operating: number;
  steps_cooldown: number;
  steps_refilling?: number;
  steps_unavailable: number;
}

export interface ExperimentMetrics {
  strategy: Strategy;
  seed: number;
  scenario: Scenario;
  total_steps: number;
  simulated_hours: number;
  final_burned_cells: number;
  final_burning_cells: number;
  final_burned_area_km2: number;
  total_affected_area_km2: number;
  contained_cells: number;
  contained_area_km2: number;
  first_suppression_time_min: number | null;
  containment_time_min: number | null;
  reaction_time_steps?: number | null;
  reaction_time_min?: number | null;
  fully_contained: boolean;
  final_fire_status: string;
  total_resource_capacity: number;
  resource_consumed: number;
  remaining_resources: number;
  total_refills?: number;
  total_firebreaks_built?: number;
  total_travel_distance_m: number;
  total_travel_distance_km: number;
  unit_utilisation: number;
  runtime_seconds: number;
  unit_breakdown?: UnitBreakdown[];
}

export interface ExperimentSummary {
  experiment_id: string;
  strategy: Strategy;
  seed: number;
  scenario: Scenario;
  num_units: number;
  duration_hours: number;
  frame_count: number;
  config_hash: string;
  created_at?: number;
  metrics: ExperimentMetrics;
}

export interface RiskMapData {
  ignition_mode: string;
  ignition_model_name: string;
  ignition_limitations: string;
  ignition_probability: number[][];
  propagation_probability: number[][];
  vulnerability: number[][];
  fuel_type: number[][];
  elevation: number[][];
  provenance: Record<string, string>;
  monte_carlo_runs: number;
  horizon_steps: number;
}

export interface MetricStats {
  mean: number;
  std: number;
  median: number;
  q25?: number;
  q75?: number;
  iqr?: number;
  p95?: number;
  min: number;
  max: number;
  ci95_low?: number;
  ci95_high?: number;
}

export interface PairedComparison {
  metric: string;
  paired_trials: number;
  baseline_mean: number;
  candidate_mean: number;
  mean_difference_cand_minus_base: number;
  ci95_low?: number;
  ci95_high?: number;
  relative_change_pct: number;
  paired_t_statistic: number;
  cohens_d?: number;
  rank_biserial_r?: number | null;
  wilcoxon_p_value: number | null;
  candidate_wins: number;
  ties: number;
  baseline_wins: number;
}

export interface StrategyBenchmarkSummary {
  final_burned_area_km2: MetricStats;
  unprotected_high_risk_area_km2?: MetricStats;
  assignment_compute_time_ms?: MetricStats;
  resource_consumed: MetricStats;
  total_travel_distance_km: MetricStats;
  contained_cells: MetricStats;
  total_refills?: MetricStats;
  total_firebreaks_built?: MetricStats;
  reaction_time_steps?: MetricStats | null;
  unit_utilisation: MetricStats;
  runtime_seconds: MetricStats;
  containment?: {
    contained_count: number;
    not_contained_count: number;
    fully_contained_rate: number;
    mean_min_when_contained: number | null;
  };
  fully_contained_rate?: number;
}

export interface BenchmarkSummary {
  filename: string;
  scenario: string;
  trials: number;
  base_seed: number;
  strategies: string[];
  summaries: Record<string, StrategyBenchmarkSummary>;
  comparisons: Record<string, Record<string, PairedComparison>>;
}

export interface UnitSweepData {
  unit_counts: number[];
  strategies: string[];
  trials: number;
  results: Record<string, Record<string, any>>;
}

export interface ScenarioSuiteRow {
  scenario: string;
  strategy: string;
  burned_area_km2?: number;
  burned_mean?: number;
  burned_std?: number;
  per_seed?: number[];
  contained_cells?: number;
  firebreaks_built?: number;
  refills?: number;
  resource_consumed?: number;
  travel_km?: number;
  reaction_time_steps?: number | null;
  reaction_time_min?: number | null;
  fully_contained?: boolean;
}

export interface ScenarioSuiteData {
  mode?: "multiseed" | "single_seed";
  seeds?: number[];
  seed?: number;
  duration_hours?: number;
  num_units?: number;
  rows: ScenarioSuiteRow[];
}

export interface HealthStatus {
  status: string;
  service: string;
  strategies: string[];
  scenarios: string[];
  latencyMs?: number;
}

export interface CellInspection {
  row: number;
  col: number;
  lat: number;
  lon: number;
  state: number;
  stateLabel: string;
  fuelCode: number | null;
  fuelLabel: string;
  elevationM: number | null;
  ignitionProb: number | null;
  burnProb: number | null;
  vulnerability: number | null;
}
