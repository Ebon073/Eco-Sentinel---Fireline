import React from "react";
import { BookOpen, Compass, Cpu, Flame, Shield } from "lucide-react";
import { SectionCard } from "../components/UiPrimitives";
import { useApp } from "../context/AppContext";

const GLOSSARY = [
  {
    term: "Burned Area (km²)",
    def: "Total area of burned and currently active fire cells (each 100 m × 100 m cell = 0.01 km²). Lower values indicate stronger containment.",
  },
  {
    term: "Containment & Firebreaks",
    def: "Containment measures cells extinguished directly or cleared ahead of the fire path as 3–5 cell defensive firebreaks perpendicular to wind.",
  },
  {
    term: "Monte Carlo Spread Forecast",
    def: "Runs 12 stochastic fire-spread rollouts using current persistence weather (no future weather leakage) to estimate P(burn) per cell.",
  },
  {
    term: "Paired Seeds",
    def: "Evaluates every strategy against identical terrain, weather, unit starting positions, and random ignition/spread streams so comparisons are fair.",
  },
  {
    term: "Wilcoxon Signed-Rank & Holm-Bonferroni",
    def: "Non-parametric paired statistical test (Wilcoxon) with step-down Holm correction to prevent false positives across multiple test conditions.",
  },
  {
    term: "Cohen's d",
    def: "Standardised effect size measuring practical magnitude of difference (|d| ≥ 0.8 large, ≥ 0.5 medium, ≥ 0.2 small).",
  },
  {
    term: "Brier Score",
    def: "Mean squared error between predicted probabilities and binary outcomes (0 or 1). Range 0 to 1; lower is better.",
  },
  {
    term: "Log Loss (Cross-Entropy)",
    def: "Penalises confident wrong probability predictions heavily. Range 0 to ∞; lower is better.",
  },
  {
    term: "Probability Calibration & ECE",
    def: "How closely predicted probabilities match observed empirical frequencies. Expected Calibration Error (ECE) averages the gap across bins; lower is better.",
  },
  {
    term: "Particle / Ensemble Filter",
    def: "Runs many stochastic wildfire simulations in parallel, re-weighting and resampling them against noisy, delayed sensor packets to estimate hidden fire state with uncertainty.",
  },
  {
    term: "Online Source Trust",
    def: "Dynamic reliability weight per sensor (DRONE_A, DRONE_B, GROUND_A, SAT_A) updated from latency, outliers, peer contradictions, and ensemble divergence without using ground truth.",
  },
  {
    term: "Persistence Baseline",
    def: "Naive reference predictor that repeats the latest visible sensor readings directly and assumes zero future fire spread.",
  },
];

export const AboutGuidePage: React.FC = () => {
  const { setTourOpen } = useApp();

  return (
    <div className="space-y-4">
      <SectionCard
        title="How ECO SENTINEL Works"
        subtitle="Three separated scientific stages: Predict → Assign Units → Simulate & Compare"
        action={
          <button
            type="button"
            onClick={() => setTourOpen(true)}
            className="inline-flex items-center gap-1.5 rounded-md bg-cyan-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-cyan-500"
          >
            <Compass className="h-3.5 w-3.5" /> Start Guided Demo
          </button>
        }
      >
        <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
          <div className="rounded-lg border border-slate-800 bg-[#080d16] p-4">
            <div className="flex items-center gap-2 text-sm font-semibold text-amber-300">
              <Flame className="h-4 w-4" /> 1. Predict Risk &amp; Spread
            </div>
            <p className="mt-1.5 text-xs leading-relaxed text-slate-300">
              Ignition susceptibility (rule-based pending real historical data) is kept strictly separate from Monte Carlo forward spread forecasts.
            </p>
          </div>
          <div className="rounded-lg border border-slate-800 bg-[#080d16] p-4">
            <div className="flex items-center gap-2 text-sm font-semibold text-emerald-300">
              <Shield className="h-4 w-4" /> 2. Assign Firefighting Units
            </div>
            <p className="mt-1.5 text-xs leading-relaxed text-slate-300">
              Optimal Allocation combines A* terrain-weighted travel cost, fire intensity, vulnerability, and counterfactual area saved to route crews and build firebreaks.
            </p>
          </div>
          <div className="rounded-lg border border-slate-800 bg-[#080d16] p-4">
            <div className="flex items-center gap-2 text-sm font-semibold text-cyan-300">
              <Cpu className="h-4 w-4" /> 3. Simulate &amp; Benchmark
            </div>
            <p className="mt-1.5 text-xs leading-relaxed text-slate-300">
              Every strategy is tested across identical paired seeds (100 held-out seeds + 50-seed confirmatory sensitivity) with 95% CIs and Holm-corrected p-values.
            </p>
          </div>
        </div>
      </SectionCard>

      <SectionCard
        title="Glossary of Terms"
        subtitle="Plain-language definitions for operational and statistical metrics"
      >
        <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
          {GLOSSARY.map((g) => (
            <div key={g.term} className="rounded-lg border border-slate-800 bg-[#080d16] p-3.5">
              <div className="flex items-center gap-1.5 text-sm font-semibold text-slate-100">
                <BookOpen className="h-3.5 w-3.5 text-cyan-400" />
                {g.term}
              </div>
              <p className="mt-1 text-xs leading-relaxed text-slate-300">{g.def}</p>
            </div>
          ))}
        </div>
      </SectionCard>
    </div>
  );
};

export default AboutGuidePage;
