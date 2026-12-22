// @vitest-environment jsdom
import { render, screen, waitFor } from "@testing-library/react";
import { beforeAll, describe, expect, it, vi } from "vitest";
import { BlackoutPage } from "./BlackoutPage";

beforeAll(() => {
  if (typeof globalThis.ResizeObserver === "undefined") {
    globalThis.ResizeObserver = class {
      observe() {}
      unobserve() {}
      disconnect() {}
    } as unknown as typeof ResizeObserver;
  }
});

vi.mock("../context/AppContext", () => ({
  useApp: () => ({
    offlineDemoMode: true,
  }),
}));

describe("BlackoutPage", () => {
  it("renders synthetic benchmark banner, timeline, forecast comparison, coverage, sensor health, and explainable plan", async () => {
    render(<BlackoutPage />);
    expect(screen.getByText(/Synthetic benchmark/i)).toBeTruthy();
    expect(screen.getByRole("tab", { name: /CAL01/i })).toBeTruthy();
    expect(screen.getByRole("tab", { name: /BLIND01/i })).toBeTruthy();
    expect(screen.getByRole("tab", { name: /BLIND02/i })).toBeTruthy();
    await waitFor(() => {
      expect(screen.getByText(/Current Reconstructed State/i)).toBeTruthy();
      expect(screen.getByText(/New Spread \(\+30 min/i)).toBeTruthy();
      expect(screen.getByText(/New Spread \(\+60 min/i)).toBeTruthy();
      expect(screen.getByText(/Observation Coverage/i)).toBeTruthy();
      expect(screen.getByText(/Sensor Health & Online Trust/i)).toBeTruthy();
      expect(screen.getByText(/Explainable Terrain-Aware Containment Plan/i)).toBeTruthy();
      expect(screen.getByText(/Offline Snapshot/i)).toBeTruthy();
    });
  });
});
