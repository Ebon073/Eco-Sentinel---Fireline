import {
  BenchmarkSummary,
  ExperimentSummary,
  HealthStatus,
  RiskMapData,
  Scenario,
  ScenarioSuiteData,
  SimulationFrame,
  Strategy,
  UnitSweepData,
} from "../types";

const RAW_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? "/api";
export const API_BASE = RAW_BASE.replace(/\/$/, "");

const framesCache = new Map<string, SimulationFrame[]>();
const riskCache = new Map<string, RiskMapData>();
const jsonCache = new Map<string, Promise<any>>();

function cachedFetch<T>(key: string, loader: () => Promise<T>): Promise<T> {
  if (!jsonCache.has(key)) {
    jsonCache.set(
      key,
      loader().catch((err) => {
        jsonCache.delete(key);
        throw err;
      })
    );
  }
  return jsonCache.get(key)!;
}

async function fetchJson<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: { "Content-Type": "application/json" },
    ...init,
  });
  if (!res.ok) {
    const text = await res.text().catch(() => "");
    throw new Error(`HTTP ${res.status}${text ? `: ${text}` : ""}`);
  }
  return res.json();
}

export const api = {
  async health(): Promise<HealthStatus> {
    const t0 = performance.now();
    const data = await fetchJson<HealthStatus>("/health");
    return { ...data, latencyMs: Math.round(performance.now() - t0) };
  },
  listExperiments: () =>
    fetchJson<{ experiments: ExperimentSummary[] }>("/experiments"),
  getExperiment: (id: string) =>
    fetchJson<Record<string, any>>(`/experiments/${encodeURIComponent(id)}`),
  createExperiment: (payload: {
    strategy: Strategy;
    seed: number;
    scenario: Scenario;
    num_units: number;
    duration_hours: number;
  }) =>
    fetchJson<{
      experiment_id: string;
      config_hash: string;
      strategy: string;
      seed: number;
      scenario: string;
      frame_count: number;
      metrics: any;
    }>("/experiments", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  async getFrames(experimentId: string, force = false): Promise<SimulationFrame[]> {
    if (!force && framesCache.has(experimentId)) {
      return framesCache.get(experimentId)!;
    }
    const res = await fetchJson<{ experiment_id: string; frames: SimulationFrame[] }>(
      `/experiments/${encodeURIComponent(experimentId)}/frames`
    );
    framesCache.set(experimentId, res.frames);
    return res.frames;
  },
  async getRiskMap(experimentId: string, force = false): Promise<RiskMapData> {
    if (!force && riskCache.has(experimentId)) {
      return riskCache.get(experimentId)!;
    }
    const data = await fetchJson<RiskMapData>(
      `/experiments/${encodeURIComponent(experimentId)}/risk-map`
    );
    riskCache.set(experimentId, data);
    return data;
  },
  listBenchmarks: () =>
    cachedFetch("benchmarks", () => fetchJson<{ benchmarks: BenchmarkSummary[] }>("/benchmarks")),
  getUnitSweep: () => cachedFetch("unitSweep", () => fetchJson<UnitSweepData>("/benchmarks/unit-sweep")),
  getScenarioSuite: () => cachedFetch("scenarioSuite", () => fetchJson<ScenarioSuiteData>("/benchmarks/scenario-suite")),
  getHeldoutBenchmark: () => cachedFetch("heldout", () => fetchJson<BenchmarkSummary>("/benchmarks/heldout")),
  getSensitivityRobustness: () =>
    cachedFetch("sensitivity", () => fetchJson<Record<string, any>>("/benchmarks/sensitivity-robustness")),
  getMlReport: () => cachedFetch("mlReport", () => fetchJson<Record<string, any>>("/ml/report")),
  clearCache() {
    framesCache.clear();
    riskCache.clear();
    jsonCache.clear();
  },
};
