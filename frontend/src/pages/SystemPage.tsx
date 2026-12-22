import React, { useState } from "react";
import { CheckCircle2, ChevronDown, ChevronUp, Cpu, Database, RefreshCw, ServerCrash } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { EmptyState, SectionCard } from "../components/UiPrimitives";
import { useApp } from "../context/AppContext";
import { statusBadgeClass } from "../utils/labels";

export const SystemPage: React.FC = () => {
  const { health, backendError, offlineDemoMode, experiments, benchmark, mlReport, riskMap, lastUpdated, loadBootstrap } =
    useApp();
  const [showAdvancedMl, setShowAdvancedMl] = useState(false);

  const online = !!health && !backendError;

  const healthCards = [
    {
      name: "System API Service",
      status: online ? ("Operational" as const) : offlineDemoMode ? ("Limited Data" as const) : ("Unavailable" as const),
      detail: online
        ? `Response time: ${health?.latencyMs ?? "—"} ms${lastUpdated ? ` · Last updated: ${lastUpdated}` : ""}`
        : offlineDemoMode
        ? "Offline demo snapshot active (backend unreachable)."
        : backendError ?? "Backend unreachable.",
    },
    {
      name: "Simulation Engine (64×64 CA)",
      status: online ? ("Operational" as const) : ("Unavailable" as const),
      detail: online ? "Ready to run cellular automaton wildfire simulations." : "Requires active backend.",
    },
    {
      name: "Benchmark & Registry",
      status: benchmark ? ("Operational" as const) : ("Pending Integration" as const),
      detail: `${experiments.length} saved run(s) · ${benchmark ? `${benchmark.trials}-seed benchmark loaded` : "No benchmark loaded"}.`,
    },
    {
      name: "Historical Datasets (datasets/raw/)",
      status: "Limited Data" as const,
      detail: "UNAVAILABLE — datasets/raw/ is empty. Simulation uses synthetic environmental layers.",
    },
  ];

  const provenanceLabel =
    mlReport?.data_provenance === "real_historical_data"
      ? "REAL DATA"
      : mlReport?.data_provenance === "synthetic_sample_verification"
      ? "SYNTHETIC DATA (PIPELINE VERIFICATION ONLY)"
      : "UNAVAILABLE";

  return (
    <div className="space-y-4">
      {/* 1. System Health & Connectivity */}
      <SectionCard
        title="Platform Health & Connectivity"
        subtitle="Live backend availability, simulation engine status, and dataset readiness"
        action={
          <button
            type="button"
            onClick={loadBootstrap}
            className="inline-flex items-center gap-1.5 rounded-md border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs text-slate-200 hover:bg-slate-800"
          >
            <RefreshCw className="h-3.5 w-3.5" /> Re-check Health
          </button>
        }
      >
        <div className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-4">
          {healthCards.map((c) => (
            <div key={c.name} className="rounded-lg border border-slate-800 bg-[#080d16] p-3.5 text-xs">
              <div className="flex items-center justify-between gap-2">
                <span className="font-semibold text-slate-100">{c.name}</span>
                {c.status === "Operational" ? (
                  <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-400" />
                ) : (
                  <ServerCrash className="h-4 w-4 shrink-0 text-amber-400" />
                )}
              </div>
              <div className="mt-1.5">
                <span className={`inline-block rounded border px-2 py-0.5 font-mono text-xs ${statusBadgeClass(c.status)}`}>
                  {c.status}
                </span>
              </div>
              <p className="mt-2 text-xs leading-relaxed text-slate-400">{c.detail}</p>
            </div>
          ))}
        </div>
      </SectionCard>

      {/* 2. Data Provenance & Environmental Layers */}
      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        <SectionCard
          title="Dataset Provenance"
          subtitle="Clear separation between real historical records and synthetic sample verification"
          action={
            <span className={`rounded border px-2 py-0.5 font-mono text-xs ${statusBadgeClass("Limited Data")}`}>
              SYNTHETIC DATA
            </span>
          }
        >
          <div className="space-y-2 text-xs">
            <p className="leading-relaxed text-slate-300">
              <Database className="mr-1.5 inline h-4 w-4 text-cyan-400" />
              No real-world historical wildfire files are present in <code className="text-slate-100">datasets/raw/</code>.
              Environmental layers currently use simulated data:
            </p>
            <div className="space-y-1.5 pt-1 font-mono text-xs">
              {Object.entries(
                riskMap?.provenance ?? {
                  elevation: "synthetic",
                  fuel_type: "synthetic",
                  fuel_moisture: "synthetic",
                  slope_deg: "derived",
                }
              ).map(([k, v]) => (
                <div key={k} className="flex items-center justify-between border-b border-slate-800/70 pb-1">
                  <span className="text-slate-300">{k}</span>
                  <span className={v.includes("synthetic") ? "text-amber-300" : "text-cyan-300"}>{v}</span>
                </div>
              ))}
            </div>
          </div>
        </SectionCard>

        <SectionCard
          title="Prediction Architecture"
          subtitle="Ignition risk, spread forecast, and resource allocation are strictly separated"
        >
          <div className="space-y-2.5 text-xs">
            <div className="rounded-lg border border-slate-800 bg-[#080d16] p-3">
              <div className="flex items-center justify-between">
                <span className="font-semibold text-slate-100">1. Ignition Risk Overlay</span>
                <span className="font-mono text-xs text-amber-300">Rule-Based Heuristic</span>
              </div>
              <p className="mt-1 text-slate-400">
                Estimates where a fire might start from dryness, fuel load, slope, and ambient weather.
              </p>
            </div>
            <div className="rounded-lg border border-slate-800 bg-[#080d16] p-3">
              <div className="flex items-center justify-between">
                <span className="font-semibold text-slate-100">2. Fire Spread Forecast</span>
                <span className="font-mono text-xs text-emerald-300">
                  Monte Carlo ({riskMap?.monte_carlo_runs ?? 12} runs)
                </span>
              </div>
              <p className="mt-1 text-slate-400">
                Simulates neighbour-to-neighbour spread from active fire cells using persistence weather (no future forecast leakage).
              </p>
            </div>
          </div>
        </SectionCard>
      </div>

      {/* 3. ML Pipeline Verification & Collapsible Advanced Diagnostics */}
      <SectionCard
        title="Ignition ML Model Comparison"
        subtitle={
          mlReport?.data_provenance === "synthetic_sample_verification"
            ? "Pipeline verification on synthetic sample data only — NOT real-world wildfire prediction accuracy."
            : "Spatial block cross-validation & chronological holdout metrics."
        }
        action={
          <div className="flex flex-wrap items-center gap-2">
            <span
              className={`rounded border px-2 py-0.5 font-mono text-xs ${statusBadgeClass(
                mlReport?.data_provenance === "real_historical_data"
                  ? "Operational"
                  : mlReport?.data_provenance === "synthetic_sample_verification"
                  ? "Limited Data"
                  : "Pending Integration"
              )}`}
            >
              {provenanceLabel}
            </span>
            {mlReport && (
              <button
                type="button"
                onClick={() => setShowAdvancedMl((v) => !v)}
                className="inline-flex items-center gap-1 rounded-md border border-slate-700 bg-slate-900 px-3 py-1 text-xs text-slate-200 hover:bg-slate-800"
              >
                {showAdvancedMl ? <ChevronUp className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
                {showAdvancedMl ? "Hide Curves & Ablation" : "Show Curves & Ablation"}
              </button>
            )}
          </div>
        }
      >
        {!mlReport ? (
          <EmptyState
            title="No ML Evaluation Report Found"
            description="Run the ML pipeline verification script on the synthetic sample dataset to inspect model comparisons, PR curves, and calibration."
            command="python backend/train_ignition_model.py --data datasets/sample/ignitions_sample.csv --time-col timestamp --cat-cols fuel_type --synthetic-verification --output results/metrics/ml_pipeline_verification.json"
          />
        ) : (
          <div className="space-y-4">
            <div className="overflow-x-auto">
              <table className="w-full text-left font-mono text-xs">
                <thead className="border-b border-slate-800 text-slate-400">
                  <tr>
                    <th className="py-2 pr-3">Model</th>
                    <th className="py-2 pr-3">ROC-AUC</th>
                    <th className="py-2 pr-3">PR-AUC</th>
                    <th className="py-2 pr-3">F1</th>
                    <th className="py-2 pr-3">Recall</th>
                    <th className="py-2 pr-3">Brier (Raw)</th>
                    <th className="py-2 pr-3">Threshold</th>
                    <th className="py-2">Train / Infer (ms)</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/60">
                  {[
                    { key: "dummy", name: "Dummy Classifier" },
                    { key: "logreg", name: "Logistic Regression" },
                    { key: "random_forest", name: "Random Forest" },
                    { key: "xgboost", name: "XGBoost" },
                  ].map((row) => {
                    const m = mlReport?.models?.[row.key]?.with_weather;
                    return (
                      <tr key={row.key}>
                        <td className="py-2 pr-3 font-sans font-semibold text-slate-100">
                          <Cpu className="mr-1.5 inline h-3.5 w-3.5 text-cyan-400" />
                          {row.name}
                        </td>
                        <td className="py-2 pr-3 text-cyan-300">{m?.roc_auc?.toFixed(4) ?? "—"}</td>
                        <td className="py-2 pr-3 text-sky-300">{m?.pr_auc?.toFixed(4) ?? "—"}</td>
                        <td className="py-2 pr-3 text-emerald-300">{m?.f1_score?.toFixed(3) ?? "—"}</td>
                        <td className="py-2 pr-3 text-amber-300">{m?.recall?.toFixed(3) ?? "—"}</td>
                        <td className="py-2 pr-3 text-slate-300">
                          {m?.brier_score?.toFixed(4) ?? "—"}
                          {m?.raw_brier_score !== undefined && m.calibrated ? ` (${m.raw_brier_score.toFixed(4)})` : ""}
                        </td>
                        <td className="py-2 pr-3 text-slate-300">{m?.threshold?.toFixed(2) ?? "—"}</td>
                        <td className="py-2 text-slate-400">
                          {m?.training_time_ms !== undefined ? `${m.training_time_ms.toFixed(0)} / ${(m.inference_time_ms ?? 0).toFixed(1)}` : "—"}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>

            {showAdvancedMl && mlReport?.models?.logreg?.with_weather?.pr_curve && (
              <div className="space-y-4 border-t border-slate-800 pt-4">
                <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
                  <div>
                    <h4 className="mb-2 text-xs font-semibold text-slate-300">Model Comparison</h4>
                    <div className="h-48 w-full">
                      <ResponsiveContainer width="100%" height="100%">
                        <BarChart
                          data={["dummy", "logreg", "random_forest", "xgboost"].map((k) => ({
                            model: k === "random_forest" ? "RF" : k === "logreg" ? "LogReg" : k === "xgboost" ? "XGB" : "Dummy",
                            roc: mlReport?.models?.[k]?.with_weather?.roc_auc ?? 0,
                            pr: mlReport?.models?.[k]?.with_weather?.pr_auc ?? 0,
                          }))}
                        >
                          <CartesianGrid strokeDasharray="3 3" stroke="#182233" />
                          <XAxis dataKey="model" stroke="#94a3b8" fontSize={12} />
                          <YAxis domain={[0, 1]} stroke="#94a3b8" fontSize={12} />
                          <Tooltip contentStyle={{ backgroundColor: "#0b111c", borderColor: "#1e293b", fontSize: 12 }} />
                          <Legend wrapperStyle={{ fontSize: 11 }} />
                          <Bar dataKey="roc" name="ROC-AUC" fill="#22d3ee" radius={[3, 3, 0, 0]} />
                          <Bar dataKey="pr" name="PR-AUC" fill="#10b981" radius={[3, 3, 0, 0]} />
                        </BarChart>
                      </ResponsiveContainer>
                    </div>
                  </div>
                  <div>
                    <h4 className="mb-2 text-xs font-semibold text-slate-300">Precision–Recall Curve</h4>
                    <div className="h-48 w-full">
                      <ResponsiveContainer width="100%" height="100%">
                        <LineChart
                          data={(mlReport.models.logreg.with_weather.pr_curve as any[]).map((pt: any, i: number) => ({
                            recall: pt.recall,
                            logreg: pt.precision,
                            rf: mlReport.models.random_forest?.with_weather?.pr_curve?.[i]?.precision ?? null,
                            xgb: mlReport.models.xgboost?.with_weather?.pr_curve?.[i]?.precision ?? null,
                          }))}
                        >
                          <CartesianGrid strokeDasharray="3 3" stroke="#182233" />
                          <XAxis dataKey="recall" type="number" domain={[0, 1]} stroke="#94a3b8" fontSize={12} />
                          <YAxis domain={[0, 1]} stroke="#94a3b8" fontSize={12} />
                          <Tooltip contentStyle={{ backgroundColor: "#0b111c", borderColor: "#1e293b", fontSize: 12 }} />
                          <Line type="monotone" dataKey="logreg" name="LogReg" stroke="#22d3ee" dot={false} strokeWidth={2} />
                          <Line type="monotone" dataKey="rf" name="RF" stroke="#f59e0b" dot={false} strokeWidth={2} />
                          <Line type="monotone" dataKey="xgb" name="XGB" stroke="#10b981" dot={false} strokeWidth={2} />
                        </LineChart>
                      </ResponsiveContainer>
                    </div>
                  </div>
                  <div>
                    <h4 className="mb-2 text-xs font-semibold text-slate-300">Calibration Curve</h4>
                    <div className="h-48 w-full">
                      <ResponsiveContainer width="100%" height="100%">
                        <LineChart
                          data={(mlReport.models.logreg.with_weather.calibration_curve as any[] ?? []).map((b: any) => ({
                            pred: b.mean_predicted,
                            obs: b.fraction_positives,
                          }))}
                        >
                          <CartesianGrid strokeDasharray="3 3" stroke="#182233" />
                          <XAxis dataKey="pred" type="number" domain={[0, 1]} stroke="#94a3b8" fontSize={12} />
                          <YAxis domain={[0, 1]} stroke="#94a3b8" fontSize={12} />
                          <Tooltip contentStyle={{ backgroundColor: "#0b111c", borderColor: "#1e293b", fontSize: 12 }} />
                          <ReferenceLine segment={[{ x: 0, y: 0 }, { x: 1, y: 1 }]} stroke="#64748b" strokeDasharray="4 4" />
                          <Line type="monotone" dataKey="obs" name="Observed (LogReg)" stroke="#38bdf8" strokeWidth={2} dot={{ r: 3 }} />
                        </LineChart>
                      </ResponsiveContainer>
                    </div>
                  </div>
                </div>

                {mlReport.feature_ablation && (
                  <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 font-mono text-xs">
                    {Object.entries(mlReport.feature_ablation).map(([subset, vals]: [string, any]) => (
                      <div key={subset} className="rounded-lg border border-slate-800 bg-[#080d16] p-3">
                        <div className="font-sans text-xs font-semibold uppercase text-slate-300">{subset.replace(/_/g, " ")}</div>
                        <div className="mt-1 text-cyan-300">ROC-AUC: {vals?.roc_auc?.toFixed(4) ?? "—"}</div>
                        <div className="text-sky-300">PR-AUC: {vals?.pr_auc?.toFixed(4) ?? "—"}</div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}
          </div>
        )}
      </SectionCard>
    </div>
  );
};

export default SystemPage;
