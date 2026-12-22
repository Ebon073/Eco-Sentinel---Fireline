import React, { Suspense, lazy } from "react";
import { AlertCircle, RefreshCw } from "lucide-react";
import { CommandLayout } from "./components/Layout";
import { PageSkeleton, ToastContainer } from "./components/UiPrimitives";
import { AppProvider, useApp } from "./context/AppContext";
import { GuidedTourModal } from "./components/GuidedTourModal";

const CommandPage = lazy(() => import("./pages/CommandPage"));
const BlackoutPage = lazy(() => import("./pages/BlackoutPage"));
const UnitsAndStrategyPage = lazy(() => import("./pages/UnitsAndStrategyPage"));
const ResultsPage = lazy(() => import("./pages/ResultsPage"));
const ExperimentsPage = lazy(() => import("./pages/ExperimentsPage"));
const SystemPage = lazy(() => import("./pages/SystemPage"));
const AboutGuidePage = lazy(() => import("./pages/AboutGuidePage"));

const AppShell: React.FC = () => {
  const {
    page,
    loading,
    experiments,
    backendError,
    offlineDemoMode,
    loadBootstrap,
    toasts,
    dismissToast,
  } = useApp();

  return (
    <CommandLayout>
      {backendError && (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-amber-500/40 bg-amber-950/30 px-4 py-2.5 text-xs text-amber-200">
          <div className="flex items-center gap-2">
            <AlertCircle className="h-4 w-4 shrink-0" />
            <span>
              {offlineDemoMode
                ? `Backend unreachable (${backendError}) — showing bundled offline demo snapshot.`
                : backendError}
            </span>
          </div>
          <button
            type="button"
            onClick={loadBootstrap}
            className="inline-flex items-center gap-1 rounded border border-amber-500/40 px-2.5 py-1 text-xs hover:bg-amber-900/40"
          >
            <RefreshCw className="h-3.5 w-3.5" /> Retry API
          </button>
        </div>
      )}

      {loading && experiments.length === 0 ? (
        <PageSkeleton />
      ) : (
        <Suspense fallback={<PageSkeleton />}>
          {page === "command" && <CommandPage />}
          {page === "blackout" && <BlackoutPage />}
          {page === "units" && <UnitsAndStrategyPage />}
          {page === "results" && <ResultsPage />}
          {page === "experiments" && <ExperimentsPage />}
          {page === "system" && <SystemPage />}
          {page === "about" && <AboutGuidePage />}
        </Suspense>
      )}

      <GuidedTourModal />
      <ToastContainer toasts={toasts} onDismiss={dismissToast} />
    </CommandLayout>
  );
};

export function App() {
  return (
    <AppProvider>
      <AppShell />
    </AppProvider>
  );
}

export default App;
