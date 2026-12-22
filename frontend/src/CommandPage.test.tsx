// @vitest-environment jsdom
import React from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { AppProvider, parseHashPage } from "./context/AppContext";
import { CommandPage } from "./pages/CommandPage";
import { App } from "./App";

// Mock WildfireLeafletMap preserving basemap, overlay, fullscreen, and cell-selection controls
vi.mock("./components/WildfireLeafletMap", () => ({
  WildfireLeafletMap: ({ layer, onSelectCell, frame }: any) => {
    const [bm, setBm] = React.useState("satellite");
    const [full, setFull] = React.useState(false);
    const [overlays, setOverlays] = React.useState({
      grid: true,
      paths: true,
      units: true,
      depots: true,
    });
    return (
      <div
        data-testid="mock-leaflet-map"
        data-layer={layer}
        data-basemap={bm}
        data-fullscreen={String(full)}
        data-overlays={JSON.stringify(overlays)}
      >
        <div>
          {(["Offline Terrain", "Satellite", "Terrain", "Street"] as const).map((label) => (
            <button key={label} type="button" onClick={() => setBm(label.toLowerCase())}>
              {label}
            </button>
          ))}
          <button type="button" onClick={() => setOverlays((o) => ({ ...o, grid: !o.grid }))}>
            64×64 Grid
          </button>
          <button type="button" onClick={() => setOverlays((o) => ({ ...o, paths: !o.paths }))}>
            Unit Paths
          </button>
          <button type="button" onClick={() => setOverlays((o) => ({ ...o, units: !o.units }))}>
            Units
          </button>
          <button type="button" onClick={() => setOverlays((o) => ({ ...o, depots: !o.depots }))}>
            Depots
          </button>
          <button
            type="button"
            aria-label={full ? "Exit fullscreen map" : "Fullscreen map"}
            onClick={() => setFull((f) => !f)}
          >
            {full ? "Exit" : "Expand"}
          </button>
        </div>
        <span>Mock Map ({frame?.metrics?.burning_cells ?? 0} burning)</span>
        <button
          type="button"
          onClick={() =>
            onSelectCell?.({
              row: 31,
              col: 33,
              lat: 11.41,
              lon: 76.7,
              state: 1,
              stateLabel: "BURNING",
              fuelCode: 3,
              fuelLabel: "FOREST",
              elevationM: 245.5,
              ignitionProb: 0.62,
              burnProb: 0.78,
              vulnerability: 0.812,
            })
          }
        >
          Select Cell (31,33)
        </button>
      </div>
    );
  },
}));

globalThis.ResizeObserver = class {
  observe() {}
  unobserve() {}
  disconnect() {}
};

function makeFrame(step: number, burning: number, burnedArea: number) {
  return {
    schema_version: "1.0",
    experiment_id: "live_exp_001",
    step,
    time_minutes: step * 10,
    weather: {
      temperature_c: 32,
      humidity_pct: 30,
      wind_speed_mps: 5.5,
      wind_from_deg: 225,
      wind_to_deg: 45,
    },
    depots: [[8, 8]],
    grid_state: [
      [1, 0],
      [0, 0],
    ],
    units: [],
    metrics: {
      step,
      time_minutes: step * 10,
      burning_cells: burning,
      burned_cells: step * 2,
      contained_cells: step,
      unburned_cells: 4000,
      non_fuel_cells: 64,
      burned_area_km2: burnedArea,
      contained_area_km2: step * 0.01,
      active_units: 0,
      remaining_resources: 1200,
      total_capacity: 1200,
      resource_consumed: 0,
      total_travel_distance_m: 0,
    },
  };
}

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  window.location.hash = "";
  localStorage.clear();
});

describe("Hash routing & legacy route compatibility", () => {
  it("resolves all 6 primary hash routes", () => {
    expect(parseHashPage("#/command")).toBe("command");
    expect(parseHashPage("#/units")).toBe("units");
    expect(parseHashPage("#/results")).toBe("results");
    expect(parseHashPage("#/experiments")).toBe("experiments");
    expect(parseHashPage("#/system")).toBe("system");
    expect(parseHashPage("#/about")).toBe("about");
  });

  it("maps legacy 12-page routes to their consolidated destinations", () => {
    expect(parseHashPage("#/overview")).toBe("command");
    expect(parseHashPage("#/live-map")).toBe("command");
    expect(parseHashPage("#/simulation")).toBe("command");
    expect(parseHashPage("#/intelligence")).toBe("command");
    expect(parseHashPage("#/resources")).toBe("units");
    expect(parseHashPage("#/optimizer")).toBe("units");
    expect(parseHashPage("#/comparison")).toBe("results");
    expect(parseHashPage("#/analytics")).toBe("results");
    expect(parseHashPage("#/scenarios")).toBe("experiments");
    expect(parseHashPage("#/data-models")).toBe("system");
    expect(parseHashPage("#/health")).toBe("system");
  });

  it("falls back to command for invalid hash routes", () => {
    expect(parseHashPage("#/does-not-exist")).toBe("command");
    expect(parseHashPage("")).toBe("command");
  });
});

describe("CommandPage KPIs, map controls, playback & keyboard shortcuts", () => {
  it("renders KPIs, switches layers/basemaps/overlays/fullscreen, and opens Cell Inspector", async () => {
    globalThis.fetch = vi.fn(() => Promise.reject(new Error("offline test"))) as any;
    render(
      <AppProvider>
        <CommandPage />
      </AppProvider>
    );

    expect(await screen.findByText("5.60")).toBeTruthy();
    expect(screen.getByText("162")).toBeTruthy();
    expect(screen.getByText("108")).toBeTruthy();
    expect(screen.getByText("360")).toBeTruthy();

    const map = screen.getByTestId("mock-leaflet-map");
    expect(map.getAttribute("data-layer")).toBe("fire");
    expect(screen.getByText("Map Legend")).toBeTruthy();

    // All 4 basemaps
    for (const label of ["Offline Terrain", "Terrain", "Street", "Satellite"]) {
      fireEvent.click(screen.getByRole("button", { name: label }));
      expect(map.getAttribute("data-basemap")).toBe(label.toLowerCase());
    }

    // All 4 overlays toggle cleanly
    for (const label of ["64×64 Grid", "Unit Paths", "Units", "Depots"]) {
      fireEvent.click(screen.getByRole("button", { name: label }));
    }
    const ov = JSON.parse(map.getAttribute("data-overlays") ?? "{}");
    expect(ov).toEqual({ grid: false, paths: false, units: false, depots: false });

    // Fullscreen toggle
    fireEvent.click(screen.getByLabelText("Fullscreen map"));
    expect(map.getAttribute("data-fullscreen")).toBe("true");
    fireEvent.click(screen.getByLabelText("Exit fullscreen map"));
    expect(map.getAttribute("data-fullscreen")).toBe("false");

    // Layer switching
    fireEvent.click(screen.getByRole("button", { name: "Spread Forecast" }));
    expect(map.getAttribute("data-layer")).toBe("propagation");
    fireEvent.click(screen.getByRole("button", { name: "Ignition Risk" }));
    expect(map.getAttribute("data-layer")).toBe("ignition");

    // Cell selection & Cell Inspector drawer
    fireEvent.click(screen.getByRole("button", { name: "Select Cell (31,33)" }));
    expect(screen.getByLabelText("Cell Inspector Drawer")).toBeTruthy();
    expect(screen.getByText("Cell (31, 33)")).toBeTruthy();
    expect(screen.getByText("FOREST")).toBeTruthy();
    expect(screen.getByText("245.5 m")).toBeTruthy();
    expect(screen.getByText("0.812")).toBeTruthy();
    // Close drawer
    fireEvent.click(screen.getByLabelText("Close cell inspector"));
    expect(screen.queryByLabelText("Cell Inspector Drawer")).toBeNull();

    // Offline snapshot now bundles 13 real frames so playback & stepping work offline too!
    fireEvent.click(screen.getByTitle("Step backward"));
    expect(await screen.findByText(/11\/12/)).toBeTruthy();
    fireEvent.keyDown(window, { code: "Space" });
    expect(screen.getByTitle("Pause")).toBeTruthy();
    fireEvent.keyDown(window, { code: "Space" });
    expect(screen.getByTitle("Play")).toBeTruthy();
  });

  it("supports playback start/pause, step buttons, and keyboard shortcuts on live frames", async () => {
    const frames = [makeFrame(0, 4, 0.04), makeFrame(1, 9, 0.09), makeFrame(2, 15, 0.15)];
    globalThis.fetch = vi.fn((url: string) => {
      if (url.endsWith("/health")) {
        return Promise.resolve({ ok: true, json: () => Promise.resolve({ status: "ok", service: "eco", strategies: ["hungarian"], scenarios: ["normal"] }) });
      }
      if (url.endsWith("/experiments")) {
        return Promise.resolve({
          ok: true,
          json: () =>
            Promise.resolve({
              experiments: [
                {
                  experiment_id: "live_exp_001",
                  strategy: "hungarian",
                  seed: 42,
                  scenario: "normal",
                  num_units: 4,
                  duration_hours: 1,
                  frame_count: 3,
                  config_hash: "abc12345",
                  metrics: { final_burned_area_km2: 0.15, simulated_hours: 1, total_steps: 3 },
                },
              ],
            }),
        });
      }
      if (url.includes("/frames")) {
        return Promise.resolve({ ok: true, json: () => Promise.resolve({ experiment_id: "live_exp_001", frames }) });
      }
      return Promise.resolve({ ok: false, status: 404, text: () => Promise.resolve("not found") });
    }) as any;

    render(
      <AppProvider>
        <CommandPage />
      </AppProvider>
    );

    // Defaults to final frame (step 2 -> 0.15 km²)
    expect(await screen.findByText("0.15")).toBeTruthy();

    // Step backward button -> step 1 (0.09 km²)
    fireEvent.click(screen.getByTitle("Step backward"));
    expect(await screen.findByText("0.09")).toBeTruthy();

    // Keyboard ArrowLeft -> step 0 (0.04 km²)
    fireEvent.keyDown(window, { code: "ArrowLeft" });
    expect(await screen.findByText("0.04")).toBeTruthy();

    // Keyboard ArrowRight -> step 1 (0.09 km²)
    fireEvent.keyDown(window, { code: "ArrowRight" });
    expect(await screen.findByText("0.09")).toBeTruthy();

    // Step forward button -> step 2 (0.15 km²)
    fireEvent.click(screen.getByTitle("Step forward"));
    expect(await screen.findByText("0.15")).toBeTruthy();

    // Toggle Play / Pause via Space shortcut
    fireEvent.keyDown(window, { code: "Space" });
    expect(screen.getByTitle("Pause")).toBeTruthy();
    fireEvent.keyDown(window, { code: "Space" });
    expect(screen.getByTitle("Play")).toBeTruthy();
  });
});

describe("Offline demo mode & live reconnection recovery", () => {
  it("loads offline snapshot on failure and replaces it with live data upon Retry API", async () => {
    let online = false;
    const liveFrames = [makeFrame(0, 7, 1.23)];
    globalThis.fetch = vi.fn((url: string) => {
      if (!online) return Promise.reject(new Error("Connection refused"));
      if (url.endsWith("/health")) {
        return Promise.resolve({ ok: true, json: () => Promise.resolve({ status: "ok", service: "eco", strategies: ["hungarian"], scenarios: ["normal"] }) });
      }
      if (url.endsWith("/experiments")) {
        return Promise.resolve({
          ok: true,
          json: () =>
            Promise.resolve({
              experiments: [
                {
                  experiment_id: "live_exp_001",
                  strategy: "hungarian",
                  seed: 42,
                  scenario: "normal",
                  num_units: 4,
                  duration_hours: 1,
                  frame_count: 1,
                  config_hash: "livehash",
                  metrics: { final_burned_area_km2: 1.23, simulated_hours: 1, total_steps: 1 },
                },
              ],
            }),
        });
      }
      if (url.includes("/frames")) {
        return Promise.resolve({ ok: true, json: () => Promise.resolve({ experiment_id: "live_exp_001", frames: liveFrames }) });
      }
      return Promise.resolve({ ok: false, status: 404, text: () => Promise.resolve("not found") });
    }) as any;

    render(<App />);

    // Initially offline -> DEMO SNAPSHOT badge and banner clearly visible
    expect(await screen.findByText(/showing bundled offline demo snapshot/i)).toBeTruthy();
    expect(screen.getByText("DEMO SNAPSHOT")).toBeTruthy();

    // Backend recovers -> click Retry API
    online = true;
    fireEvent.click(screen.getByRole("button", { name: /Retry API/i }));

    // Snapshot banner disappears and live API badge replaces DEMO SNAPSHOT
    await waitFor(() => {
      expect(screen.queryByText("DEMO SNAPSHOT")).toBeNull();
    });
    expect(await screen.findByText(/API \d+ms/)).toBeTruthy();
  });
});
