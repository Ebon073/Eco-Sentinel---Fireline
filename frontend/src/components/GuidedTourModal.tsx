import React, { useState } from "react";
import { Compass, X } from "lucide-react";
import { useApp } from "../context/AppContext";

export const GuidedTourModal: React.FC = () => {
  const { tourOpen, setTourOpen, navigate } = useApp();
  const [stepIdx, setStepIdx] = useState(0);

  if (!tourOpen) return null;

  const steps = [
    {
      title: "1. Watch the Active Wildfire (Command)",
      body: "Start on Command to see the 64 × 64 grid, directional wind vector, water depots, unit paths, and live step-by-step narration.",
      actionLabel: "Go to Command",
      target: "command" as const,
    },
    {
      title: "2. Partial Observability (The Blackout)",
      body: "Explore the 12th-hour bonus mission: noisy sensors with latency, wind shifts, online source trust, particle-filter state estimation, and CAL01 evaluation.",
      actionLabel: "Go to Blackout",
      target: "blackout" as const,
    },
    {
      title: "3. Choose Strategy & Fleet (Units & Strategy)",
      body: "Compare Optimal Allocation (Hungarian + A* + Monte Carlo firebreaks) against Standard + Firebreaks or Fast Response, then launch a run.",
      actionLabel: "Go to Units & Strategy",
      target: "units" as const,
    },
    {
      title: "4. Compare Side-by-Side (Results)",
      body: "Read the plain-language verdict across 100 paired seeds, launch a synchronized side-by-side comparison, or inspect trade-offs.",
      actionLabel: "Go to Results",
      target: "results" as const,
    },
    {
      title: "5. Verify Provenance (System)",
      body: "Inspect dataset provenance (synthetic vs real), ML pipeline diagnostics, and backend API health.",
      actionLabel: "Go to System",
      target: "system" as const,
    },
  ];

  const cur = steps[stepIdx];

  return (
    <div
      className="fixed inset-0 z-[1500] flex items-center justify-center bg-black/75 p-4 backdrop-blur-sm"
      role="dialog"
      aria-modal="true"
      aria-label="Guided Demo Tour"
    >
      <div className="command-card w-full max-w-md space-y-4 p-5 shadow-2xl">
        <div className="space-y-2 border-b border-slate-800 pb-3">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2 text-sm font-semibold text-cyan-300">
              <Compass className="h-4 w-4" />
              Guided Demo ({stepIdx + 1} / {steps.length})
            </div>
            <button
              type="button"
              onClick={() => setTourOpen(false)}
              aria-label="Close tour"
              className="rounded p-1 text-slate-400 hover:bg-slate-800 hover:text-white"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
          <div className="h-1 w-full overflow-hidden rounded-full bg-slate-800">
            <div
              className="h-full bg-gradient-to-r from-cyan-400 to-emerald-400 transition-all duration-200"
              style={{ width: `${Math.round(((stepIdx + 1) / steps.length) * 100)}%` }}
            />
          </div>
        </div>

        <div>
          <h3 className="text-base font-semibold text-slate-100">{cur.title}</h3>
          <p className="mt-1.5 text-sm leading-relaxed text-slate-300">{cur.body}</p>
        </div>

        <div className="flex items-center justify-between pt-2">
          <button
            type="button"
            onClick={() => {
              navigate(cur.target);
              setTourOpen(false);
            }}
            className="rounded-md border border-cyan-500/40 bg-cyan-950/40 px-3 py-1.5 text-xs font-medium text-cyan-200 hover:bg-cyan-900/50"
          >
            {cur.actionLabel}
          </button>
          <div className="flex gap-2">
            {stepIdx > 0 && (
              <button
                type="button"
                onClick={() => setStepIdx((i) => i - 1)}
                className="rounded-md border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs text-slate-200 hover:bg-slate-800"
              >
                Back
              </button>
            )}
            {stepIdx < steps.length - 1 ? (
              <button
                type="button"
                onClick={() => setStepIdx((i) => i + 1)}
                className="rounded-md bg-emerald-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-emerald-500"
              >
                Next
              </button>
            ) : (
              <button
                type="button"
                onClick={() => setTourOpen(false)}
                className="rounded-md bg-emerald-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-emerald-500"
              >
                Finish
              </button>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};
