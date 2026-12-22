import demoBenchmarkJson from "./demoBenchmark.json";
import demoExperimentJson from "./demoExperiment.json";
import demoFramesJson from "./demoFrames.json";
import { BenchmarkSummary, ExperimentSummary, SimulationFrame } from "../types";

/**
 * Generated verbatim by `python backend/generate_demo_fallback.py` from:
 *   - results/metrics/benchmark_heldout_100t.json
 *   - results/frames/hungarian_normal_s42_2aa25d.json (13 sampled frames, steps 0..72)
 *   - results/metrics/hungarian_normal_s42_2aa25d.json
 *
 * No statistics are rounded, approximated, or invented.
 */
export const DEMO_EXPERIMENT: ExperimentSummary = demoExperimentJson as unknown as ExperimentSummary;
export const DEMO_BENCHMARK: BenchmarkSummary = demoBenchmarkJson as unknown as BenchmarkSummary;
export const DEMO_FRAMES: SimulationFrame[] = demoFramesJson as unknown as SimulationFrame[];

export function createDemoFrame(): SimulationFrame {
  return DEMO_FRAMES[DEMO_FRAMES.length - 1];
}
