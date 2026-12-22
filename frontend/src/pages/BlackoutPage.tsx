import React, { useEffect, useMemo, useState } from "react";
import { AlertTriangle, Eye, HelpCircle, Radio, ShieldCheck, Wind, Zap } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { BlackoutGridCanvas } from "../components/BlackoutGridCanvas";
import { KpiCard, SectionCard } from "../components/UiPrimitives";
import { useApp } from "../context/AppContext";

const CHECKPOINTS = [18, 30, 42, 54, 66];
const SCENARIOS = ["CAL01", "BLIND01", "BLIND02"] as const;
const MODEL_LABELS: Record<string, string> = {
  full_calibrated_loco: "Full (Calibrated LOCO)",
  full_uncalibrated: "Full (Uncalibrated)",
  ablation_no_trust: "Ablation: No Trust",
  baseline_simulator_only: "Sim Only (No Obs)",
  baseline_thermal_only: "Thermal Only",
  baseline_persistence: "Persistence",
};

interface BlackoutBundle {
  dataset_type: string;
  quality: Record<string, any>;
  evaluation: Record<string, any>;
  strict_temporal?: Record<string, any>;
  closed_loop?: Record<string, any>;
  scenarios: Record<
    string,
    {
      meta: Record<string, any>;
      conflicts?: { scenario_id: string; events: any[] };
      checkpoints: Record<string, any>;
    }
  >;
}

const API_BASE = import.meta.env.VITE_API_BASE_URL || "/api";

export const BlackoutPage: React.FC = () => {
  const { offlineDemoMode } = useApp();
  const [scenario, setScenario] = useState<(typeof SCENARIOS)[number]>("CAL01");
  const [ckIdx, setCkIdx] = useState(2); // step 42 default
  const [showTruth, setShowTruth] = useState(false);
  const [colorBlindSafe, setColorBlindSafe] = useState(false);
  const [highlightConflicts, setHighlightConflicts] = useState(false);
  const [selectedTarget, setSelectedTarget] = useState<
    "burning_now" | "affected_now" | "new_affected_3" | "new_affected_6"
  >("affected_now");
  const [dataSource, setDataSource] = useState<"live" | "offline">("offline");
  const [loading, setLoading] = useState(true);

  const [stateData, setStateData] = useState<any>(null);
  const [trustData, setTrustData] = useState<any>(null);
  const [conflictsData, setConflictsData] = useState<any>(null);
  const [weatherData, setWeatherData] = useState<any>(null);
  const [planData, setPlanData] = useState<any>(null);
  const [qualityData, setQualityData] = useState<any>(null);
  const [evalData, setEvalData] = useState<any>(null);
  const [closedLoopData, setClosedLoopData] = useState<any>(null);

  const checkpoint = CHECKPOINTS[ckIdx];

  useEffect(() => {
    let cancelled = false;
    async function load() {
      setLoading(true);
      if (!offlineDemoMode) {
        try {
          const [sRes, tRes, cfRes, wRes, pRes, qRes, eRes, cRes] = await Promise.all([
            fetch(`${API_BASE}/blackout/state/${scenario}/${checkpoint}`),
            fetch(`${API_BASE}/blackout/sensors/${scenario}/${checkpoint}`),
            fetch(`${API_BASE}/blackout/conflicts/${scenario}`),
            fetch(`${API_BASE}/blackout/weather/${scenario}/${checkpoint}`),
            fetch(`${API_BASE}/blackout/plan/${scenario}/${checkpoint}`),
            fetch(`${API_BASE}/blackout/quality/${scenario}`),
            fetch(`${API_BASE}/blackout/evaluation`),
            fetch(`${API_BASE}/blackout/closed-loop`),
          ]);
          if (sRes.ok && tRes.ok && wRes.ok && pRes.ok && qRes.ok && eRes.ok) {
            const [s, t, cf, w, p, q, e, c] = await Promise.all([
              sRes.json(),
              tRes.json(),
              cfRes.ok ? cfRes.json() : Promise.resolve({ events: [] }),
              wRes.json(),
              pRes.json(),
              qRes.json(),
              eRes.json(),
              cRes.ok ? cRes.json() : Promise.resolve(null),
            ]);
            if (!cancelled) {
              setStateData(s);
              setTrustData(t);
              setConflictsData(cf);
              setWeatherData(w);
              setPlanData(p);
              setQualityData(q);
              setEvalData(e);
              setClosedLoopData(c ?? e?.closed_loop ?? null);
              setDataSource("live");
              setLoading(false);
            }
            return;
          }
        } catch {
          // Fall through cleanly to bundled offline snapshot
        }
      }
      const mod = await import("../data/demoBlackout.json");
      const bundle = (mod.default ?? mod) as unknown as BlackoutBundle;
      const scBundle = bundle.scenarios?.[scenario];
      const ckBundle = scBundle?.checkpoints?.[String(checkpoint)];
      if (!cancelled && ckBundle) {
        setStateData(ckBundle.state);
        setTrustData(ckBundle.trust);
        setConflictsData(scBundle.conflicts ?? { events: [] });
        setWeatherData(ckBundle.weather);
        setPlanData(ckBundle.plan);
        setQualityData(bundle.quality);
        setEvalData(bundle.evaluation);
        setClosedLoopData(bundle.closed_loop ?? bundle.evaluation?.closed_loop ?? null);
        setDataSource("offline");
      }
      if (!cancelled) setLoading(false);
    }
    load();
    return () => {
      cancelled = true;
    };
  }, [scenario, checkpoint, offlineDemoMode]);

  useEffect(() => {
    if (scenario !== "CAL01" && showTruth) {
      setShowTruth(false);
    }
  }, [scenario, showTruth]);

  const evalChartData = useMemo(() => {
    if (!evalData?.models) return [];
    return Object.entries(evalData.models)
      .map(([key, val]: [string, any]) => ({
        name: MODEL_LABELS[key] ?? key,
        key,
        meanBrier: Number(val.mean_brier ?? 0),
      }))
      .sort((a, b) => a.meanBrier - b.meanBrier);
  }, [evalData]);

  const reliabilityData = useMemo(() => {
    const curve =
      evalData?.models?.full_calibrated_loco?.overall?.[selectedTarget]?.reliability_curve ?? [];
    return curve.map((b: any) => ({
      pred: Number(b.mean_pred),
      empirical: Number(b.empirical_rate),
      ideal: Number(b.mean_pred),
    }));
  }, [evalData, selectedTarget]);

  const windSeries = useMemo(() => {
    return (weatherData?.timeline ?? []).map((p: any) => ({
      step: p.step,
      speed: p.wind_speed_mps,
      dir: p.wind_from_deg,
    }));
  }, [weatherData]);

  const conflictEvents: any[] = conflictsData?.events ?? [];
  const activeConflicts = trustData?.conflict_cells ?? [];
  const cooldownUnits: any[] = planData?.trust_aware?.units_in_cooldown ?? [];

  return (
    <div className="space-y-4">
      {/* Synthetic Benchmark Banner + How to Read */}
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-amber-500/40 bg-amber-950/30 px-4 py-2.5 text-xs text-amber-100">
        <div className="flex items-center gap-2">
          <AlertTriangle className="h-4 w-4 shrink-0 text-amber-400" />
          <span>
            <strong>Synthetic benchmark.</strong> CAL01 is labelled (dev &amp; calibration only);{" "}
            <strong>BLIND01</strong> / <strong>BLIND02</strong> use strictly packets with{" "}
            <code>available_step ≤ cutoff_step</code> (no truth exposed).
          </span>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <span
            className="inline-flex items-center gap-1 rounded border border-slate-700 bg-slate-900/70 px-2 py-0.5 text-[11px] text-slate-300"
            title="Higher BSS / ROC-AUC / PR-AUC = better. Lower Brier / Log Loss / ECE = better."
          >
            <HelpCircle className="h-3 w-3 text-cyan-400" /> Brier/ECE: lower better · BSS/AUC: higher better
          </span>
          <span
            className={`rounded border px-2 py-0.5 text-[11px] font-medium ${
              dataSource === "live"
                ? "border-emerald-500/40 bg-emerald-950/50 text-emerald-200"
                : "border-cyan-500/40 bg-cyan-950/50 text-cyan-200"
            }`}
          >
            {dataSource === "live" ? "Live API" : "Offline Snapshot"}
          </span>
        </div>
      </div>

      {/* 4-Card KPI Summary Strip */}
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <KpiCard
          label="Sensor Coverage"
          value={stateData?.coverage_pct !== undefined ? `${stateData.coverage_pct}` : "—"}
          unit="%"
          hint={`Step ${checkpoint} (T+${checkpoint * 10} min)`}
          tooltip="Fraction of 4,096 cells with trustworthy recent thermal observation."
          icon={Radio}
          accentClass="text-cyan-300"
        />
        <KpiCard
          label="Active Conflicts"
          value={String(activeConflicts.length)}
          unit="cells"
          hint={activeConflicts.length > 0 ? "Peer disagreements flagged" : "Sensors consistent"}
          tooltip="Cells where visible sources disagree by >= 0.45 thermal fraction."
          icon={Zap}
          accentClass={activeConflicts.length > 0 ? "text-rose-400" : "text-emerald-300"}
        />
        <KpiCard
          label="Fused Wind"
          value={weatherData?.latest ? `${Number(weatherData.latest.wind_speed_mps).toFixed(1)}` : "—"}
          unit="m/s"
          hint={weatherData?.latest ? `From ${Number(weatherData.latest.wind_from_deg).toFixed(0)}°` : "Station IDW fusion"}
          tooltip="Inverse-distance-weighted wind speed and direction at cutoff step."
          icon={Wind}
          accentClass="text-amber-300"
        />
        <KpiCard
          label="Closed-Loop Gain"
          value={
            closedLoopData?.mean_gain_trust_vs_no_trust_cells !== undefined
              ? `${closedLoopData.mean_gain_trust_vs_no_trust_cells >= 0 ? "+" : ""}${closedLoopData.mean_gain_trust_vs_no_trust_cells}`
              : "—"
          }
          unit="cells"
          hint="Trust-aware vs raw sensors (CAL01)"
          tooltip="Mean extra cells saved per checkpoint over the no-trust baseline in +60m simulator rollouts."
          icon={ShieldCheck}
          accentClass="text-emerald-400"
        />
      </div>

      {/* Block 1: Controls, Timeline, Coverage & Synchronized Forecast Comparison */}
      <SectionCard
        title="THE BLACKOUT — Partial Observability & Forecast Comparison"
        subtitle={`Scenario ${scenario} · Step ${checkpoint} (T+${checkpoint * 10} min) · Coverage ${
          stateData?.coverage_pct ?? "—"
        }% · ${stateData?.runtime_sec ? `${stateData.runtime_sec}s · ESS ${stateData.ess}` : "Loading..."}`}
        action={
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => setColorBlindSafe((v) => !v)}
              aria-pressed={colorBlindSafe}
              className={`rounded border px-2.5 py-1 text-xs transition focus-visible:outline focus-visible:outline-2 focus-visible:outline-cyan-400 ${
                colorBlindSafe
                  ? "border-cyan-400 bg-cyan-950/60 text-cyan-200"
                  : "border-slate-700 bg-slate-900 text-slate-300 hover:bg-slate-800"
              }`}
            >
              <Eye className="mr-1 inline h-3.5 w-3.5" />
              Colour-Blind Palette
            </button>
            <button
              type="button"
              onClick={() => setHighlightConflicts((v) => !v)}
              aria-pressed={highlightConflicts}
              className={`rounded border px-2.5 py-1 text-xs transition focus-visible:outline focus-visible:outline-2 focus-visible:outline-rose-400 ${
                highlightConflicts
                  ? "border-rose-400 bg-rose-950/60 text-rose-200"
                  : "border-slate-700 bg-slate-900 text-slate-300 hover:bg-slate-800"
              }`}
            >
              Highlight Conflicts ({activeConflicts.length})
            </button>
            {scenario === "CAL01" && (
              <button
                type="button"
                onClick={() => setShowTruth((v) => !v)}
                aria-pressed={showTruth}
                className={`rounded border px-2.5 py-1 text-xs transition focus-visible:outline focus-visible:outline-2 focus-visible:outline-emerald-400 ${
                  showTruth
                    ? "border-emerald-400 bg-emerald-950/60 text-emerald-200"
                    : "border-slate-700 bg-slate-900 text-slate-300 hover:bg-slate-800"
                }`}
              >
                CAL01 Truth Overlay
              </button>
            )}
          </div>
        }
      >
        {/* Scenario selector + Keyboard-accessible slider + Conflict/Wind-Shift Timeline */}
        <div className="mb-3 space-y-2 rounded-lg border border-slate-800 bg-[#080d16] p-3">
          <div className="flex flex-col gap-3 md:flex-row md:items-center md:justify-between">
            <div className="flex flex-wrap items-center gap-2" role="tablist" aria-label="Blackout scenarios">
              {SCENARIOS.map((sc) => (
                <button
                  key={sc}
                  type="button"
                  role="tab"
                  aria-selected={scenario === sc}
                  onClick={() => setScenario(sc)}
                  className={`rounded-md border px-3 py-1.5 text-xs font-semibold transition focus-visible:outline focus-visible:outline-2 focus-visible:outline-emerald-400 ${
                    scenario === sc
                      ? "border-emerald-500/50 bg-emerald-950/50 text-emerald-200"
                      : "border-slate-700 bg-slate-900 text-slate-300 hover:bg-slate-800"
                  }`}
                >
                  {sc}
                  {sc === "CAL01" ? " (Labelled)" : " (Blind)"}
                </button>
              ))}
            </div>

            <div className="flex flex-1 items-center gap-3 md:max-w-md">
              <label htmlFor="blackout-ck-slider" className="whitespace-nowrap text-xs text-slate-300">
                Cutoff step: <strong className="text-slate-100">{checkpoint}</strong>
              </label>
              <input
                id="blackout-ck-slider"
                type="range"
                min={0}
                max={CHECKPOINTS.length - 1}
                step={1}
                value={ckIdx}
                onChange={(e) => setCkIdx(Number(e.target.value))}
                aria-label="Blackout checkpoint step slider"
                className="w-full accent-emerald-500 focus-visible:outline focus-visible:outline-2 focus-visible:outline-emerald-400"
              />
            </div>
          </div>

          {/* Interactive Conflict & Wind-Shift Timeline */}
          <div className="flex flex-wrap items-center gap-2 pt-1" role="group" aria-label="Checkpoint conflict and wind shift timeline">
            {CHECKPOINTS.map((ck, idx) => {
              const ev = conflictEvents.find((e) => e.cutoff_step === ck);
              const nConf = ev?.total_conflicts ?? 0;
              const nShift = ev?.wind_shifts?.length ?? 0;
              const active = idx === ckIdx;
              return (
                <button
                  key={ck}
                  type="button"
                  onClick={() => {
                    setCkIdx(idx);
                    if (nConf > 0) setHighlightConflicts(true);
                  }}
                  className={`rounded border px-2.5 py-1 text-[11px] transition focus-visible:outline focus-visible:outline-2 focus-visible:outline-cyan-400 ${
                    active
                      ? "border-cyan-400 bg-cyan-950/60 text-cyan-100"
                      : "border-slate-800 bg-slate-900/70 text-slate-300 hover:bg-slate-800"
                  }`}
                >
                  <span className="font-semibold">Step {ck}</span>
                  {nConf > 0 && <span className="ml-1.5 text-rose-300">● {nConf} conf</span>}
                  {nShift > 0 && <span className="ml-1.5 text-amber-300">▲ {nShift} shift</span>}
                </button>
              );
            })}
          </div>
        </div>

        {/* Synchronized Grids */}
        {loading && !stateData ? (
          <div className="py-12 text-center text-sm text-slate-400">Loading Blackout checkpoint...</div>
        ) : (
          <div className="space-y-3">
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-3">
              <BlackoutGridCanvas
                title="Current Reconstructed State"
                subtitle="P(burning_now) over P(affected_now)"
                mode="state"
                grid={stateData?.p_burning_now}
                affectedGrid={stateData?.p_affected_now}
                conflictCells={activeConflicts}
                highlightConflicts={highlightConflicts}
                truthGrid={scenario === "CAL01" ? stateData?.truth?.burning_now : null}
                showTruthOverlay={showTruth}
                colorBlindSafe={colorBlindSafe}
                ariaLabel={`Reconstructed fire state probabilities for ${scenario} at step ${checkpoint}`}
              />
              <BlackoutGridCanvas
                title="New Spread (+30 min / +3 steps)"
                subtitle="P(new_affected_3) — newly affected only"
                mode="forecast"
                grid={stateData?.p_new_affected_3}
                truthGrid={scenario === "CAL01" ? stateData?.truth?.new_affected_3 : null}
                showTruthOverlay={showTruth}
                colorBlindSafe={colorBlindSafe}
                ariaLabel={`New spread forecast probability at horizon +30 minutes for ${scenario} step ${checkpoint}`}
              />
              <BlackoutGridCanvas
                title="New Spread (+60 min / +6 steps)"
                subtitle="P(new_affected_6) — newly affected only"
                mode="forecast"
                grid={stateData?.p_new_affected_6}
                truthGrid={scenario === "CAL01" ? stateData?.truth?.new_affected_6 : null}
                showTruthOverlay={showTruth}
                colorBlindSafe={colorBlindSafe}
                ariaLabel={`New spread forecast probability at horizon +60 minutes for ${scenario} step ${checkpoint}`}
              />
            </div>

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
              <BlackoutGridCanvas
                title="Raw Visible Observations"
                subtitle={`${stateData?.raw_obs?.unique_cells ?? 0} cells · hatched = missing`}
                mode="raw_obs"
                rawCells={stateData?.raw_obs?.cells ?? []}
                conflictCells={activeConflicts}
                highlightConflicts={highlightConflicts}
                colorBlindSafe={colorBlindSafe}
                ariaLabel={`Raw sensor observations at step ${checkpoint} covering ${stateData?.raw_obs?.unique_cells ?? 0} cells`}
              />
              <BlackoutGridCanvas
                title="Observation Coverage"
                subtitle={`${stateData?.coverage_pct ?? "—"}% covered · hatched = no recent obs`}
                mode="coverage"
                grid={stateData?.coverage}
                colorBlindSafe={colorBlindSafe}
                ariaLabel={`Observation coverage map at step ${checkpoint}: ${stateData?.coverage_pct ?? 0} percent covered`}
              />
              <BlackoutGridCanvas
                title="Uncertainty / Entropy"
                subtitle="High uncertainty = insufficient evidence, not high fire risk"
                mode="entropy"
                grid={stateData?.entropy}
                colorBlindSafe={colorBlindSafe}
                ariaLabel={`Shannon entropy uncertainty map for ${scenario} at step ${checkpoint}`}
              />
            </div>

            {/* Accessible Colour + Pattern Legend */}
            <div className="flex flex-wrap items-center gap-x-4 gap-y-2 rounded-lg border border-slate-800 bg-[#080d16] px-3.5 py-2.5 text-xs text-slate-300">
              <span className="font-semibold text-slate-200">Legend:</span>
              <span className="inline-flex items-center gap-1.5">
                <span className={`inline-flex h-4 w-4 items-center justify-center rounded-sm text-[10px] font-bold text-slate-950 ${colorBlindSafe ? "bg-[#0072B2]" : "bg-[#38bdf8]"}`}>A</span>
                DRONE_A
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span className={`inline-flex h-4 w-4 items-center justify-center rounded-sm text-[10px] font-bold text-slate-950 ${colorBlindSafe ? "bg-[#CC79A7]" : "bg-[#f472b6]"}`}>B</span>
                DRONE_B
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span className={`inline-flex h-4 w-4 items-center justify-center rounded-sm text-[10px] font-bold text-slate-950 ${colorBlindSafe ? "bg-[#E69F00]" : "bg-[#a3e635]"}`}>G</span>
                GROUND_A
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span className={`inline-flex h-4 w-4 items-center justify-center rounded-sm text-[10px] font-bold text-slate-950 ${colorBlindSafe ? "bg-[#56B4E9]" : "bg-[#fbbf24]"}`}>S</span>
                SAT_A
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span className={`inline-block h-3 w-3 rounded-sm ${colorBlindSafe ? "bg-[#D55E00]" : "bg-orange-500"}`} />
                Active Fire P(burn)
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span className={`inline-block h-3 w-3 rounded-sm ${colorBlindSafe ? "bg-[#F0E442]" : "bg-yellow-400"}`} />
                New Spread (+30/60m)
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span className={`inline-block h-3 w-3 rounded-sm ${colorBlindSafe ? "bg-[#56B4E9]" : "bg-purple-400"}`} />
                Entropy (Uncertainty)
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span className="inline-block h-3 w-3 rounded-sm border border-slate-500 bg-slate-900" />
                Hatched = Missing obs
              </span>
            </div>
          </div>
        )}
      </SectionCard>

      {/* Block 2: Sensor Health & Wind Shifts */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <SectionCard
          title="Sensor Health & Online Trust"
          subtitle="Source types from sensor_sources.csv · Updated online without ground truth"
        >
          <div className="space-y-2.5">
            {Object.entries(trustData?.sources ?? {}).map(([src, info]: [string, any]) => (
              <div key={src} className="rounded-lg border border-slate-800 bg-[#080d16] p-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <span className="text-xs font-bold text-slate-100">{src}</span>
                    {info.sensor_type && (
                      <span className="ml-2 rounded border border-slate-700 bg-slate-900 px-1.5 py-0.5 text-[10px] text-slate-300">
                        {info.sensor_type}
                      </span>
                    )}
                  </div>
                  <span className="text-xs font-semibold text-emerald-300">
                    Trust {(Number(info.trust) * 100).toFixed(0)}%
                  </span>
                </div>
                <div className="mt-1.5 h-1.5 w-full overflow-hidden rounded bg-slate-800">
                  <div
                    className="h-full bg-cyan-500"
                    style={{ width: `${Math.round(Number(info.trust) * 100)}%` }}
                  />
                </div>
                <div className="mt-1.5 flex flex-wrap gap-3 text-[11px] text-slate-400">
                  <span>Packets: {info.packet_count}</span>
                  <span>Delayed: {info.delayed_packet_count ?? 0}</span>
                  <span>Conflicts: {info.conflict_count}</span>
                  <span>Coverage: {info.coverage_fraction !== undefined ? `${(Number(info.coverage_fraction) * 100).toFixed(1)}%` : "—"}</span>
                  <span>Outliers: {(Number(info.outlier_rate) * 100).toFixed(1)}%</span>
                </div>
                <p className="mt-1 text-[11px] text-slate-300">
                  {(info.reasons ?? []).join(" ")}
                </p>
              </div>
            ))}
          </div>
        </SectionCard>

        <SectionCard
          title="Fused Weather & Wind Shifts"
          subtitle={
            weatherData?.shifts?.length
              ? `IDW station fusion · ${weatherData.shifts.length} wind shift(s) detected`
              : "IDW station fusion · No sharp wind shift detected up to this checkpoint"
          }
        >
          <div className="h-56 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={windSeries}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis dataKey="step" stroke="#94a3b8" fontSize={11} />
                <YAxis yAxisId="left" stroke="#38bdf8" fontSize={11} unit=" m/s" />
                <YAxis yAxisId="right" orientation="right" stroke="#f59e0b" fontSize={11} unit="°" />
                <Tooltip contentStyle={{ background: "#0f172a", border: "1px solid #334155" }} />
                <Legend wrapperStyle={{ fontSize: 11 }} />
                <Line yAxisId="left" type="monotone" dataKey="speed" name="Wind Speed (m/s)" stroke="#38bdf8" dot={false} />
                <Line yAxisId="right" type="monotone" dataKey="dir" name="From Dir (°)" stroke="#f59e0b" dot={false} />
              </LineChart>
            </ResponsiveContainer>
          </div>
          {weatherData?.shifts?.length > 0 && (
            <div className="mt-3 flex flex-wrap gap-2">
              {weatherData.shifts.map((sh: any, i: number) => (
                <span
                  key={i}
                  className="rounded border border-amber-500/40 bg-amber-950/40 px-2 py-1 text-[11px] text-amber-200"
                >
                  Step {sh.step}: {sh.from_deg}° → {sh.to_deg}° (Δ{sh.delta_deg}°)
                </span>
              ))}
            </div>
          )}
        </SectionCard>
      </div>

      {/* Block 3: Terrain-Aware Explainable Containment Plan */}
      <SectionCard
        title="Explainable Terrain-Aware Containment Plan (6 Units, A* Routing)"
        subtitle={`Trust-Aware + VoI expected saved: ${
          planData?.trust_aware?.expected_area_saved_cells ?? 0
        } [CI95 ${planData?.trust_aware?.expected_saved_ci95_low ?? 0}–${
          planData?.trust_aware?.expected_saved_ci95_high ?? 0
        }] vs No-Trust: ${
          planData?.no_trust_baseline?.posterior_expected_saved_cells ?? 0
        } cells${
          closedLoopData
            ? ` · Closed-loop CAL01 (+60m): ${closedLoopData.mean_saved_trust_vs_no_control_cells} vs ${closedLoopData.mean_saved_no_trust_vs_no_control_cells} cells saved (Δ ${closedLoopData.mean_gain_trust_vs_no_trust_cells >= 0 ? "+" : ""}${closedLoopData.mean_gain_trust_vs_no_trust_cells})`
            : ""
        }`}
      >
        {cooldownUnits.length > 0 && (
          <div className="mb-3 rounded-lg border border-amber-500/30 bg-amber-950/20 px-3 py-2 text-xs text-amber-200">
            <strong>Units in cooldown at step {checkpoint}:</strong>{" "}
            {cooldownUnits
              .map((u) => `${u.unit_id} (ready step ${u.ready_at_step}, ${u.remaining_cooldown_min} min left)`)
              .join(" · ")}
          </div>
        )}
        <div className="overflow-x-auto">
          <table className="w-full min-w-[780px] border-collapse text-left text-xs">
            <thead>
              <tr className="border-b border-slate-800 text-slate-400">
                <th className="py-2 pr-3">Unit</th>
                <th className="py-2 pr-3">Target</th>
                <th className="py-2 pr-3">Action</th>
                <th className="py-2 pr-3">Route / ETA</th>
                <th className="py-2 pr-3">Arr. Step</th>
                <th className="py-2 pr-3">Exp. Saved [95% CI]</th>
                <th className="py-2 pr-3">Cap Used</th>
                <th className="py-2 pr-3">P(burn) / H</th>
                <th className="py-2">Reason</th>
              </tr>
            </thead>
            <tbody>
              {(planData?.trust_aware?.assignments ?? []).map((a: any) => (
                <tr key={a.unit_id} className="border-b border-slate-800/60 text-slate-200">
                  <td className="py-2 pr-3 font-semibold">{a.unit_id}</td>
                  <td className="py-2 pr-3 font-mono text-cyan-300">{a.target_cell}</td>
                  <td className="py-2 pr-3">
                    <span className="rounded border border-slate-700 bg-slate-900 px-2 py-0.5 text-[11px]">
                      {a.action.replace(/_/g, " ")}
                    </span>
                  </td>
                  <td className="py-2 pr-3">
                    {((a.route_length_m ?? a.travel_m ?? 0) / 1000).toFixed(2)} km · {a.eta_min}m
                  </td>
                  <td className="py-2 pr-3">{a.arrival_step ?? "—"}</td>
                  <td className="py-2 pr-3 font-semibold text-emerald-300">
                    {a.expected_cells_saved} [{a.expected_saved_ci95_low ?? "—"}–{a.expected_saved_ci95_high ?? "—"}]
                  </td>
                  <td className="py-2 pr-3">
                    {a.allocated_cells}/{a.capacity_cells}
                  </td>
                  <td className="py-2 pr-3">
                    {a.p_burning} / {a.uncertainty_entropy}
                  </td>
                  <td className="py-2 text-[11px] text-slate-300">{a.reason ?? "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </SectionCard>

      {/* Block 4: Honest Skill Table & Collapsible Advanced Evaluation */}
      <SectionCard
        title="CAL01 Honest Skill Audit (Strict Temporal Holdout & LOCO)"
        subtitle="Lower Brier / ECE is better · Higher BSS / ROC-AUC / PR-AUC is better"
      >
        <div className="overflow-x-auto rounded-lg border border-slate-800 bg-[#080d16] p-3">
          <table className="w-full min-w-[680px] border-collapse text-left text-xs">
            <thead>
              <tr className="border-b border-slate-800 text-slate-400">
                <th className="py-1.5 pr-3">Target</th>
                <th className="py-1.5 pr-3">Strict (54–66) Brier [95% CI]</th>
                <th className="py-1.5 pr-3">Strict BSS</th>
                <th className="py-1.5 pr-3">Strict AUC / PR-AUC</th>
                <th className="py-1.5 pr-3">LOCO Brier</th>
                <th className="py-1.5">LOCO BSS</th>
              </tr>
            </thead>
            <tbody>
              {(["affected_now", "burning_now", "new_affected_3", "new_affected_6"] as const).map((t) => {
                const lo = evalData?.models?.full_calibrated_loco?.overall?.[t];
                const st = evalData?.strict_temporal?.models?.full_calibrated_strict?.overall?.[t];
                return (
                  <tr key={t} className="border-b border-slate-800/60 text-slate-200">
                    <td className="py-1.5 pr-3 font-mono">{t}</td>
                    <td className="py-1.5 pr-3">
                      {st
                        ? `${st.brier.toFixed(4)} ${
                            st.brier_ci95_low !== undefined
                              ? `[${st.brier_ci95_low.toFixed(4)}–${st.brier_ci95_high.toFixed(4)}]`
                              : ""
                          }`
                        : "—"}
                    </td>
                    <td className="py-1.5 pr-3 font-semibold text-cyan-300">
                      {st?.brier_skill_score !== undefined
                        ? `${st.brier_skill_score >= 0 ? "+" : ""}${st.brier_skill_score.toFixed(3)}`
                        : "—"}
                    </td>
                    <td className="py-1.5 pr-3">
                      {st ? `${st.roc_auc.toFixed(3)} / ${st.pr_auc.toFixed(3)}` : "—"}
                    </td>
                    <td className="py-1.5 pr-3">{lo?.brier?.toFixed(4) ?? "—"}</td>
                    <td className="py-1.5 font-semibold text-emerald-300">
                      {lo?.brier_skill_score !== undefined
                        ? `${lo.brier_skill_score >= 0 ? "+" : ""}${lo.brier_skill_score.toFixed(3)}`
                        : "—"}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>

        <details className="mt-3 rounded-lg border border-slate-800 bg-[#080d16] p-3">
          <summary className="cursor-pointer text-xs font-semibold text-slate-200">
            Advanced Charts: Baseline Comparison &amp; Reliability Curve
          </summary>
          <div className="mt-3 grid grid-cols-1 gap-4 lg:grid-cols-2">
            <div className="h-60 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={evalChartData} layout="vertical" margin={{ left: 20 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                  <XAxis type="number" stroke="#94a3b8" fontSize={11} />
                  <YAxis type="category" dataKey="name" stroke="#94a3b8" fontSize={11} width={140} />
                  <Tooltip contentStyle={{ background: "#0f172a", border: "1px solid #334155" }} />
                  <Bar dataKey="meanBrier" name="Mean Brier (lower is better)" fill="#10b981" radius={[0, 4, 4, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
            <div className="space-y-2">
              <div className="flex items-center justify-between gap-2">
                <span className="text-xs font-semibold text-slate-200">Reliability Curve (LOCO)</span>
                <select
                  value={selectedTarget}
                  onChange={(e) => setSelectedTarget(e.target.value as any)}
                  aria-label="Select target for reliability curve"
                  className="rounded border border-slate-700 bg-slate-900 px-2 py-1 text-xs text-slate-200"
                >
                  <option value="affected_now">affected_now</option>
                  <option value="burning_now">burning_now</option>
                  <option value="new_affected_3">new_affected_3</option>
                  <option value="new_affected_6">new_affected_6</option>
                </select>
              </div>
              <div className="h-52 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={reliabilityData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                    <XAxis dataKey="pred" stroke="#94a3b8" fontSize={11} domain={[0, 1]} />
                    <YAxis stroke="#94a3b8" fontSize={11} domain={[0, 1]} />
                    <Tooltip contentStyle={{ background: "#0f172a", border: "1px solid #334155" }} />
                    <Legend wrapperStyle={{ fontSize: 11 }} />
                    <Line type="monotone" dataKey="ideal" name="Perfect calibration" stroke="#64748b" strokeDasharray="4 4" dot={false} />
                    <Line type="monotone" dataKey="empirical" name="Empirical rate" stroke="#38bdf8" strokeWidth={2} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>
        </details>

        <details className="mt-2 rounded-lg border border-slate-800 bg-[#080d16] p-3">
          <summary className="cursor-pointer text-xs font-semibold text-slate-200">
            Data-Quality &amp; Cleaning Audit (Exact Counts)
          </summary>
          {qualityData && (
            <div className="mt-2 grid grid-cols-1 gap-2 text-xs text-slate-300 md:grid-cols-3">
              <div>
                <strong>terrain.csv:</strong> {qualityData.terrain?.raw_rows} → {qualityData.terrain?.clean_rows} rows (
                {qualityData.terrain?.duplicate_cells_removed} dup cells, {qualityData.terrain?.elevation_ft_converted_to_m} ft→m,{" "}
                {qualityData.terrain?.fuel_density_sentinels_fixed} -999 sentinels fixed)
              </div>
              <div>
                <strong>thermal_packets.csv:</strong> {qualityData.thermal_packets?.raw_rows} →{" "}
                {qualityData.thermal_packets?.clean_rows} rows (
                {qualityData.thermal_packets?.duplicate_packet_ids_removed} dup packet_ids,{" "}
                {qualityData.thermal_packets?.pct_converted_to_fraction} pct→frac,{" "}
                {qualityData.thermal_packets?.nan_values_dropped} NaNs dropped)
              </div>
              <div>
                <strong>weather_packets.csv:</strong> {qualityData.weather_packets?.raw_rows} →{" "}
                {qualityData.weather_packets?.clean_rows} rows (
                {qualityData.weather_packets?.kmh_converted_to_ms} km/h→m/s,{" "}
                {qualityData.weather_packets?.wind_deg_neg_sentinel_to_nan} &lt;0° sentinels→NaN,{" "}
                {qualityData.weather_packets?.wind_deg_over_360_wrapped} &gt;360° wrapped)
              </div>
            </div>
          )}
        </details>
      </SectionCard>
    </div>
  );
};

export default BlackoutPage;
