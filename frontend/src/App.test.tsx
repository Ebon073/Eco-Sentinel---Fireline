// @vitest-environment jsdom
import React from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen } from "@testing-library/react";
import { AppProvider } from "./context/AppContext";
import UnitsAndStrategyPage from "./pages/UnitsAndStrategyPage";
import ResultsPage from "./pages/ResultsPage";
import ExperimentsPage from "./pages/ExperimentsPage";
import SystemPage from "./pages/SystemPage";
import AboutGuidePage from "./pages/AboutGuidePage";

afterEach(() => cleanup());

// Mock ResizeObserver for Recharts / Leaflet in jsdom
globalThis.ResizeObserver = class {
  observe() {}
  unobserve() {}
  disconnect() {}
};

// Mock fetch so AppProvider falls back cleanly to bundled offline demo snapshot
globalThis.fetch = vi.fn(() => Promise.reject(new Error("offline test"))) as any;

describe("ECO SENTINEL frontend page smoke tests", () => {
  it("renders UnitsAndStrategyPage with strategy cards", async () => {
    render(
      <AppProvider>
        <UnitsAndStrategyPage />
      </AppProvider>
    );
    expect(await screen.findByText(/Deployment Optimizer & Strategy Selection/i)).toBeTruthy();
    expect(screen.getAllByText(/Optimal Resource Allocation/i).length).toBeGreaterThan(0);
  });

  it("renders ResultsPage with plain-language verdict from demo benchmark", async () => {
    render(
      <AppProvider>
        <ResultsPage />
      </AppProvider>
    );
    expect(await screen.findByText(/Key Findings & Verdict/i)).toBeTruthy();
    expect(screen.getByText(/Plain-Language Verdict/i)).toBeTruthy();
  });

  it("renders ExperimentsPage with scenario laboratory", async () => {
    render(
      <AppProvider>
        <ExperimentsPage />
      </AppProvider>
    );
    expect(await screen.findByText(/Scenario Stress-Test Laboratory/i)).toBeTruthy();
    expect(screen.getAllByText(/Wind Shift \(90°\)/i).length).toBeGreaterThan(0);
  });

  it("renders SystemPage with dataset provenance", async () => {
    render(
      <AppProvider>
        <SystemPage />
      </AppProvider>
    );
    expect(await screen.findByText(/Platform Health & Connectivity/i)).toBeTruthy();
    expect(screen.getByText(/Dataset Provenance/i)).toBeTruthy();
  });

  it("renders AboutGuidePage with 3-step explanation and glossary", async () => {
    render(
      <AppProvider>
        <AboutGuidePage />
      </AppProvider>
    );
    expect(await screen.findByText(/How ECO SENTINEL Works/i)).toBeTruthy();
    expect(screen.getByText(/Glossary of Terms/i)).toBeTruthy();
  });
});
