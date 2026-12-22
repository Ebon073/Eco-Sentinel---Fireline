import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { ToastMessage } from "../components/UiPrimitives";
import { DEMO_BENCHMARK, DEMO_EXPERIMENT, DEMO_FRAMES } from "../data/demoFallback";
import { api } from "../services/api";
import {
  BenchmarkSummary,
  CellInspection,
  ExperimentSummary,
  HealthStatus,
  MapLayer,
  NavPage,
  RiskMapData,
  Scenario,
  ScenarioSuiteData,
  SimulationFrame,
  Strategy,
  UnitSweepData,
} from "../types";

const VALID_PAGES: NavPage[] = ["command", "blackout", "units", "results", "experiments", "system", "about"];

const LEGACY_ROUTE_ALIASES: Record<string, NavPage> = {
  overview: "command",
  "live-map": "command",
  simulation: "command",
  intelligence: "command",
  resources: "units",
  optimizer: "units",
  comparison: "results",
  analytics: "results",
  scenarios: "experiments",
  "data-models": "system",
  health: "system",
};

export function parseHashPage(hash?: string): NavPage {
  const raw = (hash ?? (typeof window !== "undefined" ? window.location.hash : "")).replace(/^#\/?/, "");
  if (VALID_PAGES.includes(raw as NavPage)) return raw as NavPage;
  if (raw in LEGACY_ROUTE_ALIASES) return LEGACY_ROUTE_ALIASES[raw];
  return "command";
}

interface AppContextValue {
  page: NavPage;
  navigate: (p: NavPage) => void;
  theme: "dark" | "high-contrast";
  toggleTheme: () => void;
  health: HealthStatus | null;
  backendError: string | null;
  offlineDemoMode: boolean;
  loading: boolean;
  running: boolean;
  runProgressPct: number;
  lastUpdated: string | null;

  experiments: ExperimentSummary[];
  selectedExpId: string;
  selectedExp: ExperimentSummary | null;
  setSelectedExpId: (id: string) => void;
  frames: SimulationFrame[];
  currentFrame: SimulationFrame | null;
  riskMap: RiskMapData | null;
  inspectedCell: CellInspection | null;
  setInspectedCell: (c: CellInspection | null) => void;

  benchmark: BenchmarkSummary | null;
  unitSweep: UnitSweepData | null;
  scenarioSuite: ScenarioSuiteData | null;
  mlReport: Record<string, any> | null;
  sensitivityData: Record<string, any> | null;

  layer: MapLayer;
  setLayer: (l: MapLayer) => void;
  step: number;
  setStep: React.Dispatch<React.SetStateAction<number>>;
  isPlaying: boolean;
  setIsPlaying: React.Dispatch<React.SetStateAction<boolean>>;
  speed: number;
  setSpeed: (s: number) => void;

  compareOpen: boolean;
  setCompareOpen: (open: boolean) => void;
  compareLeft: SimulationFrame[];
  compareRight: SimulationFrame[];
  compareLabels: [string, string];

  tourOpen: boolean;
  setTourOpen: (open: boolean) => void;

  toasts: ToastMessage[];
  addToast: (kind: ToastMessage["kind"], text: string) => void;
  dismissToast: (id: number) => void;

  loadBootstrap: () => Promise<void>;
  handleRunNew: (payload: {
    strategy: Strategy;
    seed: number;
    scenario: Scenario;
    num_units: number;
    duration_hours: number;
  }) => Promise<void>;
  handleLaunchSideBySide: (seed: number, scenario: Scenario, numUnits: number, hours: number) => Promise<void>;
}

const AppContext = createContext<AppContextValue | null>(null);

export const AppProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [page, setPage] = useState<NavPage>(() => parseHashPage());
  const [theme, setTheme] = useState<"dark" | "high-contrast">(() => {
    const saved = typeof localStorage !== "undefined" ? localStorage.getItem("eco_theme") : null;
    return saved === "high-contrast" ? "high-contrast" : "dark";
  });

  const [health, setHealth] = useState<HealthStatus | null>(null);
  const [backendError, setBackendError] = useState<string | null>(null);
  const [offlineDemoMode, setOfflineDemoMode] = useState(false);
  const [loading, setLoading] = useState(true);
  const [running, setRunning] = useState(false);
  const [runProgressPct, setRunProgressPct] = useState(0);
  const [lastUpdated, setLastUpdated] = useState<string | null>(null);

  const [experiments, setExperiments] = useState<ExperimentSummary[]>([]);
  const [selectedExpId, setSelectedExpIdState] = useState<string>(
    () => (typeof localStorage !== "undefined" ? localStorage.getItem("eco_selected_exp") ?? "" : "")
  );
  const [frames, setFrames] = useState<SimulationFrame[]>([]);
  const [riskMap, setRiskMap] = useState<RiskMapData | null>(null);
  const [inspectedCell, setInspectedCell] = useState<CellInspection | null>(null);

  const [benchmark, setBenchmark] = useState<BenchmarkSummary | null>(null);
  const [unitSweep, setUnitSweep] = useState<UnitSweepData | null>(null);
  const [scenarioSuite, setScenarioSuite] = useState<ScenarioSuiteData | null>(null);
  const [mlReport, setMlReport] = useState<Record<string, any> | null>(null);
  const [sensitivityData, setSensitivityData] = useState<Record<string, any> | null>(null);

  const [layer, setLayerState] = useState<MapLayer>(() => {
    const saved = typeof localStorage !== "undefined" ? localStorage.getItem("eco_layer") : null;
    return saved === "fire" || saved === "propagation" || saved === "vulnerability" || saved === "ignition"
      ? saved
      : "fire";
  });
  const [step, setStep] = useState(0);
  const [isPlaying, setIsPlaying] = useState(false);
  const [speed, setSpeedState] = useState<number>(() => {
    const saved = typeof localStorage !== "undefined" ? Number(localStorage.getItem("eco_speed")) : 2;
    return saved === 1 || saved === 2 || saved === 4 ? saved : 2;
  });

  const [compareOpen, setCompareOpen] = useState(false);
  const [compareLeft, setCompareLeft] = useState<SimulationFrame[]>([]);
  const [compareRight, setCompareRight] = useState<SimulationFrame[]>([]);
  const [compareLabels, setCompareLabels] = useState<[string, string]>([
    "Standard + Firebreaks",
    "Optimal Allocation",
  ]);
  const [tourOpen, setTourOpen] = useState(false);
  const [toasts, setToasts] = useState<ToastMessage[]>([]);

  const addToast = useCallback((kind: ToastMessage["kind"], text: string) => {
    const id = Date.now() + Math.floor(Math.random() * 1000);
    setToasts((prev) => [...prev.slice(-3), { id, kind, text }]);
    window.setTimeout(() => {
      setToasts((prev) => prev.filter((t) => t.id !== id));
    }, 4500);
  }, []);

  const dismissToast = useCallback((id: number) => {
    setToasts((prev) => prev.filter((t) => t.id !== id));
  }, []);

  const navigate = useCallback((p: NavPage) => {
    setPage(p);
    if (typeof window !== "undefined" && window.location.hash !== `#/${p}`) {
      window.location.hash = `#/${p}`;
    }
  }, []);

  const toggleTheme = useCallback(() => {
    setTheme((prev) => {
      const next = prev === "dark" ? "high-contrast" : "dark";
      localStorage.setItem("eco_theme", next);
      return next;
    });
  }, []);

  useEffect(() => {
    document.documentElement.classList.toggle("high-contrast", theme === "high-contrast");
  }, [theme]);

  useEffect(() => {
    const onHash = () => setPage(parseHashPage());
    window.addEventListener("hashchange", onHash);
    if (!window.location.hash) {
      window.location.hash = `#/${page}`;
    }
    return () => window.removeEventListener("hashchange", onHash);
  }, []);

  const setSelectedExpId = useCallback((id: string) => {
    setSelectedExpIdState(id);
    localStorage.setItem("eco_selected_exp", id);
  }, []);

  const setLayer = useCallback((l: MapLayer) => {
    setLayerState(l);
    localStorage.setItem("eco_layer", l);
  }, []);

  const setSpeed = useCallback((s: number) => {
    setSpeedState(s);
    localStorage.setItem("eco_speed", String(s));
  }, []);

  const loadBootstrap = useCallback(async () => {
    setLoading(true);
    try {
      const [h, expRes] = await Promise.all([api.health(), api.listExperiments()]);
      setHealth(h);
      setBackendError(null);
      setOfflineDemoMode(false);
      setLastUpdated(new Date().toLocaleTimeString());
      setExperiments(expRes.experiments);
      if (expRes.experiments.length > 0) {
        const exists = expRes.experiments.some((e) => e.experiment_id === selectedExpId);
        if (!selectedExpId || !exists) {
          const preferred =
            expRes.experiments.find((e) => e.strategy === "hungarian" && e.scenario === "normal") ??
            expRes.experiments[0];
          setSelectedExpId(preferred.experiment_id);
        }
      }
      api.getHeldoutBenchmark().then(setBenchmark).catch(() => {
        api.listBenchmarks().then((r) => {
          if (r.benchmarks.length > 0) setBenchmark(r.benchmarks[0]);
        }).catch(() => {});
      });
      api.getUnitSweep().then(setUnitSweep).catch(() => {});
      api.getScenarioSuite().then(setScenarioSuite).catch(() => {});
      api.getMlReport().then(setMlReport).catch(() => {});
      api.getSensitivityRobustness().then(setSensitivityData).catch(() => {});
    } catch (err: any) {
      setHealth(null);
      setBackendError(err?.message ?? "Backend API unreachable");
      // Activate bundled offline demo snapshot (real 13-frame replay + exact 100-seed stats)
      setOfflineDemoMode(true);
      setExperiments([DEMO_EXPERIMENT]);
      setSelectedExpId(DEMO_EXPERIMENT.experiment_id);
      setFrames(DEMO_FRAMES);
      setStep(Math.max(0, DEMO_FRAMES.length - 1));
      setBenchmark(DEMO_BENCHMARK);
    } finally {
      setLoading(false);
    }
  }, [selectedExpId, setSelectedExpId]);

  useEffect(() => {
    loadBootstrap();
  }, []);

  useEffect(() => {
    if (!selectedExpId || offlineDemoMode) return;
    setIsPlaying(false);
    setStep(0);
    setInspectedCell(null);
    Promise.all([
      api.getFrames(selectedExpId),
      api.getRiskMap(selectedExpId).catch(() => null),
    ])
      .then(([f, rm]) => {
        setFrames(f);
        setRiskMap(rm);
        setStep(Math.max(0, f.length - 1));
      })
      .catch((err) => setBackendError(err?.message ?? "Failed loading frames"));
  }, [selectedExpId, offlineDemoMode]);

  // Playback timer
  useEffect(() => {
    const activeFrames = compareOpen ? compareLeft : frames;
    if (!isPlaying || activeFrames.length === 0) return;
    const maxStep = activeFrames.length - 1;
    const timer = setInterval(() => {
      setStep((prev) => {
        if (prev >= maxStep) {
          setIsPlaying(false);
          return maxStep;
        }
        return prev + 1;
      });
    }, Math.max(40, 220 / speed));
    return () => clearInterval(timer);
  }, [isPlaying, frames.length, compareLeft.length, compareOpen, speed]);

  // Keyboard shortcuts for playback (Space = play/pause, Left/Right = step)
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const tag = (e.target as HTMLElement | null)?.tagName;
      if (tag === "INPUT" || tag === "SELECT" || tag === "TEXTAREA") return;
      const maxS = Math.max(0, (compareOpen ? compareLeft.length : frames.length) - 1);
      if (maxS === 0) return;
      if (e.code === "Space" && (page === "command" || compareOpen)) {
        e.preventDefault();
        setIsPlaying((p) => !p);
      } else if (e.code === "ArrowLeft" && (page === "command" || compareOpen)) {
        e.preventDefault();
        setIsPlaying(false);
        setStep((s) => Math.max(0, s - 1));
      } else if (e.code === "ArrowRight" && (page === "command" || compareOpen)) {
        e.preventDefault();
        setIsPlaying(false);
        setStep((s) => Math.min(maxS, s + 1));
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [page, compareOpen, frames.length, compareLeft.length]);

  // Simulated progress ticker while a backend run is executing
  useEffect(() => {
    if (!running) {
      setRunProgressPct(0);
      return;
    }
    setRunProgressPct(12);
    const id = window.setInterval(() => {
      setRunProgressPct((p) => (p < 90 ? p + 7 : p));
    }, 350);
    return () => window.clearInterval(id);
  }, [running]);

  const handleRunNew = async (payload: {
    strategy: Strategy;
    seed: number;
    scenario: Scenario;
    num_units: number;
    duration_hours: number;
  }) => {
    setRunning(true);
    setBackendError(null);
    try {
      const res = await api.createExperiment(payload);
      const list = await api.listExperiments();
      setExperiments(list.experiments);
      setSelectedExpId(res.experiment_id);
      navigate("command");
      addToast("success", `Simulation complete: ${payload.strategy} (${payload.scenario}, seed ${payload.seed})`);
    } catch (err: any) {
      const msg = err?.message ?? "Experiment failed";
      setBackendError(msg);
      addToast("error", msg);
    } finally {
      setRunning(false);
    }
  };

  const handleLaunchSideBySide = async (
    seed: number,
    scenario: Scenario,
    numUnits: number,
    hours: number
  ) => {
    setRunning(true);
    setBackendError(null);
    try {
      const [gRes, hRes] = await Promise.all([
        api.createExperiment({
          strategy: "greedy_firebreak",
          seed,
          scenario,
          num_units: numUnits,
          duration_hours: hours,
        }),
        api.createExperiment({
          strategy: "hungarian",
          seed,
          scenario,
          num_units: numUnits,
          duration_hours: hours,
        }),
      ]);
      const [gF, hF] = await Promise.all([
        api.getFrames(gRes.experiment_id),
        api.getFrames(hRes.experiment_id),
      ]);
      setCompareLeft(gF);
      setCompareRight(hF);
      setCompareLabels([
        `Standard + Firebreaks (seed ${seed})`,
        `Optimal Allocation (seed ${seed})`,
      ]);
      setCompareOpen(true);
      setStep(0);
      const prefersReducedMotion =
        typeof window !== "undefined" &&
        window.matchMedia?.("(prefers-reduced-motion: reduce)")?.matches;
      setIsPlaying(!prefersReducedMotion);
      const list = await api.listExperiments();
      setExperiments(list.experiments);
      addToast("success", `Side-by-side comparison launched (seed ${seed}, ${scenario})`);
    } catch (err: any) {
      const msg = err?.message ?? "Comparison failed";
      setBackendError(msg);
      addToast("error", msg);
    } finally {
      setRunning(false);
    }
  };

  const selectedExp = experiments.find((e) => e.experiment_id === selectedExpId) ?? null;
  const currentFrame = frames[Math.min(step, Math.max(0, frames.length - 1))] ?? null;

  return (
    <AppContext.Provider
      value={{
        page,
        navigate,
        theme,
        toggleTheme,
        health,
        backendError,
        offlineDemoMode,
        loading,
        running,
        runProgressPct,
        lastUpdated,
        experiments,
        selectedExpId,
        selectedExp,
        setSelectedExpId,
        frames,
        currentFrame,
        riskMap,
        inspectedCell,
        setInspectedCell,
        benchmark,
        unitSweep,
        scenarioSuite,
        mlReport,
        sensitivityData,
        layer,
        setLayer,
        step,
        setStep,
        isPlaying,
        setIsPlaying,
        speed,
        setSpeed,
        compareOpen,
        setCompareOpen,
        compareLeft,
        compareRight,
        compareLabels,
        tourOpen,
        setTourOpen,
        toasts,
        addToast,
        dismissToast,
        loadBootstrap,
        handleRunNew,
        handleLaunchSideBySide,
      }}
    >
      {children}
    </AppContext.Provider>
  );
};

export function useApp(): AppContextValue {
  const ctx = useContext(AppContext);
  if (!ctx) throw new Error("useApp must be used inside AppProvider");
  return ctx;
}
