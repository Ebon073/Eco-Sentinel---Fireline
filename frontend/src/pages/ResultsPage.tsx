import React, { useState } from "react";
import { ChevronDown, ChevronUp, Download, Play, Printer, X } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  ResponsiveContainer,
  Scatter,
  ScatterChart,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { PlaybackControls } from "../components/PlaybackControls";
import { EmptyState, InfoTooltip, SectionCard } from "../components/UiPrimitives";
import { useApp } from "../context/AppContext";
import { FireGridCanvas } from "../simulation/FireGridCanvas";
import { Scenario } from "../types";
import { statusBadgeClass, strategyShortLabel } from "../utils/labels";

type TradeoffMetric = "assignMs" | "travelKm" | "utilPct";
type DetailTab = "summary" | "sensitivity" | "robustness" | "stats";

export const ResultsPage: React.FC = () => {
  const {
    benchmark,
    unitSweep,
    sensitivityData,
    riskMap,
    handleLaunchSideBySide,
    running,
    backendError,
    offlineDemoMode,
    compareOpen,
    setCompareOpen,
    compareLeft,
    compareRight,
    compareLabels,
    step,
    setStep,
    isPlaying,
    setIsPlaying,
    speed,
    setSpeed,
    addToast,
  } = useApp();

  const [seed, setSeed] = useState(42);
  const [scenario, setScenario] = useState<Scenario>("normal");
  const [units, setUnits] = useState(4);
  const [tradeoffMetric, setTradeoffMetric] = useState<TradeoffMetric>("assignMs");
  const [showAdvanced, setShowAdvanced] = useState(false);
  const [detailTab, setDetailTab] = useState<DetailTab>("summary");

  const backendDisabled = !!backendError || offlineDemoMode;

  const exportCsv = () => {
    if (!benchmark) return;
    const header =
      "strategy,mean_burned_km2,std_burned_km2,median_burned_km2,iqr_km2,p95_km2,ci95_low,ci95_high,mean_high_risk_km2,mean_resource,mean_travel_km,mean_assign_ms\n";
    const body = benchmark.strategies
      .map((s) => {
        const sm = benchmark.summaries[s];
        const b = sm.final_burned_area_km2;
        return [
          s,
          b.mean,
          b.std,
          b.median,
          b.iqr ?? "",
          b.p95 ?? "",
          b.ci95_low ?? "",
          b.ci95_high ?? "",
          sm.unprotected_high_risk_area_km2?.mean ?? "",
          sm.resource_consumed.mean,
          sm.total_travel_distance_km.mean,
          sm.assignment_compute_time_ms?.mean ?? "",
        ].join(",");
      })
      .join("\n");
    const blob = new Blob([header + body], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `eco_sentinel_${benchmark.scenario}_${benchmark.trials}t.csv`;
    a.click();
    URL.revokeObjectURL(url);
    addToast("success", `Exported ${a.download}`);
  };

  if (!benchmark) {
    return (
      <EmptyState
        title="No Benchmark Data Available"
        description="Run the held-out multi-seed benchmark to generate paired strategy comparisons, confidence intervals, and statistical tests."
        command="python backend/run_heldout_benchmark.py --trials 100 --base-seed 5000"
      />
    );
  }

  const bestBurned = Math.min(
    ...benchmark.strategies.map((s) => benchmark.summaries[s]?.final_burned_area_km2?.mean ?? Infinity)
  );
  const hVsGf = benchmark.comparisons?.hungarian_vs_greedy_firebreak?.burned_area;
  const hVsNone = benchmark.comparisons?.hungarian_vs_none?.burned_area;

  const barData = benchmark.strategies.map((s) => ({
    id: s,
    strategy: strategyShortLabel(s),
    meanBurned: benchmark.summaries[s]?.final_burned_area_km2?.mean ?? 0,
    isBest: (benchmark.summaries[s]?.final_burned_area_km2?.mean ?? Infinity) === bestBurned,
  }));

  const scatterData = benchmark.strategies.map((s) => ({
    name: strategyShortLabel(s),
    burned: benchmark.summaries[s]?.final_burned_area_km2?.mean ?? 0,
    assignMs: benchmark.summaries[s]?.assignment_compute_time_ms?.mean ?? 0,
    travelKm: benchmark.summaries[s]?.total_travel_distance_km?.mean ?? 0,
    utilPct: Number(((benchmark.summaries[s]?.unit_utilisation?.mean ?? 0) * 100).toFixed(1)),
  }));

  const sweepChart = unitSweep
    ? unitSweep.unit_counts.map((nu) => {
        const b = unitSweep.results[String(nu)] ?? {};
        return {
          units: `${nu} units`,
          greedy: b.greedy?.burned_area_km2?.mean ?? 0,
          greedy_firebreak: b.greedy_firebreak?.burned_area_km2?.mean ?? 0,
          hungarian: b.hungarian?.burned_area_km2?.mean ?? 0,
        };
      })
    : [];

  const leftFrame = compareLeft[Math.min(step, Math.max(0, compareLeft.length - 1))] ?? null;
  const rightFrame = compareRight[Math.min(step, Math.max(0, compareRight.length - 1))] ?? null;
  const liveDiff =
    leftFrame && rightFrame
      ? rightFrame.metrics.burned_area_km2 - leftFrame.metrics.burned_area_km2
      : null;

  return (
    <div className="space-y-4">
      {/* 1. Plain-Language Verdict & Key Findings */}
      <SectionCard
        title="Key Findings & Verdict"
        subtitle={`Evaluated across ${benchmark.trials} identical paired seeds (${benchmark.base_seed}–${
          benchmark.base_seed + benchmark.trials - 1
        })`}
        action={
          <div className="flex gap-2">
            <button
              type="button"
              onClick={exportCsv}
              className="inline-flex items-center gap-1.5 rounded-md border border-emerald-500/40 bg-emerald-950/40 px-3 py-1.5 text-xs font-medium text-emerald-300 hover:bg-emerald-900/50"
            >
              <Download className="h-3.5 w-3.5" /> Export CSV
            </button>
            <button
              type="button"
              onClick={() => window.print()}
              className="inline-flex items-center gap-1.5 rounded-md border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs font-medium text-slate-200 hover:bg-slate-800"
            >
              <Printer className="h-3.5 w-3.5" /> Print / PDF
            </button>
          </div>
        }
      >
        <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
          <div className="rounded-lg border border-emerald-500/30 bg-emerald-950/20 p-4 md:col-span-2">
            <div className="text-xs font-semibold text-emerald-300">Plain-Language Verdict</div>
            <p className="mt-1 text-sm leading-relaxed text-slate-100">
              {hVsGf
                ? hVsGf.wilcoxon_p_value !== null && hVsGf.wilcoxon_p_value < 0.05
                  ? `Under the "${benchmark.scenario}" scenario (${benchmark.trials} paired seeds, standard 4-unit fleet), Optimal Allocation burned ${Math.abs(hVsGf.relative_change_pct).toFixed(1)}% ${
                      hVsGf.mean_difference_cand_minus_base < 0 ? "less" : "more"
                    } area than Standard + Firebreaks (${hVsGf.candidate_mean.toFixed(2)} vs ${hVsGf.baseline_mean.toFixed(2)} km², p = ${hVsGf.wilcoxon_p_value.toFixed(6)}).`
                  : `Under the "${benchmark.scenario}" scenario (${benchmark.trials} paired seeds), no statistically significant difference was found between Optimal Allocation and Standard + Firebreaks (${hVsGf.candidate_mean.toFixed(2)} vs ${hVsGf.baseline_mean.toFixed(2)} km², p = ${hVsGf.wilcoxon_p_value?.toFixed(6) ?? "N/A"}).`
                : `Lowest mean burned area in the "${benchmark.scenario}" report: ${bestBurned.toFixed(2)} km² across ${benchmark.trials} paired trials.`}
              {hVsNone &&
                ` Compared with no intervention, Optimal Allocation changed burned area by ${hVsNone.relative_change_pct.toFixed(1)}%.`}
            </p>
            <p className="mt-2 text-xs text-slate-300">
              Scope &amp; Trade-off: This verdict applies to the <strong className="text-slate-100">{benchmark.scenario}</strong> scenario only.
              Confirmatory 50-seed stress tests show <strong className="text-amber-300">no significant advantage</strong> with 2 units or simultaneous ignitions.
              Optimal Allocation assignment time is{" "}
              {benchmark.summaries.hungarian?.assignment_compute_time_ms?.mean !== undefined
                ? `${benchmark.summaries.hungarian.assignment_compute_time_ms.mean.toFixed(0)} ms`
                : "N/A"}{" "}
              per run (due to Monte Carlo spread rollouts), compared with{" "}
              {benchmark.summaries.greedy_firebreak?.assignment_compute_time_ms?.mean !== undefined
                ? `${benchmark.summaries.greedy_firebreak.assignment_compute_time_ms.mean.toFixed(0)} ms`
                : "N/A"}{" "}
              for Standard + Firebreaks.
            </p>
          </div>
          <div className="rounded-lg border border-slate-800 bg-[#080d16] p-4 text-xs text-slate-300">
            <div className="font-semibold text-slate-100">Scientific Caveats</div>
            <ul className="mt-1.5 list-disc space-y-1 pl-4 text-slate-400">
              <li>Evaluated on synthetic 6.4 × 6.4 km terrain.</li>
              <li>2-unit scarcity or simultaneous ignitions show no statistically significant difference vs Greedy+FB.</li>
              <li>Statistical significance (p &lt; 0.05) does not imply universal superiority under compute limits.</li>
            </ul>
          </div>
        </div>
      </SectionCard>

      {/* 2. Live Side-by-Side Comparison (Put near the top of Results) */}
      <SectionCard
        title="Live Side-by-Side Comparison"
        subtitle="Runs Standard + Firebreaks vs Optimal Allocation on the exact same random seed and weather stream."
        action={
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <label className="flex items-center gap-1 text-slate-300">
              <span>Seed</span>
              <input
                type="number"
                value={seed}
                onChange={(e) => setSeed(Number(e.target.value))}
                className="w-20 rounded border border-slate-700 bg-slate-900 px-2 py-1 font-mono text-slate-100"
              />
            </label>
            <select
              value={scenario}
              onChange={(e) => setScenario(e.target.value as Scenario)}
              className="rounded border border-slate-700 bg-slate-900 px-2 py-1 text-slate-100"
            >
              <option value="normal">Normal</option>
              <option value="wind_shift">Wind Shift</option>
              <option value="wind_surge">Wind Surge</option>
              <option value="low_humidity">Low Humidity</option>
              <option value="second_ignition">Second Ignition</option>
              <option value="unit_unavailable">Unit Outage</option>
            </select>
            <label className="flex items-center gap-1 text-slate-300">
              <span>Units</span>
              <input
                type="number"
                min={1}
                max={12}
                value={units}
                onChange={(e) => setUnits(Number(e.target.value))}
                className="w-16 rounded border border-slate-700 bg-slate-900 px-2 py-1 font-mono text-slate-100"
              />
            </label>
            <button
              type="button"
              disabled={running || backendDisabled}
              title={backendDisabled ? "Backend offline — live comparison requires active API" : undefined}
              onClick={() => handleLaunchSideBySide(seed, scenario, units, 12)}
              className="inline-flex items-center gap-1.5 rounded-md bg-sky-600 px-3 py-1.5 font-semibold text-white hover:bg-sky-500 disabled:cursor-not-allowed disabled:opacity-50"
            >
              <Play className="h-3.5 w-3.5" />
              {running ? "Running..." : backendDisabled ? "Backend Offline" : "Compare Live"}
            </button>
            {compareOpen && (
              <button
                type="button"
                onClick={() => setCompareOpen(false)}
                className="inline-flex items-center gap-1 rounded-md border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-slate-200 hover:bg-slate-800"
              >
                <X className="h-3.5 w-3.5" /> Close
              </button>
            )}
          </div>
        }
      >
        {compareOpen ? (
          <div className="space-y-4">
            {liveDiff !== null && (
              <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-700 bg-[#080d16] px-4 py-2.5 text-xs">
                <span className="font-medium text-slate-200">
                  Running Difference (Optimal − Standard+FB):
                </span>
                <span
                  className={`font-mono text-sm font-bold ${
                    liveDiff <= 0 ? "text-emerald-400" : "text-orange-400"
                  }`}
                >
                  {liveDiff > 0 ? "+" : ""}
                  {liveDiff.toFixed(2)} km²
                </span>
              </div>
            )}
            <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
              <div className="rounded-lg border border-slate-800 bg-[#080d16] p-3">
                <FireGridCanvas frame={leftFrame} riskMap={riskMap} layer="fire" sizePx={380} title={compareLabels[0]} />
                {leftFrame && (
                  <div className="mt-2 text-center font-mono text-xs text-slate-300">
                    Burned: {leftFrame.metrics.burned_area_km2.toFixed(2)} km² · Contained:{" "}
                    {leftFrame.metrics.contained_cells}
                  </div>
                )}
              </div>
              <div className="rounded-lg border border-slate-800 bg-[#080d16] p-3">
                <FireGridCanvas frame={rightFrame} riskMap={riskMap} layer="fire" sizePx={380} title={compareLabels[1]} />
                {rightFrame && (
                  <div className="mt-2 text-center font-mono text-xs text-slate-300">
                    Burned: {rightFrame.metrics.burned_area_km2.toFixed(2)} km² · Contained:{" "}
                    {rightFrame.metrics.contained_cells}
                  </div>
                )}
              </div>
            </div>
            <PlaybackControls
              step={step}
              maxStep={Math.max(0, Math.max(compareLeft.length, compareRight.length) - 1)}
              isPlaying={isPlaying}
              speed={speed}
              onTogglePlay={() => setIsPlaying((p) => !p)}
              onRestart={() => { setIsPlaying(false); setStep(0); }}
              onStepBack={() => { setIsPlaying(false); setStep((s) => Math.max(0, s - 1)); }}
              onStepForward={() => { setIsPlaying(false); setStep((s) => Math.min(Math.max(compareLeft.length, compareRight.length) - 1, s + 1)); }}
              onSeek={(s) => { setIsPlaying(false); setStep(s); }}
              onSpeedChange={setSpeed}
            />
          </div>
        ) : (
          <p className="text-xs text-slate-400">
            Click <strong>Compare Live</strong> above to watch Standard + Firebreaks and Optimal Allocation run side-by-side on identical fire physics.
          </p>
        )}
      </SectionCard>

      {/* 3. Unified Strategy Burned Area Bar Chart + Single Trade-Off Selector Chart */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <SectionCard
          title="Mean Burned Area by Strategy (km²)"
          subtitle="Lower is better · Best strategy highlighted in green"
        >
          <div className="h-64 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={barData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#182233" />
                <XAxis dataKey="strategy" stroke="#94a3b8" fontSize={12} />
                <YAxis stroke="#94a3b8" fontSize={12} unit=" km²" />
                <Tooltip contentStyle={{ backgroundColor: "#0b111c", borderColor: "#1e293b", fontSize: 12 }} />
                <Bar dataKey="meanBurned" name="Mean Burned Area (km²)" radius={[4, 4, 0, 0]}>
                  {barData.map((entry) => (
                    <Cell key={entry.id} fill={entry.isBest ? "#10b981" : "#38bdf8"} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </SectionCard>

        <SectionCard
          title="Optimization Trade-Off"
          subtitle="Compare containment outcome against compute time, travel, or utilisation"
          action={
            <select
              value={tradeoffMetric}
              onChange={(e) => setTradeoffMetric(e.target.value as TradeoffMetric)}
              aria-label="Select trade-off X-axis metric"
              className="rounded-md border border-slate-700 bg-slate-900 px-2.5 py-1 text-xs text-slate-100"
            >
              <option value="assignMs">Assignment Time (ms)</option>
              <option value="travelKm">Travel Distance (km)</option>
              <option value="utilPct">Unit Utilisation (%)</option>
            </select>
          }
        >
          <div className="h-64 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <ScatterChart>
                <CartesianGrid strokeDasharray="3 3" stroke="#182233" />
                <XAxis
                  type="number"
                  dataKey={tradeoffMetric}
                  name={
                    tradeoffMetric === "assignMs"
                      ? "Assignment Time"
                      : tradeoffMetric === "travelKm"
                      ? "Travel Distance"
                      : "Unit Utilisation"
                  }
                  unit={tradeoffMetric === "assignMs" ? " ms" : tradeoffMetric === "travelKm" ? " km" : "%"}
                  stroke="#94a3b8"
                  fontSize={12}
                />
                <YAxis type="number" dataKey="burned" name="Burned Area" unit=" km²" stroke="#94a3b8" fontSize={12} />
                <Tooltip cursor={{ strokeDasharray: "3 3" }} contentStyle={{ backgroundColor: "#0b111c", borderColor: "#1e293b", fontSize: 12 }} />
                <Scatter name="Strategies" data={scatterData} fill="#f97316" />
              </ScatterChart>
            </ResponsiveContainer>
          </div>
        </SectionCard>
      </div>

      {/* 4. Collapsible Advanced Statistical & Stress-Test Details */}
      <SectionCard
        title="Detailed Statistics, Sensitivity & Robustness"
        subtitle="Full distribution tables, exploratory vs confirmatory suites, and Holm-corrected p-values"
        action={
          <button
            type="button"
            onClick={() => setShowAdvanced((v) => !v)}
            className="inline-flex items-center gap-1.5 rounded-md border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs text-slate-200 hover:bg-slate-800"
          >
            {showAdvanced ? <ChevronUp className="h-4 w-4" /> : <ChevronDown className="h-4 w-4" />}
            {showAdvanced ? "Hide Detailed Tables" : "Show Detailed Tables"}
          </button>
        }
      >
        {!showAdvanced ? (
          <p className="text-xs text-slate-400">
            Expand to inspect IQR, 95th-percentile worst-case, unit-count scaling, 10-seed exploratory vs 50-seed confirmatory sensitivity, and Holm-Bonferroni adjusted p-values.
          </p>
        ) : (
          <div className="space-y-4">
            <div className="flex flex-wrap gap-2 border-b border-slate-800 pb-3">
              {(
                [
                  ["summary", "Benchmark Summary"],
                  ["sensitivity", "Sensitivity & Robustness"],
                  ["stats", "Statistical Tests"],
                  ["robustness", "Unit-Count Scaling"],
                ] as [DetailTab, string][]
              ).map(([id, label]) => (
                <button
                  type="button"
                  key={id}
                  onClick={() => setDetailTab(id)}
                  className={`rounded-md border px-3 py-1.5 text-xs font-medium transition ${
                    detailTab === id
                      ? "border-cyan-500/60 bg-cyan-950/40 text-cyan-200"
                      : "border-slate-700 bg-slate-900 text-slate-300 hover:bg-slate-800"
                  }`}
                >
                  {label}
                </button>
              ))}
            </div>

            {detailTab === "summary" && (
              <div className="overflow-x-auto">
                <table className="w-full text-left font-mono text-xs">
                  <thead className="border-b border-slate-800 text-slate-400">
                    <tr>
                      <th className="py-2 pr-3">Strategy</th>
                      <th className="py-2 pr-3">Mean ± Std (km²)</th>
                      <th className="py-2 pr-3">Median (IQR)</th>
                      <th className="py-2 pr-3">95% CI</th>
                      <th className="py-2 pr-3">p95 / Max</th>
                      <th className="py-2 pr-3">Assign (ms)</th>
                      <th className="py-2">Contained</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/60">
                    {benchmark.strategies.map((s) => {
                      const sm = benchmark.summaries[s];
                      const b = sm.final_burned_area_km2;
                      const c = sm.containment;
                      return (
                        <tr key={s}>
                          <td className="py-2 pr-3 font-sans font-semibold text-slate-100">{strategyShortLabel(s)}</td>
                          <td className="py-2 pr-3 text-orange-300">{b.mean.toFixed(3)} ± {b.std.toFixed(2)}</td>
                          <td className="py-2 pr-3 text-slate-200">{b.median.toFixed(2)} ({(b.iqr ?? 0).toFixed(2)})</td>
                          <td className="py-2 pr-3 text-sky-300">[{b.ci95_low?.toFixed(2) ?? "—"}, {b.ci95_high?.toFixed(2) ?? "—"}]</td>
                          <td className="py-2 pr-3 text-amber-300">{b.p95?.toFixed(2) ?? "—"} / {b.max.toFixed(2)}</td>
                          <td className="py-2 pr-3 text-slate-300">{sm.assignment_compute_time_ms?.mean.toFixed(1) ?? "—"}</td>
                          <td className="py-2 text-emerald-300">{c ? `${c.contained_count}/${c.contained_count + c.not_contained_count}` : "—"}</td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}

            {detailTab === "stats" && (
              <div className="overflow-x-auto">
                <table className="w-full text-left font-mono text-xs">
                  <thead className="border-b border-slate-800 text-slate-400">
                    <tr>
                      <th className="py-2 pr-3">Comparison</th>
                      <th className="py-2 pr-3">Metric</th>
                      <th className="py-2 pr-3">Mean Diff (95% CI)</th>
                      <th className="py-2 pr-3">
                        Cohen&apos;s d <InfoTooltip text="Standardised effect size: |d| >= 0.8 large, >= 0.5 medium, >= 0.2 small." />
                      </th>
                      <th className="py-2 pr-3">W / T / L</th>
                      <th className="py-2">
                        Wilcoxon p <InfoTooltip text="Non-parametric paired significance test; p < 0.05 indicates consistent difference." />
                      </th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/60">
                    {Object.entries(benchmark.comparisons).flatMap(([pair, metrics]) =>
                      Object.entries(metrics).map(([mKey, c]) => (
                        <tr key={`${pair}-${mKey}`}>
                          <td className="py-2 pr-3 text-slate-200">{pair}</td>
                          <td className="py-2 pr-3 text-slate-400">{mKey}</td>
                          <td className={`py-2 pr-3 ${c.mean_difference_cand_minus_base < 0 ? "text-emerald-400" : "text-amber-300"}`}>
                            {c.mean_difference_cand_minus_base > 0 ? "+" : ""}{c.mean_difference_cand_minus_base.toFixed(3)} [{c.ci95_low?.toFixed(2)}, {c.ci95_high?.toFixed(2)}]
                          </td>
                          <td className="py-2 pr-3 text-slate-200">{c.cohens_d?.toFixed(3) ?? "—"}</td>
                          <td className="py-2 pr-3 text-slate-300">{c.candidate_wins}/{c.ties}/{c.baseline_wins}</td>
                          <td className={`py-2 ${c.wilcoxon_p_value !== null && c.wilcoxon_p_value < 0.05 ? "font-bold text-emerald-400" : "text-slate-400"}`}>
                            {c.wilcoxon_p_value !== null ? c.wilcoxon_p_value.toFixed(6) : "N/A"}
                          </td>
                        </tr>
                      ))
                    )}
                  </tbody>
                </table>
              </div>
            )}

            {detailTab === "sensitivity" && sensitivityData && (
              <div className="space-y-3 overflow-x-auto">
                <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                  <span className="text-slate-300">
                    Phase:{" "}
                    <span className={`rounded border px-2 py-0.5 font-mono ${statusBadgeClass(String(sensitivityData.study_phase ?? "").startsWith("confirmatory") ? "Operational" : "Limited Data")}`}>
                      {String(sensitivityData.study_phase ?? "").startsWith("confirmatory")
                        ? `Confirmatory (${sensitivityData.trials_per_condition} seeds)`
                        : `Exploratory (${sensitivityData.trials_per_condition ?? 10} seeds)`}
                    </span>
                  </span>
                  <span className="text-slate-400">
                    Holm-Bonferroni adjusted p-values control false positives across multiple conditions.
                  </span>
                </div>
                <table className="w-full text-left font-mono text-xs">
                  <thead className="border-b border-slate-800 text-slate-400">
                    <tr>
                      <th className="py-2 pr-3">Condition</th>
                      <th className="py-2 pr-3">Standard+FB</th>
                      <th className="py-2 pr-3">Optimal</th>
                      <th className="py-2 pr-3">Diff (95% CI)</th>
                      <th className="py-2 pr-3">Raw p</th>
                      <th className="py-2">Holm-adj p</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/60">
                    {[
                      ...(sensitivityData.sensitivity?.fuel_moisture ?? []).map((r: any) => ({ group: "Moisture", ...r })),
                      ...(sensitivityData.sensitivity?.resource_availability ?? []).map((r: any) => ({ group: "Units", ...r })),
                      ...(sensitivityData.sensitivity?.weather_regime ?? []).map((r: any) => ({ group: "Weather", ...r })),
                      ...(sensitivityData.robustness ?? []).map((r: any) => ({ group: "Robustness", ...r })),
                    ].map((row: any, idx: number) => {
                      const comp = row.hungarian_vs_greedy_firebreak;
                      return (
                        <tr key={idx}>
                          <td className="py-1.5 pr-3 font-sans text-slate-200">[{row.group}] {row.condition}</td>
                          <td className="py-1.5 pr-3 text-sky-300">{row.summaries?.greedy_firebreak?.final_burned_area_km2?.mean?.toFixed(2)} km²</td>
                          <td className="py-1.5 pr-3 text-emerald-300">{row.summaries?.hungarian?.final_burned_area_km2?.mean?.toFixed(2)} km²</td>
                          <td className="py-1.5 pr-3 text-slate-200">{comp?.mean_difference_cand_minus_base?.toFixed(3)} [{comp?.ci95_low?.toFixed(2)}, {comp?.ci95_high?.toFixed(2)}]</td>
                          <td className="py-1.5 pr-3 text-slate-400">{comp?.wilcoxon_p_value?.toFixed(4) ?? "—"}</td>
                          <td className={`py-1.5 ${comp?.holm_adjusted_p_value != null && comp.holm_adjusted_p_value < 0.05 ? "font-bold text-emerald-400" : "text-slate-300"}`}>
                            {comp?.holm_adjusted_p_value?.toFixed(4) ?? "—"}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}

            {detailTab === "robustness" && sweepChart.length > 0 && (
              <div className="h-60 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={sweepChart}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#182233" />
                    <XAxis dataKey="units" stroke="#94a3b8" fontSize={12} />
                    <YAxis stroke="#94a3b8" fontSize={12} unit=" km²" />
                    <Tooltip contentStyle={{ backgroundColor: "#0b111c", borderColor: "#1e293b", fontSize: 12 }} />
                    <Legend wrapperStyle={{ fontSize: 12 }} />
                    <Bar dataKey="greedy" name="Fast Response" fill="#64748b" radius={[3, 3, 0, 0]} />
                    <Bar dataKey="greedy_firebreak" name="Standard + Firebreaks" fill="#38bdf8" radius={[3, 3, 0, 0]} />
                    <Bar dataKey="hungarian" name="Optimal Allocation" fill="#10b981" radius={[3, 3, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            )}
          </div>
        )}
      </SectionCard>
    </div>
  );
};

export default ResultsPage;
