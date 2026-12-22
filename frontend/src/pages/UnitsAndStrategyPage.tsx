import React, { useState } from "react";
import { CheckCircle2, ChevronDown, ChevronUp, Droplets, Flame, Play, Shield, Truck } from "lucide-react";
import { EmptyState, KpiCard, SectionCard } from "../components/UiPrimitives";
import { UnitTable } from "../components/UnitTable";
import { useApp } from "../context/AppContext";
import { Scenario, Strategy } from "../types";
import { STRATEGY_META, STRATEGY_ORDER, unitStatusLabel } from "../utils/labels";

export const UnitsAndStrategyPage: React.FC = () => {
  const { currentFrame, selectedExp, handleRunNew, running, runProgressPct, backendError, offlineDemoMode } = useApp();

  const [strategy, setStrategy] = useState<Strategy>("hungarian");
  const [scenario, setScenario] = useState<Scenario>("normal");
  const [seed, setSeed] = useState(42);
  const [numUnits, setNumUnits] = useState(4);
  const [durationHours, setDurationHours] = useState(12);
  const [showTech, setShowTech] = useState(false);

  const units = currentFrame?.units ?? [];
  const totalCap = units.reduce((a, u) => a + u.capacity, 0);
  const totalRem = units.reduce((a, u) => a + u.remaining_resource, 0);
  const totalRefills = units.reduce((a, u) => a + (u.refill_count ?? 0), 0);
  const totalFb = units.reduce((a, u) => a + (u.firebreaks_built ?? 0), 0);
  const busyCount = units.filter((u) => ["ASSIGNED", "MOVING", "OPERATING"].includes(u.status)).length;
  const availableCount = units.filter((u) => u.status === "AVAILABLE").length;

  const backendDisabled = !!backendError || offlineDemoMode;

  return (
    <div className="space-y-4">
      {/* 4 Fleet Summary KPIs */}
      <div className="grid grid-cols-2 gap-4 xl:grid-cols-4">
        <KpiCard
          label="Deployed Units"
          value={String(units.length)}
          hint={`${busyCount} active · ${availableCount} available`}
          tooltip="Total firefighting crews active in the current simulation."
          icon={Truck}
          accentClass="text-sky-400"
        />
        <KpiCard
          label="Fleet Water Level"
          value={totalCap > 0 ? `${Math.round((totalRem / totalCap) * 100)}%` : "N/A"}
          hint={`${totalRem.toFixed(0)} / ${totalCap.toFixed(0)} remaining`}
          tooltip="Aggregate remaining suppression capacity across all units."
          icon={Droplets}
          accentClass="text-cyan-300"
        />
        <KpiCard
          label="Firebreaks Built"
          value={String(totalFb)}
          unit="cells"
          hint="Defensive containment lines"
          tooltip="Cells cleared ahead of the fire path to block advance."
          icon={Flame}
          accentClass="text-amber-300"
        />
        <KpiCard
          label="Depot Refills"
          value={String(totalRefills)}
          hint={`${currentFrame?.depots?.length ?? 0} water depots`}
          tooltip="Completed round-trip refills at water depots."
          icon={Shield}
          accentClass="text-emerald-400"
        />
      </div>

      {/* Strategy Selector & Run Simulation (1 primary CTA) */}
      <SectionCard
        title="Deployment Optimizer & Strategy Selection"
        subtitle="Select how firefighting units are assigned across active fire fronts and defensive firebreaks."
        action={
          <button
            type="button"
            onClick={() => setShowTech((v) => !v)}
            className="inline-flex items-center gap-1 rounded-md border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs text-slate-200 hover:bg-slate-800"
          >
            {showTech ? <ChevronUp className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
            {showTech ? "Hide Technical Details" : "Advanced Information"}
          </button>
        }
      >
        <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
          {STRATEGY_ORDER.slice(0, 3).map((id) => {
            const meta = STRATEGY_META[id];
            const selected = strategy === id;
            return (
              <button
                type="button"
                key={id}
                onClick={() => setStrategy(id)}
                className={`command-card flex flex-col justify-between p-4 text-left transition ${
                  selected
                    ? "border-emerald-500/70 bg-emerald-950/25 ring-1 ring-emerald-500/40"
                    : "hover:border-slate-500"
                }`}
              >
                <div className="space-y-2">
                  <div className="flex items-start justify-between gap-2">
                    <span className="text-sm font-semibold text-slate-100">{meta.label}</span>
                    <CheckCircle2
                      className={`h-4 w-4 shrink-0 ${selected ? "text-emerald-400" : "text-slate-700"}`}
                    />
                  </div>
                  <p className="text-xs leading-relaxed text-slate-300">{meta.description}</p>
                  <p className="text-xs text-emerald-300">
                    <strong>Strength:</strong> {meta.advantage}
                  </p>
                </div>
                {showTech && (
                  <div className="mt-3 border-t border-slate-800 pt-2 font-mono text-xs text-cyan-300">
                    {id} · {meta.technicalName}
                  </div>
                )}
              </button>
            );
          })}
        </div>

        <div className="mt-3 flex flex-wrap items-center gap-2 text-xs">
          <span className="text-slate-400">Reference baselines:</span>
          {(["random", "none"] as Strategy[]).map((id) => (
            <button
              type="button"
              key={id}
              onClick={() => setStrategy(id)}
              className={`rounded-md border px-2.5 py-1 transition ${
                strategy === id
                  ? "border-emerald-500/60 bg-emerald-950/40 text-emerald-300"
                  : "border-slate-700 bg-slate-900 text-slate-300 hover:border-slate-500"
              }`}
            >
              {STRATEGY_META[id].label}
            </button>
          ))}
        </div>

        {/* Simulation Parameters + Dominant Primary Action */}
        <div className="mt-4 grid grid-cols-2 gap-3 border-t border-slate-800 pt-4 text-xs md:grid-cols-5">
          <label className="block">
            <span className="mb-1 block text-slate-300">Scenario</span>
            <select
              value={scenario}
              onChange={(e) => setScenario(e.target.value as Scenario)}
              className="w-full rounded-md border border-slate-700 bg-slate-900 px-3 py-2 text-xs text-slate-100"
            >
              <option value="normal">Normal Weather</option>
              <option value="wind_shift">Wind Shift (90°)</option>
              <option value="wind_surge">Wind Surge</option>
              <option value="low_humidity">Severe Dry (Low RH)</option>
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
              className="w-full rounded-md border border-slate-700 bg-slate-900 px-3 py-2 font-mono text-xs text-slate-100"
            />
          </label>
          <label className="block">
            <span className="mb-1 block text-slate-300">Units (1–12)</span>
            <input
              type="number"
              min={1}
              max={12}
              value={numUnits}
              onChange={(e) => setNumUnits(Number(e.target.value))}
              className="w-full rounded-md border border-slate-700 bg-slate-900 px-3 py-2 font-mono text-xs text-slate-100"
            />
          </label>
          <label className="block">
            <span className="mb-1 block text-slate-300">Hours (1–24)</span>
            <input
              type="number"
              min={1}
              max={24}
              value={durationHours}
              onChange={(e) => setDurationHours(Number(e.target.value))}
              className="w-full rounded-md border border-slate-700 bg-slate-900 px-3 py-2 font-mono text-xs text-slate-100"
            />
          </label>
          <div className="col-span-2 flex flex-col justify-end md:col-span-1">
            <button
              type="button"
              disabled={running || backendDisabled}
              title={backendDisabled ? "Backend offline — live simulation unavailable in demo snapshot" : undefined}
              onClick={() => handleRunNew({ strategy, seed, scenario, num_units: numUnits, duration_hours: durationHours })}
              className="flex w-full items-center justify-center gap-2 rounded-md bg-emerald-600 px-4 py-2 text-xs font-semibold text-white transition hover:bg-emerald-500 disabled:cursor-not-allowed disabled:opacity-50"
            >
              <Play className="h-4 w-4" />
              {running ? "Running..." : backendDisabled ? "Backend Offline" : "Run Simulation"}
            </button>
          </div>
        </div>

        {running && (
          <div className="mt-3 space-y-1">
            <div className="flex justify-between text-xs text-slate-300">
              <span>Running {STRATEGY_META[strategy].shortLabel} ({scenario}, seed {seed})...</span>
              <span className="font-mono">{runProgressPct}%</span>
            </div>
            <div className="h-2 w-full overflow-hidden rounded-full bg-slate-800">
              <div
                className="h-full bg-emerald-500 transition-all duration-300"
                style={{ width: `${runProgressPct}%` }}
              />
            </div>
          </div>
        )}
      </SectionCard>

      {/* Active Unit Cards + Desktop Table */}
      <SectionCard
        title="Firefighting Unit Status"
        subtitle={selectedExp ? `Active run: ${STRATEGY_META[selectedExp.strategy]?.label ?? selectedExp.strategy}` : undefined}
      >
        {units.length === 0 ? (
          <EmptyState
            title="No Firefighting Units Deployed"
            description="This baseline run has no active firefighting units. Select Optimal Allocation or Standard + Firebreaks above to deploy crews."
          />
        ) : (
          <div className="space-y-4">
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
              {units.map((u) => {
                const pct = u.capacity > 0 ? (u.remaining_resource / u.capacity) * 100 : 0;
                return (
                  <div key={u.id} className="rounded-lg border border-slate-800 bg-[#080d16] p-3.5 text-xs">
                    <div className="flex items-center justify-between">
                      <span className="font-mono text-sm font-bold text-slate-100">{u.id}</span>
                      <span className="rounded border border-slate-700 bg-slate-900 px-2 py-0.5 text-xs text-cyan-300">
                        {unitStatusLabel(u.status)}
                      </span>
                    </div>
                    <div className="mt-2 h-2 w-full overflow-hidden rounded-full bg-slate-800">
                      <div
                        className={`h-full ${pct < 20 ? "bg-red-500" : pct < 50 ? "bg-amber-400" : "bg-emerald-400"}`}
                        style={{ width: `${Math.max(0, Math.min(100, pct))}%` }}
                      />
                    </div>
                    <div className="mt-2.5 grid grid-cols-2 gap-1.5 font-mono text-xs text-slate-300">
                      <div>Pos: ({u.position[0]}, {u.position[1]})</div>
                      <div>Target: {u.target ? `(${u.target[0]}, ${u.target[1]})` : "—"}</div>
                      <div>Water: {u.remaining_resource.toFixed(0)}/{u.capacity.toFixed(0)}</div>
                      <div>Dist: {(u.total_distance_m / 1000).toFixed(2)} km</div>
                    </div>
                  </div>
                );
              })}
            </div>
            <div className="hidden md:block">
              <UnitTable units={units} />
            </div>
          </div>
        )}
      </SectionCard>
    </div>
  );
};

export default UnitsAndStrategyPage;
