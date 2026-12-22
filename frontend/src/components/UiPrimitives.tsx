import React from "react";
import { AlertCircle, CheckCircle2, Copy, Info, X } from "lucide-react";

export const InfoTooltip: React.FC<{
  text: string;
  label?: string;
  align?: "left" | "right";
}> = ({ text, label = "More information", align = "left" }) => (
  <span className="group relative inline-flex items-center">
    <button
      type="button"
      tabIndex={0}
      aria-label={label}
      className="inline-flex h-5 w-5 items-center justify-center rounded-full text-slate-400 transition hover:text-cyan-300 focus-visible:text-cyan-300"
    >
      <Info className="h-3.5 w-3.5" />
    </button>
    <span
      role="tooltip"
      className={`pointer-events-none invisible absolute bottom-full z-[1300] mb-1.5 w-64 rounded-md border border-slate-700 bg-[#0d1626] px-3 py-2 text-xs font-normal leading-snug text-slate-100 opacity-0 shadow-xl transition-opacity duration-150 group-hover:visible group-hover:opacity-100 group-focus-within:visible group-focus-within:opacity-100 ${
        align === "right" ? "right-0" : "left-1/2 -translate-x-1/2"
      }`}
    >
      {text}
    </span>
  </span>
);

export const KpiCard: React.FC<{
  label: string;
  value: string;
  unit?: string;
  hint?: string;
  tooltip?: string;
  icon?: React.ComponentType<{ className?: string }>;
  accentClass?: string;
}> = ({ label, value, unit, hint, tooltip, icon: Icon, accentClass = "text-slate-100" }) => (
  <div className="command-card-interactive relative overflow-hidden p-4">
    <span
      aria-hidden="true"
      className="pointer-events-none absolute inset-x-0 top-0 h-[2px] bg-gradient-to-r from-transparent via-cyan-400/50 to-transparent opacity-70"
    />
    <div className="flex items-center justify-between gap-2 text-xs font-medium text-slate-300">
      <span className="truncate">{label}</span>
      <span className="flex items-center gap-1">
        {tooltip && <InfoTooltip text={tooltip} label={label} align="right" />}
        {Icon && (
          <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg border border-slate-700/70 bg-slate-900/80">
            <Icon className={`h-3.5 w-3.5 ${accentClass}`} />
          </span>
        )}
      </span>
    </div>
    <div className={`mt-2 flex items-baseline gap-1.5 font-mono text-2xl font-bold tracking-tight tabular-nums ${accentClass}`}>
      <span>{value}</span>
      {unit && <span className="text-xs font-normal text-slate-400">{unit}</span>}
    </div>
    {hint && <div className="mt-1 truncate text-xs text-slate-400">{hint}</div>}
  </div>
);

export const SectionCard: React.FC<{
  title: string;
  subtitle?: string;
  action?: React.ReactNode;
  children: React.ReactNode;
  className?: string;
}> = ({ title, subtitle, action, children, className = "" }) => (
  <section className={`command-card p-4 sm:p-5 ${className}`}>
    <div className="mb-3.5 flex flex-wrap items-start justify-between gap-2 border-b border-slate-800/70 pb-3">
      <div>
        <h2 className="text-base font-semibold tracking-tight text-slate-100">{title}</h2>
        {subtitle && <p className="mt-0.5 text-xs text-slate-400">{subtitle}</p>}
      </div>
      {action}
    </div>
    {children}
  </section>
);

export const EmptyState: React.FC<{
  title: string;
  description: string;
  command?: string;
  action?: React.ReactNode;
}> = ({ title, description, command, action }) => (
  <div className="command-card flex flex-col items-center justify-center gap-2.5 p-6 text-center">
    <div className="flex h-10 w-10 items-center justify-center rounded-full border border-slate-700 bg-slate-900 text-slate-300">
      <Info className="h-5 w-5" />
    </div>
    <div className="text-sm font-semibold text-slate-100">{title}</div>
    <p className="max-w-lg text-xs leading-relaxed text-slate-300">{description}</p>
    {command && (
      <div className="mt-1 flex items-center gap-2 rounded border border-slate-700 bg-[#080d16] px-3 py-1.5 font-mono text-xs text-cyan-300">
        <span>{command}</span>
        <button
          type="button"
          onClick={() => navigator.clipboard?.writeText(command)}
          title="Copy command"
          aria-label="Copy command"
          className="rounded p-1 text-slate-400 hover:bg-slate-800 hover:text-white"
        >
          <Copy className="h-3.5 w-3.5" />
        </button>
      </div>
    )}
    {action && <div className="mt-1">{action}</div>}
  </div>
);

export const PageSkeleton: React.FC = () => (
  <div className="space-y-4 animate-pulse" aria-busy="true" aria-label="Loading view">
    <div className="grid grid-cols-2 gap-4 xl:grid-cols-4">
      {[0, 1, 2, 3].map((i) => (
        <div key={i} className="command-card h-24 bg-slate-900/60" />
      ))}
    </div>
    <div className="command-card h-80 bg-slate-900/60" />
  </div>
);

export interface ToastMessage {
  id: number;
  kind: "success" | "warning" | "error" | "info";
  text: string;
}

export const ToastContainer: React.FC<{
  toasts: ToastMessage[];
  onDismiss: (id: number) => void;
}> = ({ toasts, onDismiss }) => {
  if (toasts.length === 0) return null;
  return (
    <div
      aria-live="polite"
      className="pointer-events-none fixed bottom-4 right-4 z-[1400] flex max-w-sm flex-col gap-2"
    >
      {toasts.map((t) => {
        const cls =
          t.kind === "success"
            ? "border-emerald-500/40 bg-[#0b1b18]/95 text-emerald-200"
            : t.kind === "error"
            ? "border-red-500/40 bg-[#1f0d12]/95 text-red-200"
            : t.kind === "warning"
            ? "border-amber-500/40 bg-[#1d170b]/95 text-amber-200"
            : "border-cyan-500/40 bg-[#0b1726]/95 text-cyan-200";
        return (
          <div
            key={t.id}
            className={`pointer-events-auto flex items-center justify-between gap-2.5 rounded-lg border px-3.5 py-2.5 text-xs shadow-2xl backdrop-blur ${cls}`}
          >
            <div className="flex items-center gap-2">
              {t.kind === "success" ? (
                <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-400" />
              ) : (
                <AlertCircle className="h-4 w-4 shrink-0" />
              )}
              <span>{t.text}</span>
            </div>
            <button
              type="button"
              onClick={() => onDismiss(t.id)}
              aria-label="Dismiss notification"
              className="rounded p-0.5 text-slate-400 hover:bg-white/10 hover:text-white"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          </div>
        );
      })}
    </div>
  );
};
