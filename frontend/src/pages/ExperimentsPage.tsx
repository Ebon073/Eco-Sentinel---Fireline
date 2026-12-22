import React, { useState } from "react";
import { FlaskConical, Play } from "lucide-react";
import { EmptyState, SectionCard } from "../components/UiPrimitives";
import { useApp } from "../context/AppContext";
import { Scenario, Strategy } from "../types";
import { strategyShortLabel } from "../utils/labels";

const SCENARIO_CARDS: { id: Scenario; title: string; detail: string }[] = [
  { id: "normal", title: "Normal Weather", detail: "Steady baseline weather across the 12-hour horizon." },
  { id: "wind_shift", title: "Wind Shift (90°)", detail: "Wind rotates 90° after 2 hours, testing re-planning speed." },
  { id: "wind_surge", title: "Strong Wind Surge", detail: "Sustained high wind accelerating downwind fire spread." },
  { id: "low_humidity", title: "Severe Dry Conditions", detail: "40°C temperature and 12% humidity increasing flammability." },
  { id: "second_ignition", title: "Second Fire Ignition", detail: "A second fire breaks out near the northeast urban interface." },
  { id: "unit_unavailable", title: "Unit Out of Service", detail: "One firefighting unit goes offline early in the response." },
];

export const ExperimentsPage: React.FC = () => {
  const {
    experiments,
    selectedExpId,
    setSelectedExpId,
    scenarioSuite,
    handleRunNew,
    running,
    runProgressPct,
    backendError,
    offlineDemoMode,
    navigate,
  } = useApp();

  const [strategy, setStrategy] = useState<Strategy>("hungarian");
  const [scenario, setScenario] = useState<Scenario>("normal");
  const [seed, setSeed] = useState(42);
  const [numUnits, setNumUnits] = useState(4);
  const [durationHours, setDurationHours] = useState(12);

  const backendDisabled = !!backendError || offlineDemoMode;

  return (
    <div className="space-y-4">
      {/* 1. Scenario Stress-Test Laboratory */}
      <SectionCard
        title="Scenario Stress-Test Laboratory"
        subtitle={
          scenarioSuite?.mode === "multiseed"
            ? `Showing averages across ${scenarioSuite.seeds?.length ?? 8} paired trials`
            : "Test Optimal Allocation under dynamic weather shifts, secondary ignitions, and unit outages"
        }
      >
        <div className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-3">
          {SCENARIO_CARDS.map((sc) => {
            const rows = scenarioSuite?.rows.filter((r) => r.scenario === sc.id) ?? [];
            const hRow = rows.find((r) => r.strategy === "hungarian");
            const nRow = rows.find((r) => r.strategy === "none");
            return (
              <div key={sc.id} className="flex flex-col justify-between rounded-lg border border-slate-800 bg-[#080d16] p-4">
                <div>
                  <div className="flex items-center gap-2 text-sm font-semibold text-slate-100">
                    <FlaskConical className="h-4 w-4 text-cyan-400" />
                    {sc.title}
                  </div>
                  <p className="mt-1 text-xs leading-relaxed text-slate-400">{sc.detail}</p>
                  {hRow && nRow && (
                    <div className="mt-3 flex justify-between rounded border border-slate-800 bg-[#0b121e] px-3 py-1.5 font-mono text-xs">
                      <span className="text-slate-400">
                        Unmitigated: {(nRow.burned_mean ?? nRow.burned_area_km2 ?? 0).toFixed(2)} km²
                      </span>
                      <span className="text-emerald-400">
                        Optimal: {(hRow.burned_mean ?? hRow.burned_area_km2 ?? 0).toFixed(2)} km²
                      </span>
                    </div>
                  )}
                </div>
                <button
                  type="button"
                  disabled={running || backendDisabled}
                  title={backendDisabled ? "Backend offline" : undefined}
                  onClick={() =>
                    handleRunNew({ strategy: "hungarian", seed: 42, scenario: sc.id, num_units: 4, duration_hours: 12 })
                  }
                  className="mt-3 w-full rounded-md border border-emerald-500/40 bg-emerald-950/35 py-2 text-xs font-medium text-emerald-300 transition hover:bg-emerald-900/50 disabled:cursor-not-allowed disabled:opacity-50"
                >
                  {running ? "Running..." : backendDisabled ? "Backend Offline" : "Run Scenario"}
                </button>
              </div>
            );
          })}
        </div>
      </SectionCard>

      {/* 2. Launch Custom Experiment */}
      <SectionCard title="Custom Experiment Runner" subtitle="Configure strategy, weather scenario, seed, fleet size, and duration">
        <div className="grid grid-cols-2 gap-3 text-xs md:grid-cols-6">
          <label className="block">
            <span className="mb-1 block text-slate-300">Strategy</span>
            <select
              value={strategy}
              onChange={(e) => setStrategy(e.target.value as Strategy)}
              className="w-full rounded-md border border-slate-700 bg-slate-900 px-2.5 py-2 text-slate-100"
            >
              <option value="hungarian">Optimal Allocation</option>
              <option value="greedy_firebreak">Standard + Firebreaks</option>
              <option value="greedy">Fast Response</option>
              <option value="random">Unplanned Baseline</option>
              <option value="none">Unmitigated</option>
            </select>
          </label>
          <label className="block">
            <span className="mb-1 block text-slate-300">Scenario</span>
            <select
              value={scenario}
              onChange={(e) => setScenario(e.target.value as Scenario)}
              className="w-full rounded-md border border-slate-700 bg-slate-900 px-2.5 py-2 text-slate-100"
            >
              <option value="normal">Normal</option>
              <option value="wind_shift">Wind Shift</option>
              <option value="wind_surge">Wind Surge</option>
              <option value="low_humidity">Low Humidity</option>
              <option value="second_ignition">Second Ignition</option>
              <option value="unit_unavailable">Unit Outage</option>
            </select>
          </label>
          <label className="block">
            <span className="mb-1 block text-slate-300">Seed</span>
            <input
              type="number"
              value={seed}
              onChange={(e) => setSeed(Number(e.target.value))}
              className="w-full rounded-md border border-slate-700 bg-slate-900 px-2.5 py-2 font-mono text-slate-100"
            />
          </label>
          <label className="block">
            <span className="mb-1 block text-slate-300">Units (0–12)</span>
            <input
              type="number"
              min={0}
              max={12}
              value={numUnits}
              onChange={(e) => setNumUnits(Number(e.target.value))}
              className="w-full rounded-md border border-slate-700 bg-slate-900 px-2.5 py-2 font-mono text-slate-100"
            />
          </label>
          <label className="block">
            <span className="mb-1 block text-slate-300">Duration (1–24h)</span>
            <input
              type="number"
              min={1}
              max={24}
              value={durationHours}
              onChange={(e) => setDurationHours(Number(e.target.value))}
              className="w-full rounded-md border border-slate-700 bg-slate-900 px-2.5 py-2 font-mono text-slate-100"
            />
          </label>
          <div className="flex items-end">
            <button
              type="button"
              disabled={running || backendDisabled}
              title={backendDisabled ? "Backend offline" : undefined}
              onClick={() => handleRunNew({ strategy, seed, scenario, num_units: numUnits, duration_hours: durationHours })}
              className="flex w-full items-center justify-center gap-1.5 rounded-md bg-orange-600 px-3 py-2 font-semibold text-white transition hover:bg-orange-500 disabled:cursor-not-allowed disabled:opacity-50"
            >
              <Play className="h-3.5 w-3.5" />
              {running ? `${runProgressPct}%` : backendDisabled ? "Offline" : "Execute"}
            </button>
          </div>
        </div>
      </SectionCard>

      {/* 3. Saved Experiment Registry (Cards on mobile, table on desktop) */}
      <SectionCard title={`Saved Experiment Registry (${experiments.length})`} subtitle="Click Inspect to load any run into the Command map">
        {experiments.length === 0 ? (
          <EmptyState title="No Saved Experiments" description="Run a scenario above to store and inspect simulation history." />
        ) : (
          <>
            <div className="grid grid-cols-1 gap-3 md:hidden">
              {experiments.map((exp) => (
                <div
                  key={exp.experiment_id}
                  className={`rounded-lg border p-3 text-xs ${
                    exp.experiment_id === selectedExpId ? "border-emerald-500/60 bg-emerald-950/20" : "border-slate-800 bg-[#080d16]"
                  }`}
                >
                  <div className="flex items-center justify-between font-semibold text-slate-100">
                    <span>{strategyShortLabel(exp.strategy)}</span>
                    <span className="font-mono text-orange-300">{exp.metrics?.final_burned_area_km2?.toFixed(2) ?? "N/A"} km²</span>
                  </div>
                  <div className="mt-1 font-mono text-xs text-slate-400">
                    {exp.scenario} · seed {exp.seed} · {exp.duration_hours}h
                  </div>
                  <button
                    type="button"
                    onClick={() => {
                      setSelectedExpId(exp.experiment_id);
                      navigate("command");
                    }}
                    className="mt-2 w-full rounded border border-slate-700 bg-slate-900 py-1.5 text-xs text-slate-200 hover:border-emerald-500"
                  >
                    Inspect in Command
                  </button>
                </div>
              ))}
            </div>

            <div className="hidden overflow-x-auto md:block">
              <table className="w-full text-left font-mono text-xs">
                <thead className="border-b border-slate-800 text-slate-400">
                  <tr>
                    <th className="py-2 pr-3">Experiment ID</th>
                    <th className="py-2 pr-3">Strategy</th>
                    <th className="py-2 pr-3">Scenario</th>
                    <th className="py-2 pr-3">Seed</th>
                    <th className="py-2 pr-3">Duration</th>
                    <th className="py-2 pr-3">Burned (km²)</th>
                    <th className="py-2">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/60">
                  {experiments.map((exp) => (
                    <tr key={exp.experiment_id} className={exp.experiment_id === selectedExpId ? "bg-emerald-950/20" : ""}>
                      <td className="py-2 pr-3 text-slate-200">{exp.experiment_id}</td>
                      <td className="py-2 pr-3 font-sans font-medium text-cyan-300">{strategyShortLabel(exp.strategy)}</td>
                      <td className="py-2 pr-3 text-slate-300">{exp.scenario}</td>
                      <td className="py-2 pr-3 text-slate-400">{exp.seed}</td>
                      <td className="py-2 pr-3 text-slate-300">{exp.duration_hours} h</td>
                      <td className="py-2 pr-3 text-orange-300">{exp.metrics?.final_burned_area_km2?.toFixed(2) ?? "N/A"}</td>
                      <td className="py-2">
                        <button
                          type="button"
                          onClick={() => {
                            setSelectedExpId(exp.experiment_id);
                            navigate("command");
                          }}
                          className="rounded border border-slate-700 bg-slate-900 px-2.5 py-1 text-xs text-slate-200 hover:border-emerald-500"
                        >
                          Inspect
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        )}
      </SectionCard>
    </div>
  );
};

export default ExperimentsPage;
