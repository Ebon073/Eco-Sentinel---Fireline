import React, { useMemo, useState } from "react";
import {
  ChevronDown,
  ChevronUp,
  Droplets,
  Flame,
  Layers,
  Shield,
  X,
} from "lucide-react";
import { PlaybackControls } from "../components/PlaybackControls";
import { KpiCard, SectionCard } from "../components/UiPrimitives";
import { WildfireLeafletMap } from "../components/WildfireLeafletMap";
import { useApp } from "../context/AppContext";
import { MapLayer } from "../types";
import { classifyIgnitionRisk, unitStatusLabel } from "../utils/labels";

const LEGEND_ITEMS = [
  { label: "Unburned Fuel", swatch: "bg-[#1f4028]", pattern: "F", desc: "Vegetated fuel not yet burned" },
  { label: "Active Fire", swatch: "bg-orange-500", pattern: "▲", desc: "Burning front spreading heat" },
  { label: "Burned Scar", swatch: "bg-[#18202c] border border-slate-500", pattern: "×", desc: "Depleted fuel after fire" },
  { label: "Contained / Firebreak", swatch: "bg-sky-400", pattern: "■", desc: "Extinguished or defensive line" },
  { label: "Non-Fuel Barrier", swatch: "bg-[#3b495c]", pattern: "~", desc: "Water body or impassable barrier" },
  { label: "Water Depot", swatch: "bg-emerald-500 border border-emerald-200", pattern: "D", desc: "Unit water refill station" },
  { label: "Firefighting Unit", swatch: "bg-sky-100 border border-sky-500 text-slate-900", pattern: "U", desc: "Active suppression crew" },
];

export const CommandPage: React.FC = () => {
  const {
    selectedExp,
    frames,
    currentFrame,
    riskMap,
    benchmark,
    inspectedCell,
    setInspectedCell,
    layer,
    setLayer,
    step,
    setStep,
    isPlaying,
    setIsPlaying,
    speed,
    setSpeed,
    navigate,
  } = useApp();

  const [showMoreMetrics, setShowMoreMetrics] = useState(false);

  const m = currentFrame?.metrics;
  const finalM = selectedExp?.metrics;
  const noneMean = benchmark?.summaries?.none?.final_burned_area_km2?.mean;
  const burnedDelta =
    m && noneMean && selectedExp?.scenario === "normal" && selectedExp.strategy !== "none"
      ? (((m.burned_area_km2 - noneMean) / noneMean) * 100).toFixed(1)
      : null;

  // Initial ignition origin from frame 0
  const ignitionOrigin = useMemo<[number, number] | null>(() => {
    const f0 = frames[0];
    if (!f0) return null;
    for (let r = 0; r < f0.grid_state.length; r++) {
      for (let c = 0; c < f0.grid_state[r].length; c++) {
        if (f0.grid_state[r][c] === 1) return [r, c];
      }
    }
    return null;
  }, [frames]);

  // "What's happening now" live narration caption
  const liveNarration = useMemo(() => {
    if (!currentFrame) return "Select or run a simulation to view live fire operations.";
    const t = currentFrame.time_minutes;
    const operating = currentFrame.units.find((u) => u.status === "OPERATING");
    const refilling = currentFrame.units.find((u) => u.status === "REFILLING" || u.status === "RETURNING_TO_DEPOT");
    const moving = currentFrame.units.find((u) => u.status === "MOVING");
    if (currentFrame.metrics.burning_cells === 0) {
      return `T+${t} min: Fire contained — ${currentFrame.metrics.contained_cells} cells secured.`;
    }
    if (operating && operating.target) {
      const act = operating.action_mode === "firebreak" ? "building a defensive firebreak" : "suppressing active fire";
      return `T+${t} min: Unit ${operating.id} is ${act} at (${operating.target[0]}, ${operating.target[1]}).`;
    }
    if (moving && moving.target) {
      return `T+${t} min: Unit ${moving.id} is routing to (${moving.target[0]}, ${moving.target[1]}) (${currentFrame.metrics.burning_cells} cells burning).`;
    }
    if (refilling) {
      return `T+${t} min: Unit ${refilling.id} is refilling water at depot (${unitStatusLabel(refilling.status)}).`;
    }
    return `T+${t} min: ${currentFrame.metrics.burning_cells} cells actively burning across ${currentFrame.metrics.burned_area_km2.toFixed(2)} km².`;
  }, [currentFrame]);

  // Key timeline events derived strictly from frames
  const simEvents = useMemo(() => {
    const evs: { step: number; timeMin: number; label: string }[] = [];
    if (frames.length <= 1) return evs;
    evs.push({ step: 0, timeMin: frames[0].time_minutes, label: "Ignition" });
    let firstSupp = false;
    let firstFb = false;
    let peakStep = 0;
    let peakBurn = frames[0].metrics.burning_cells;
    for (let i = 1; i < frames.length; i++) {
      const f = frames[i];
      if (!firstSupp && f.metrics.contained_cells > 0) {
        firstSupp = true;
        evs.push({ step: i, timeMin: f.time_minutes, label: "First Suppression" });
      }
      if (!firstFb && f.units.some((u) => (u.firebreaks_built ?? 0) > 0)) {
        firstFb = true;
        evs.push({ step: i, timeMin: f.time_minutes, label: "Firebreak Start" });
      }
      if (f.metrics.burning_cells > peakBurn) {
        peakBurn = f.metrics.burning_cells;
        peakStep = i;
      }
    }
    if (peakStep > 0) {
      evs.push({ step: peakStep, timeMin: frames[peakStep].time_minutes, label: `Peak (${peakBurn})` });
    }
    return evs.sort((a, b) => a.step - b.step);
  }, [frames]);

  return (
    <div className="space-y-4">
      {/* 4 Primary KPIs (Section 3: Reduce clutter) */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <KpiCard
          label="Burned Area"
          value={m ? m.burned_area_km2.toFixed(2) : "—"}
          unit="km²"
          hint={burnedDelta ? `${burnedDelta}% vs unmitigated mean` : "Lower is better"}
          tooltip="Total burned + currently burning area (0.01 km² per cell). Lower indicates better containment."
          icon={Layers}
          accentClass="text-orange-400"
        />
        <KpiCard
          label="Active Fire"
          value={m ? String(m.burning_cells) : "—"}
          unit="cells"
          hint="Currently burning perimeter"
          tooltip="Cells actively burning at this timestep. 0 indicates full containment."
          icon={Flame}
          accentClass="text-red-400"
        />
        <KpiCard
          label="Contained"
          value={m ? String(m.contained_cells) : "—"}
          unit="cells"
          hint="Direct suppression + firebreaks"
          tooltip="Cells extinguished or converted into defensive firebreaks. Higher indicates stronger control."
          icon={Shield}
          accentClass="text-sky-400"
        />
        <KpiCard
          label="Resources Remaining"
          value={m ? m.remaining_resources.toFixed(0) : "—"}
          unit={m ? `/ ${m.total_capacity.toFixed(0)}` : ""}
          hint="Available fleet water capacity"
          tooltip="Remaining water/retardant across all units before depot refill."
          icon={Droplets}
          accentClass="text-emerald-300"
        />
      </div>

      {/* Collapsible More Metrics */}
      <div>
        <button
          type="button"
          onClick={() => setShowMoreMetrics((v) => !v)}
          className="inline-flex items-center gap-1.5 text-xs font-medium text-slate-300 hover:text-cyan-300"
        >
          {showMoreMetrics ? <ChevronUp className="h-4 w-4" /> : <ChevronDown className="h-4 w-4" />}
          {showMoreMetrics ? "Hide secondary metrics" : "More metrics (First Suppression, Travel Distance, Duration)"}
        </button>
        {showMoreMetrics && (
          <div className="mt-3 grid grid-cols-2 gap-4 xl:grid-cols-4">
            <KpiCard
              label="First Suppression"
              value={finalM?.first_suppression_time_min != null ? String(finalM.first_suppression_time_min) : "N/A"}
              unit={finalM?.first_suppression_time_min != null ? "min" : ""}
              tooltip="Minutes from ignition until first unit suppresses or builds a firebreak."
            />
            <KpiCard
              label="Resource Consumed"
              value={m ? m.resource_consumed.toFixed(0) : "—"}
              unit="units"
              tooltip="Total water/retardant expended by all units."
              accentClass="text-cyan-300"
            />
            <KpiCard
              label="Travel Distance"
              value={m ? (m.total_travel_distance_m / 1000).toFixed(2) : "—"}
              unit="km"
              tooltip="Cumulative A* terrain-weighted ground travel distance."
              accentClass="text-amber-300"
            />
            <KpiCard
              label="Sim Duration"
              value={finalM ? `${finalM.simulated_hours}h` : "—"}
              unit={finalM ? `(${finalM.total_steps} steps)` : ""}
              tooltip="Total simulation horizon (10 minutes per step)."
            />
          </div>
        )}
      </div>

      {/* Main Tactical Map + Persistent Side Legend */}
      <SectionCard
        title="Tactical Wildfire Situation Map"
        subtitle="64 × 64 grid (6.4 × 6.4 km) · Switch layers, zoom/pan, or click any cell to inspect"
        action={
          <div className="flex flex-wrap gap-1.5" role="group" aria-label="Map layer selector">
            {(
              [
                ["fire", "Fire Perimeter"],
                ["propagation", "Spread Forecast"],
                ["vulnerability", "High-Impact Areas"],
                ["ignition", "Ignition Risk"],
              ] as [MapLayer, string][]
            ).map(([id, label]) => (
              <button
                type="button"
                key={id}
                onClick={() => setLayer(id)}
                className={`rounded-md border px-3 py-1.5 text-xs font-medium transition ${
                  layer === id
                    ? "border-cyan-500/60 bg-cyan-600 text-white"
                    : "border-slate-700 bg-slate-900 text-slate-300 hover:bg-slate-800"
                }`}
              >
                {label}
              </button>
            ))}
          </div>
        }
      >
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
          <div className="lg:col-span-9">
            <WildfireLeafletMap
              frame={currentFrame}
              riskMap={riskMap}
              layer={layer}
              heightClass="h-[480px]"
              selectedCell={inspectedCell}
              ignitionOrigin={ignitionOrigin}
              onSelectCell={setInspectedCell}
            />
          </div>

          {/* Persistent Side Legend + Layer Info (never hidden below map) */}
          <aside className="flex flex-col justify-between gap-3 rounded-lg border border-[#1e2d45] bg-[#080d16] p-4 lg:col-span-3">
            <div className="space-y-3">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-300">
                Map Legend
              </h3>
              <ul className="space-y-2 text-xs">
                {LEGEND_ITEMS.map((item) => (
                  <li key={item.label} className="flex items-start gap-2.5">
                    <span
                      className={`mt-0.5 flex h-4 w-4 shrink-0 items-center justify-center rounded-sm text-[10px] font-bold ${item.swatch}`}
                      aria-hidden="true"
                    >
                      {item.pattern}
                    </span>
                    <div>
                      <div className="font-medium text-slate-200">{item.label}</div>
                      <div className="text-xs text-slate-400">{item.desc}</div>
                    </div>
                  </li>
                ))}
              </ul>
            </div>

            <div className="border-t border-slate-800 pt-3 text-xs text-slate-300">
              <div className="font-semibold text-slate-200">
                Active Layer:{" "}
                <span className="text-cyan-300">
                  {layer === "fire"
                    ? "Fire Perimeter"
                    : layer === "propagation"
                    ? "Spread Forecast"
                    : layer === "vulnerability"
                    ? "High-Impact Areas"
                    : "Ignition Risk"}
                </span>
              </div>
              <p className="mt-1 text-xs leading-relaxed text-slate-400">
                {layer === "ignition"
                  ? "Rule-based environmental susceptibility (not a trained real-world ML model)."
                  : layer === "propagation"
                  ? `Monte Carlo spread probability (${riskMap?.monte_carlo_runs ?? 12} runs, persistence weather).`
                  : layer === "vulnerability"
                  ? "Combines P(burn) with ecological and infrastructure consequence values."
                  : "Live cellular automaton fire perimeter, burned scar, and containment lines."}
              </p>
              <button
                type="button"
                onClick={() => navigate("units")}
                className="mt-3 w-full rounded-md bg-emerald-600 px-3 py-2 text-xs font-semibold text-white transition hover:bg-emerald-500"
              >
                Configure Units &amp; Run Simulation
              </button>
            </div>
          </aside>
        </div>
      </SectionCard>

      {/* Sticky Playback Bar + Live Narration + Event Markers */}
      <div className="sticky bottom-2 z-[900] space-y-2">
        <PlaybackControls
          step={step}
          maxStep={Math.max(0, frames.length - 1)}
          isPlaying={isPlaying}
          speed={speed}
          onTogglePlay={() => setIsPlaying((p) => !p)}
          onRestart={() => {
            setIsPlaying(false);
            setStep(0);
          }}
          onStepBack={() => {
            setIsPlaying(false);
            setStep((s) => Math.max(0, s - 1));
          }}
          onStepForward={() => {
            setIsPlaying(false);
            setStep((s) => Math.min(Math.max(0, frames.length - 1), s + 1));
          }}
          onSeek={(s) => {
            setIsPlaying(false);
            setStep(s);
          }}
          onSpeedChange={setSpeed}
        />

        <div className="command-card flex flex-wrap items-center justify-between gap-2 px-4 py-2.5 text-xs">
          <div className="flex items-center gap-2 font-medium text-slate-100" aria-live="polite">
            <span className="status-dot-pulse h-2 w-2 shrink-0 rounded-full bg-orange-400" aria-hidden="true" />
            <span>{liveNarration}</span>
          </div>
          {simEvents.length > 0 && (
            <div className="flex flex-wrap items-center gap-1.5">
              {simEvents.map((ev) => (
                <button
                  type="button"
                  key={`${ev.step}-${ev.label}`}
                  onClick={() => {
                    setIsPlaying(false);
                    setStep(ev.step);
                  }}
                  className={`rounded border px-2 py-0.5 font-mono text-xs transition ${
                    step === ev.step
                      ? "border-cyan-400 bg-cyan-950/60 text-cyan-200"
                      : "border-slate-700 bg-slate-900 text-slate-300 hover:border-slate-500"
                  }`}
                >
                  {ev.label} ({ev.timeMin}m)
                </button>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* Non-intrusive Side Drawer for Cell Inspector (never pushes page layout) */}
      {inspectedCell && (
        <aside
          aria-label="Cell Inspector Drawer"
          className="fixed right-4 top-24 z-[1220] w-80 max-w-[calc(100vw-2rem)] rounded-xl border border-cyan-500/40 bg-[#0b121e]/95 p-4 shadow-2xl backdrop-blur"
        >
          <div className="mb-3 flex items-center justify-between border-b border-slate-800 pb-2">
            <div>
              <h3 className="text-sm font-semibold text-slate-100">
                Cell ({inspectedCell.row}, {inspectedCell.col})
              </h3>
              <p className="font-mono text-xs text-cyan-300">
                {inspectedCell.lat.toFixed(4)}°N, {inspectedCell.lon.toFixed(4)}°E
              </p>
            </div>
            <button
              type="button"
              onClick={() => setInspectedCell(null)}
              aria-label="Close cell inspector"
              className="rounded p-1 text-slate-400 hover:bg-slate-800 hover:text-white"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
          <dl className="grid grid-cols-2 gap-3 text-xs">
            <div>
              <dt className="text-slate-400">Fire Status</dt>
              <dd className="font-mono font-semibold text-orange-300">{inspectedCell.stateLabel}</dd>
            </div>
            <div>
              <dt className="text-slate-400">Fuel Type</dt>
              <dd className="font-mono text-emerald-300">{inspectedCell.fuelLabel}</dd>
            </div>
            <div>
              <dt className="text-slate-400">Elevation</dt>
              <dd className="font-mono text-slate-200">
                {inspectedCell.elevationM !== null ? `${inspectedCell.elevationM.toFixed(1)} m` : "N/A"}
              </dd>
            </div>
            <div>
              <dt className="text-slate-400">Ambient Weather</dt>
              <dd className="font-mono text-slate-200">
                {currentFrame ? `${currentFrame.weather.temperature_c}°C · ${currentFrame.weather.humidity_pct}%` : "N/A"}
              </dd>
            </div>
            <div>
              <dt className="text-slate-400">Ignition Risk</dt>
              <dd className="font-mono text-amber-300">
                {inspectedCell.ignitionProb !== null
                  ? `${(inspectedCell.ignitionProb * 100).toFixed(1)}% (${classifyIgnitionRisk(inspectedCell.ignitionProb).label})`
                  : "N/A"}
              </dd>
            </div>
            <div>
              <dt className="text-slate-400">P(burn) MC</dt>
              <dd className="font-mono text-orange-300">
                {inspectedCell.burnProb !== null ? `${(inspectedCell.burnProb * 100).toFixed(1)}%` : "N/A"}
              </dd>
            </div>
            <div className="col-span-2">
              <dt className="text-slate-400">Vulnerability Score</dt>
              <dd className="font-mono text-cyan-300">
                {inspectedCell.vulnerability !== null ? inspectedCell.vulnerability.toFixed(3) : "N/A"}
              </dd>
            </div>
          </dl>
        </aside>
      )}
    </div>
  );
};

export default CommandPage;
