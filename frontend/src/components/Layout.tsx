import React, { useState } from "react";
import {
  Activity,
  BarChart3,
  BookOpen,
  Compass,
  Cpu,
  Flame,
  FlaskConical,
  LayoutDashboard,
  Menu,
  Moon,
  PanelLeftClose,
  PanelLeftOpen,
  Radio,
  Sun,
  Truck,
  X,
} from "lucide-react";
import { useApp } from "../context/AppContext";
import { NavPage } from "../types";
import { strategyLabel, strategyShortLabel } from "../utils/labels";
import { InfoTooltip } from "./UiPrimitives";

const NAV_ITEMS: {
  id: NavPage;
  label: string;
  subtitle: string;
  icon: React.ComponentType<{ className?: string }>;
}[] = [
  { id: "command", label: "Command", subtitle: "Live map & playback", icon: LayoutDashboard },
  { id: "blackout", label: "Blackout", subtitle: "Partial observability", icon: Radio },
  { id: "units", label: "Units & Strategy", subtitle: "Fleet & optimizer", icon: Truck },
  { id: "results", label: "Results", subtitle: "Comparison & reports", icon: BarChart3 },
  { id: "experiments", label: "Experiments", subtitle: "Scenarios & history", icon: FlaskConical },
  { id: "system", label: "System", subtitle: "Data, ML & health", icon: Cpu },
  { id: "about", label: "Guide & Glossary", subtitle: "How it works", icon: BookOpen },
];

export const CommandLayout: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const {
    page,
    navigate,
    theme,
    toggleTheme,
    health,
    backendError,
    offlineDemoMode,
    selectedExp,
    currentFrame,
    setTourOpen,
  } = useApp();

  const [mobileOpen, setMobileOpen] = useState(false);
  const [collapsed, setCollapsed] = useState(false);

  const online = !!health && !backendError;
  const simTimeMin = currentFrame?.time_minutes ?? 0;
  const simStatus = currentFrame
    ? currentFrame.metrics.burning_cells === 0
      ? "CONTAINED"
      : "ACTIVE"
    : "IDLE";

  const activeNav = NAV_ITEMS.find((i) => i.id === page) ?? NAV_ITEMS[0];

  const renderSidebar = (isMobile: boolean) => {
    const isCollapsed = !isMobile && collapsed;
    return (
      <div className="flex h-full flex-col border-r border-[#1e2d45] bg-[#080d16]">
        <div
          className={`flex items-center border-b border-[#1e2d45] py-4 ${
            isCollapsed ? "justify-center px-2" : "justify-between px-4"
          }`}
        >
          <div className="flex min-w-0 items-center gap-3">
            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border border-orange-400/50 bg-gradient-to-br from-orange-500/30 to-red-600/20 text-orange-300 shadow-lg shadow-orange-950/50">
              <Flame className="h-5 w-5" />
            </div>
            {!isCollapsed && (
              <div className="min-w-0">
                <div className="truncate bg-gradient-to-r from-slate-100 via-orange-100 to-amber-200 bg-clip-text text-sm font-extrabold tracking-wider text-transparent">
                  ECO SENTINEL
                </div>
                <div className="truncate text-xs font-medium text-emerald-400">
                  The Fireline
                </div>
              </div>
            )}
          </div>
          {isMobile && (
            <button
              type="button"
              onClick={() => setMobileOpen(false)}
              className="rounded-md border border-slate-700 bg-slate-900 p-1.5 text-slate-200 hover:bg-slate-800"
              aria-label="Close navigation menu"
            >
              <X className="h-4 w-4" />
            </button>
          )}
        </div>

        <nav className="flex-1 space-y-1 overflow-y-auto px-2.5 py-4" aria-label="Primary Navigation">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active = page === item.id;
            return (
              <button
                type="button"
                key={item.id}
                onClick={() => {
                  navigate(item.id);
                  setMobileOpen(false);
                }}
                aria-current={active ? "page" : undefined}
                title={isCollapsed ? item.label : undefined}
                className={`relative flex w-full items-center rounded-lg py-2.5 text-left transition ${
                  isCollapsed ? "justify-center px-2" : "gap-3 px-3"
                } ${
                  active
                    ? "border border-emerald-500/40 bg-gradient-to-r from-emerald-950/60 to-cyan-950/30 text-emerald-200 shadow-sm"
                    : "border border-transparent text-slate-300 hover:bg-slate-900/70 hover:text-white"
                }`}
              >
                {active && !isCollapsed && (
                  <span className="absolute left-0 top-2 bottom-2 w-1 rounded-r bg-gradient-to-b from-emerald-400 to-cyan-400" />
                )}
                <Icon className={`h-4 w-4 shrink-0 ${active ? "text-emerald-400" : "text-slate-400"}`} />
                {!isCollapsed && (
                  <div className="min-w-0">
                    <div className="truncate text-sm font-medium">{item.label}</div>
                    <div className="truncate text-xs text-slate-400">{item.subtitle}</div>
                  </div>
                )}
              </button>
            );
          })}
        </nav>

        <div className="space-y-2 border-t border-[#1e2d45] px-3 py-3 text-xs">
          {!isCollapsed && (
            <button
              type="button"
              onClick={() => {
                setTourOpen(true);
                setMobileOpen(false);
              }}
              className="flex w-full items-center justify-center gap-2 rounded-lg border border-cyan-500/40 bg-gradient-to-r from-cyan-950/50 to-emerald-950/40 px-3 py-2 text-xs font-semibold text-cyan-200 transition hover:border-cyan-400/70 hover:from-cyan-900/50"
            >
              <Compass className="h-4 w-4" />
              Guided Demo (5 steps)
            </button>
          )}
          {!isMobile && (
            <button
              type="button"
              onClick={() => setCollapsed((c) => !c)}
              className="flex w-full items-center justify-center gap-2 rounded-md border border-slate-700 bg-slate-900/70 px-2 py-1.5 text-xs text-slate-300 transition hover:bg-slate-800"
              aria-label={isCollapsed ? "Expand sidebar" : "Collapse sidebar"}
            >
              {isCollapsed ? (
                <PanelLeftOpen className="h-4 w-4" />
              ) : (
                <>
                  <PanelLeftClose className="h-4 w-4" />
                  <span>Collapse</span>
                </>
              )}
            </button>
          )}
        </div>
      </div>
    );
  };

  return (
    <div className="flex h-screen w-full overflow-hidden">
      <aside
        className={`relative z-[1050] hidden h-full shrink-0 transition-[width] duration-200 lg:block ${
          collapsed ? "w-16" : "w-60"
        }`}
      >
        {renderSidebar(false)}
      </aside>

      {mobileOpen && (
        <div
          className="fixed inset-0 z-[1200] flex lg:hidden"
          role="dialog"
          aria-modal="true"
          aria-label="Navigation Drawer"
        >
          <div className="relative z-[1210] h-full w-64 max-w-[85vw] shrink-0 shadow-2xl">
            {renderSidebar(true)}
          </div>
          <button
            type="button"
            className="flex-1 bg-black/70 backdrop-blur-[1px]"
            onClick={() => setMobileOpen(false)}
            aria-label="Close navigation backdrop"
          />
        </div>
      )}

      <div className="flex h-full min-w-0 flex-1 flex-col overflow-hidden">
        <header className="relative z-[1100] flex shrink-0 flex-wrap items-center justify-between gap-2 border-b border-[#1e2d45] bg-[#080d16]/95 px-4 py-3 backdrop-blur">
          <div className="flex min-w-0 items-center gap-3">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              className="rounded border border-slate-700 bg-slate-900 p-1.5 text-slate-200 hover:bg-slate-800 lg:hidden"
              aria-label="Open navigation menu"
            >
              <Menu className="h-4 w-4" />
            </button>
            <div className="min-w-0">
              <div className="flex items-center gap-2 text-base font-semibold text-slate-100">
                <span>{activeNav.label}</span>
                <span className="hidden text-xs font-normal text-slate-400 sm:inline">
                  — {activeNav.subtitle}
                </span>
              </div>
              <div className="flex flex-wrap items-center gap-1.5 text-xs text-slate-300">
                {selectedExp ? (
                  <>
                    <span className="font-medium text-emerald-300" title={strategyLabel(selectedExp.strategy)}>
                      {strategyShortLabel(selectedExp.strategy)}
                    </span>
                    <span className="text-slate-500">·</span>
                    <span className="capitalize">{selectedExp.scenario.replace(/_/g, " ")}</span>
                    <span className="text-slate-500">·</span>
                    <span className="font-mono">seed {selectedExp.seed}</span>
                    <InfoTooltip
                      label="Run configuration details"
                      text={`Config hash #${selectedExp.config_hash.slice(0, 8)} ensures identical terrain, weather, and RNG streams across paired runs.`}
                    />
                  </>
                ) : (
                  <span>No simulation run selected</span>
                )}
              </div>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2 text-xs">
            <button
              type="button"
              onClick={toggleTheme}
              title={theme === "dark" ? "Switch to High-Contrast Light theme" : "Switch to Dark Command theme"}
              aria-label="Toggle high contrast theme"
              className="inline-flex items-center gap-1.5 rounded-md border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-slate-200 hover:bg-slate-800"
            >
              {theme === "dark" ? <Sun className="h-3.5 w-3.5 text-amber-300" /> : <Moon className="h-3.5 w-3.5 text-cyan-400" />}
              <span className="hidden sm:inline">{theme === "dark" ? "High Contrast" : "Dark Mode"}</span>
            </button>

            <span className="rounded-md border border-slate-700 bg-slate-900 px-2.5 py-1.5 font-mono text-slate-200">
              <Activity className="mr-1 inline h-3.5 w-3.5 text-cyan-400" />
              T+{simTimeMin}m
            </span>

            <span
              className={`inline-flex items-center gap-1.5 rounded-md border px-2.5 py-1.5 font-mono font-medium ${
                simStatus === "ACTIVE"
                  ? "border-orange-500/40 bg-orange-950/40 text-orange-300"
                  : "border-sky-500/40 bg-sky-950/40 text-sky-300"
              }`}
            >
              <span
                aria-hidden="true"
                className={`h-2 w-2 rounded-full ${
                  simStatus === "ACTIVE" ? "status-dot-pulse bg-orange-400" : "bg-sky-400"
                }`}
              />
              {simStatus}
            </span>

            <span
              className={`inline-flex items-center gap-1.5 rounded-md border px-2.5 py-1.5 font-mono ${
                online
                  ? "border-emerald-500/40 bg-emerald-950/40 text-emerald-300"
                  : offlineDemoMode
                  ? "border-amber-500/40 bg-amber-950/40 text-amber-300"
                  : "border-red-500/40 bg-red-950/40 text-red-300"
              }`}
            >
              <span
                aria-hidden="true"
                className={`h-2 w-2 rounded-full ${
                  online ? "status-dot-pulse bg-emerald-400" : offlineDemoMode ? "bg-amber-400" : "bg-red-400"
                }`}
              />
              {online ? `API ${health?.latencyMs ?? "—"}ms` : offlineDemoMode ? "DEMO SNAPSHOT" : "OFFLINE"}
            </span>
          </div>
        </header>

        {/* Single global data-limit notice (replaces repetitive per-page badges) */}
        <div className="flex shrink-0 flex-wrap items-center justify-between gap-2 border-b border-[#1e2d45] bg-[#0a111d] px-4 py-1.5 text-xs text-slate-300">
          <span>
            <strong className="text-amber-300">Simulation Mode</strong> · Synthetic 6.4 × 6.4 km terrain · Rule-based ignition risk (real historical records pending).
          </span>
          <button
            type="button"
            onClick={() => navigate("system")}
            className="text-xs font-medium text-cyan-300 underline-offset-2 hover:underline"
          >
            View Data &amp; Model Provenance →
          </button>
        </div>

        <main className="min-w-0 flex-1 overflow-x-hidden overflow-y-auto p-4 sm:p-5">
          <div className="mx-auto max-w-[1440px] space-y-4">{children}</div>
        </main>

        <footer className="flex shrink-0 flex-wrap items-center justify-between gap-2 border-t border-[#1e2d45] bg-[#080d16] px-4 py-2 text-xs text-slate-400">
          <span>ECO SENTINEL — The Fireline · Wildfire Simulation &amp; Resource Optimisation</span>
          <span className="font-mono">
            {selectedExp ? `hash #${selectedExp.config_hash.slice(0, 8)} · seed ${selectedExp.seed}` : "ready"} ·{" "}
            {new Date().toISOString().slice(0, 10)}
          </span>
        </footer>
      </div>
    </div>
  );
};
