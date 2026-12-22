import React, { useEffect, useMemo, useState } from "react";
import {
  CircleMarker,
  ImageOverlay,
  MapContainer,
  Polyline,
  Popup,
  Rectangle,
  ScaleControl,
  TileLayer,
  Tooltip as LeafletTooltip,
  useMap,
  useMapEvents,
} from "react-leaflet";
import type { LatLngBoundsExpression } from "leaflet";
import { Compass, Layers, Maximize2, Minimize2, Navigation } from "lucide-react";
import { CellInspection, MapLayer, RiskMapData, SimulationFrame } from "../types";
import { unitStatusLabel } from "../utils/labels";

// 6.4 km x 6.4 km simulation domain centred at 11.41°N, 76.70°E (Nilgiris reference frame)
const CENTER_LAT = 11.41;
const CENTER_LON = 76.70;
const HALF_KM = 3.2;
const DLAT = HALF_KM / 111.32;
const DLON = HALF_KM / (111.32 * Math.cos((CENTER_LAT * Math.PI) / 180));
const MIN_LAT = CENTER_LAT - DLAT;
const MAX_LAT = CENTER_LAT + DLAT;
const MIN_LON = CENTER_LON - DLON;
const MAX_LON = CENTER_LON + DLON;

const GRID_BOUNDS: LatLngBoundsExpression = [
  [MIN_LAT, MIN_LON],
  [MAX_LAT, MAX_LON],
];

function cellToLatLon(r: number, c: number, n: number): [number, number] {
  const lat = MAX_LAT - ((r + 0.5) / n) * (MAX_LAT - MIN_LAT);
  const lon = MIN_LON + ((c + 0.5) / n) * (MAX_LON - MIN_LON);
  return [lat, lon];
}

function cellBounds(r: number, c: number, n: number): LatLngBoundsExpression {
  const latHi = MAX_LAT - (r / n) * (MAX_LAT - MIN_LAT);
  const latLo = MAX_LAT - ((r + 1) / n) * (MAX_LAT - MIN_LAT);
  const lonLo = MIN_LON + (c / n) * (MAX_LON - MIN_LON);
  const lonHi = MIN_LON + ((c + 1) / n) * (MAX_LON - MIN_LON);
  return [
    [latLo, lonLo],
    [latHi, lonHi],
  ];
}

function latLonToCell(lat: number, lon: number, n: number): [number, number] | null {
  if (lat < MIN_LAT || lat > MAX_LAT || lon < MIN_LON || lon > MAX_LON) return null;
  const r = Math.min(n - 1, Math.max(0, Math.floor(((MAX_LAT - lat) / (MAX_LAT - MIN_LAT)) * n)));
  const c = Math.min(n - 1, Math.max(0, Math.floor(((lon - MIN_LON) / (MAX_LON - MIN_LON)) * n)));
  return [r, c];
}

const STATE_LABELS: Record<number, string> = {
  0: "UNBURNED",
  1: "BURNING",
  2: "BURNED",
  3: "CONTAINED",
  4: "NON_FUEL",
};

const FUEL_LABELS: Record<number, string> = {
  0: "NON_FUEL / WATER",
  1: "GRASS",
  2: "SHRUB",
  3: "FOREST",
  4: "URBAN_INTERFACE",
};

type Basemap = "offline" | "satellite" | "terrain" | "street";

const BASEMAPS: Record<Exclude<Basemap, "offline">, { label: string; url: string; attribution: string }> = {
  satellite: {
    label: "Satellite",
    url: "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
    attribution: "Tiles &copy; Esri &mdash; Source: Esri, Maxar, Earthstar Geographics",
  },
  terrain: {
    label: "Terrain",
    url: "https://{s}.tile.opentopomap.org/{z}/{x}/{y}.png",
    attribution: "&copy; OpenTopoMap (CC-BY-SA) &copy; OpenStreetMap contributors",
  },
  street: {
    label: "Street",
    url: "https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png",
    attribution: "&copy; OpenStreetMap contributors",
  },
};

function renderOfflineTerrainUrl(riskMap: RiskMapData | null, n: number): string {
  const scale = 6;
  const size = n * scale;
  const canvas = document.createElement("canvas");
  canvas.width = size;
  canvas.height = size;
  const ctx = canvas.getContext("2d");
  if (!ctx) return "";

  ctx.fillStyle = "#0b1320";
  ctx.fillRect(0, 0, size, size);

  const elev = riskMap?.elevation;
  const fuel = riskMap?.fuel_type;
  let minE = Infinity;
  let maxE = -Infinity;
  if (elev) {
    for (let r = 0; r < n; r++) {
      for (let c = 0; c < n; c++) {
        const v = elev[r]?.[c] ?? 0;
        if (v < minE) minE = v;
        if (v > maxE) maxE = v;
      }
    }
  }
  const span = Math.max(maxE - minE, 1);

  for (let r = 0; r < n; r++) {
    for (let c = 0; c < n; c++) {
      const f = fuel?.[r]?.[c] ?? 2;
      const eNorm = elev ? ((elev[r]?.[c] ?? minE) - minE) / span : 0.4;
      const shade = Math.round(eNorm * 28);
      if (f === 0) {
        ctx.fillStyle = `rgb(20, 48, 86)`; // Non-fuel / river
      } else if (f === 1) {
        ctx.fillStyle = `rgb(${38 + shade}, ${58 + shade}, ${28})`; // Grassland
      } else if (f === 2) {
        ctx.fillStyle = `rgb(${26 + shade}, ${52 + shade}, ${34})`; // Shrubland
      } else if (f === 3) {
        ctx.fillStyle = `rgb(${16 + shade}, ${44 + shade}, ${28})`; // Dense forest
      } else {
        ctx.fillStyle = `rgb(${54 + shade}, ${48 + shade}, ${44})`; // Urban interface
      }
      ctx.fillRect(c * scale, r * scale, scale, scale);
    }
  }
  return canvas.toDataURL("image/png");
}

function renderOverlayDataUrl(
  frame: SimulationFrame,
  riskMap: RiskMapData | null,
  layer: MapLayer,
  showGridLines: boolean
): string {
  const n = frame.grid_state.length;
  const scale = showGridLines ? 6 : 2;
  const size = n * scale;
  const canvas = document.createElement("canvas");
  canvas.width = size;
  canvas.height = size;
  const ctx = canvas.getContext("2d");
  if (!ctx) return "";

  const overlay =
    layer === "ignition"
      ? riskMap?.ignition_probability
      : layer === "propagation"
      ? riskMap?.propagation_probability
      : layer === "vulnerability"
      ? riskMap?.vulnerability
      : null;

  for (let r = 0; r < n; r++) {
    for (let c = 0; c < n; c++) {
      const s = frame.grid_state[r][c];
      let fill = "";
      if (layer !== "fire" && overlay) {
        const v = Math.max(0, Math.min(1, overlay[r][c] ?? 0));
        if (v > 0.08) {
          const alpha = Math.min(0.78, 0.15 + v * 0.65);
          if (layer === "ignition") {
            fill = `rgba(${Math.round(60 + 195 * v)}, ${Math.round(180 * (1 - v * 0.65))}, 35, ${alpha})`;
          } else if (layer === "propagation") {
            fill = `rgba(${Math.round(240)}, ${Math.round(165 * (1 - v))}, ${Math.round(40 * (1 - v))}, ${alpha})`;
          } else {
            fill = `rgba(${Math.round(130 + 125 * v)}, ${Math.round(40 + 110 * v * v)}, ${Math.round(190 * (1 - v * 0.6))}, ${alpha})`;
          }
        }
        if (s === 1) fill = "rgba(249, 115, 22, 0.92)";
      } else {
        if (s === 1) fill = "rgba(249, 115, 22, 0.88)";       // Active burning
        else if (s === 2) fill = "rgba(24, 24, 27, 0.72)";     // Burned scar
        else if (s === 3) fill = "rgba(56, 189, 248, 0.85)";   // Contained / firebreak
        else if (s === 4) fill = "rgba(59, 130, 246, 0.38)";   // River / non-fuel
      }
      if (fill) {
        ctx.fillStyle = fill;
        ctx.fillRect(c * scale, r * scale, scale, scale);
      }

      // Highlight fire perimeter edge on burning cells bordering unburned fuel
      if (s === 1) {
        const isEdge =
          (r > 0 && frame.grid_state[r - 1][c] === 0) ||
          (r < n - 1 && frame.grid_state[r + 1][c] === 0) ||
          (c > 0 && frame.grid_state[r][c - 1] === 0) ||
          (c < n - 1 && frame.grid_state[r][c + 1] === 0);
        if (isEdge) {
          ctx.fillStyle = "rgba(254, 240, 138, 0.9)";
          ctx.fillRect(c * scale, r * scale, scale, Math.max(1, scale * 0.35));
        }
      }
    }
  }

  if (showGridLines) {
    ctx.strokeStyle = "rgba(226, 232, 240, 0.14)";
    ctx.lineWidth = 0.75;
    for (let k = 0; k <= n; k += 8) {
      const p = k * scale;
      ctx.beginPath();
      ctx.moveTo(p, 0);
      ctx.lineTo(p, size);
      ctx.stroke();
      ctx.beginPath();
      ctx.moveTo(0, p);
      ctx.lineTo(size, p);
      ctx.stroke();
    }
  }

  return canvas.toDataURL("image/png");
}

const MapResizer: React.FC = () => {
  const map = useMap();
  useEffect(() => {
    const container = map.getContainer();
    const ro = new ResizeObserver(() => {
      map.invalidateSize({ animate: false });
    });
    ro.observe(container);
    const t = window.setTimeout(() => map.invalidateSize({ animate: false }), 250);
    return () => {
      ro.disconnect();
      window.clearTimeout(t);
    };
  }, [map]);
  return null;
};

const MapClickInspector: React.FC<{
  frame: SimulationFrame | null;
  riskMap: RiskMapData | null;
  onSelectCell?: (cell: CellInspection | null) => void;
  onHoverCell?: (info: { row: number; col: number; stateLabel: string } | null) => void;
  onZoomChange?: (zoom: number) => void;
}> = ({ frame, riskMap, onSelectCell, onHoverCell, onZoomChange }) => {
  const map = useMapEvents({
    zoomend() {
      onZoomChange?.(map.getZoom());
    },
    mousemove(e) {
      if (!frame || !onHoverCell) return;
      const n = frame.grid_state.length;
      const hit = latLonToCell(e.latlng.lat, e.latlng.lng, n);
      if (!hit) {
        onHoverCell(null);
        return;
      }
      const [r, c] = hit;
      const s = frame.grid_state[r][c];
      onHoverCell({ row: r, col: c, stateLabel: STATE_LABELS[s] ?? "UNKNOWN" });
    },
    mouseout() {
      onHoverCell?.(null);
    },
    click(e) {
      if (!frame || !onSelectCell) return;
      const n = frame.grid_state.length;
      const hit = latLonToCell(e.latlng.lat, e.latlng.lng, n);
      if (!hit) return;
      const [r, c] = hit;
      const s = frame.grid_state[r][c];
      const fuelCode = riskMap?.fuel_type?.[r]?.[c] ?? null;
      onSelectCell({
        row: r,
        col: c,
        lat: e.latlng.lat,
        lon: e.latlng.lng,
        state: s,
        stateLabel: STATE_LABELS[s] ?? "UNKNOWN",
        fuelCode,
        fuelLabel: fuelCode !== null ? FUEL_LABELS[fuelCode] ?? "UNKNOWN" : "N/A",
        elevationM: riskMap?.elevation?.[r]?.[c] ?? null,
        ignitionProb: riskMap?.ignition_probability?.[r]?.[c] ?? null,
        burnProb: riskMap?.propagation_probability?.[r]?.[c] ?? null,
        vulnerability: riskMap?.vulnerability?.[r]?.[c] ?? null,
      });
    },
  });
  return null;
};

interface Props {
  frame: SimulationFrame | null;
  riskMap: RiskMapData | null;
  layer: MapLayer;
  heightClass?: string;
  selectedCell?: CellInspection | null;
  ignitionOrigin?: [number, number] | null;
  onSelectCell?: (cell: CellInspection | null) => void;
}

export const WildfireLeafletMap: React.FC<Props> = ({
  frame,
  riskMap,
  layer,
  heightClass = "h-[520px]",
  selectedCell,
  ignitionOrigin,
  onSelectCell,
}) => {
  const [basemap, setBasemap] = useState<Basemap>(() =>
    typeof navigator !== "undefined" && navigator.onLine === false ? "offline" : "satellite"
  );
  const [tileError, setTileError] = useState(false);
  const [zoom, setZoom] = useState(13);
  const [fullscreen, setFullscreen] = useState(false);
  const [hoverInfo, setHoverInfo] = useState<{ row: number; col: number; stateLabel: string } | null>(null);
  const [showGrid, setShowGrid] = useState(true);
  const [showPaths, setShowPaths] = useState(true);
  const [showUnits, setShowUnits] = useState(true);
  const [showDepots, setShowDepots] = useState(true);

  const n = frame?.grid_state.length ?? 64;
  const offlineBaseUrl = useMemo(() => renderOfflineTerrainUrl(riskMap, n), [riskMap, n]);
  const overlayUrl = useMemo(() => {
    if (!frame) return "";
    return renderOverlayDataUrl(frame, riskMap, layer, showGrid);
  }, [frame, riskMap, layer, showGrid]);

  const activeBm = basemap === "offline" ? null : BASEMAPS[basemap];

  return (
    <div
      className={
        fullscreen
          ? "fixed inset-0 z-[1250] flex flex-col gap-2.5 bg-[#060a12] p-4"
          : "space-y-2.5"
      }
    >
      {/* Map toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
        <div className="flex flex-wrap items-center gap-1">
          {(["offline", "satellite", "terrain", "street"] as Basemap[]).map((bm) => (
            <button
              type="button"
              key={bm}
              onClick={() => {
                setTileError(false);
                setBasemap(bm);
              }}
              className={`rounded border px-2.5 py-1 font-medium transition ${
                basemap === bm
                  ? "border-emerald-500/50 bg-emerald-950/50 text-emerald-300"
                  : "border-slate-700/80 bg-slate-900 text-slate-300 hover:bg-slate-800"
              }`}
            >
              {bm === "offline" ? "Offline Terrain" : BASEMAPS[bm].label}
            </button>
          ))}
          {tileError && basemap !== "offline" && (
            <span className="ml-1 font-mono text-xs text-amber-300">
              Tiles unavailable offline — showing local terrain
            </span>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-1.5 text-xs">
          <span className="flex items-center gap-1 text-slate-500">
            <Layers className="h-3 w-3" /> Overlays:
          </span>
          {[
            { label: "64×64 Grid", on: showGrid, toggle: () => setShowGrid((v) => !v) },
            { label: "Unit Paths", on: showPaths, toggle: () => setShowPaths((v) => !v) },
            { label: "Units", on: showUnits, toggle: () => setShowUnits((v) => !v) },
            { label: "Depots", on: showDepots, toggle: () => setShowDepots((v) => !v) },
          ].map((o) => (
            <button
              type="button"
              key={o.label}
              onClick={o.toggle}
              className={`rounded border px-2 py-0.5 transition ${
                o.on
                  ? "border-cyan-500/40 bg-cyan-950/40 text-cyan-300"
                  : "border-slate-800 bg-slate-950 text-slate-500"
              }`}
            >
              {o.label}
            </button>
          ))}
          <button
            type="button"
            onClick={() => setFullscreen((f) => !f)}
            aria-label={fullscreen ? "Exit fullscreen map" : "Fullscreen map"}
            title={fullscreen ? "Exit fullscreen" : "Fullscreen map"}
            className="ml-1 inline-flex items-center gap-1 rounded border border-slate-700 bg-slate-900 px-2 py-0.5 text-slate-200 hover:bg-slate-800"
          >
            {fullscreen ? <Minimize2 className="h-3 w-3" /> : <Maximize2 className="h-3 w-3" />}
            <span>{fullscreen ? "Exit" : "Expand"}</span>
          </button>
        </div>
      </div>

      {/* Interactive Leaflet GIS container */}
      <div
        role="region"
        aria-label={
          frame
            ? `Wildfire map: ${frame.metrics.burning_cells} cells burning, ${frame.metrics.burned_cells} burned, ${frame.metrics.contained_cells} contained`
            : "Wildfire tactical map"
        }
        className={`relative w-full overflow-hidden rounded-lg border border-[#1a2538] ${
          fullscreen ? "flex-1" : heightClass
        }`}
      >
        <MapContainer
          center={[CENTER_LAT, CENTER_LON]}
          zoom={13}
          minZoom={8}
          maxZoom={18}
          className="h-full w-full bg-[#080d16]"
          scrollWheelZoom
        >
          {(basemap === "offline" || tileError) && offlineBaseUrl && (
            <ImageOverlay url={offlineBaseUrl} bounds={GRID_BOUNDS} opacity={0.95} zIndex={100} />
          )}
          {activeBm && !tileError && (
            <TileLayer
              url={activeBm.url}
              attribution={activeBm.attribution}
              eventHandlers={{
                tileerror: () => setTileError(true),
              }}
            />
          )}
          <ScaleControl position="bottomleft" imperial={false} />
          <MapResizer />
          <MapClickInspector
            frame={frame}
            riskMap={riskMap}
            onSelectCell={onSelectCell}
            onHoverCell={setHoverInfo}
            onZoomChange={setZoom}
          />

          {/* Simulation domain boundary (scales with zoom, transparent interior) */}
          <Rectangle
            bounds={GRID_BOUNDS}
            pathOptions={{
              color: "#38bdf8",
              opacity: zoom <= 10 ? 0.65 : 0.4,
              weight: Math.max(0.75, Math.min(2.0, (zoom - 7) * 0.25)),
              dashArray: "6 4",
              fill: false,
            }}
          />

          {/* Rasterised live simulation / risk heatmap overlay */}
          {overlayUrl && (
            <ImageOverlay url={overlayUrl} bounds={GRID_BOUNDS} opacity={0.88} zIndex={200} />
          )}

          {/* Selected cell highlight */}
          {selectedCell && (
            <Rectangle
              bounds={cellBounds(selectedCell.row, selectedCell.col, n)}
              pathOptions={{ color: "#22d3ee", weight: 2, fillColor: "#22d3ee", fillOpacity: 0.18 }}
            />
          )}

          {/* Ignition Origin marker */}
          {ignitionOrigin && (
            <CircleMarker
              center={cellToLatLon(ignitionOrigin[0], ignitionOrigin[1], n)}
              radius={Math.max(4, Math.min(8, (zoom - 7) * 1.1))}
              pathOptions={{ color: "#fef08a", weight: 2, fillColor: "#ef4444", fillOpacity: 0.9 }}
            >
              <LeafletTooltip direction="bottom" offset={[0, 6]} permanent={zoom >= 13}>
                <span className="font-mono text-xs font-semibold">Origin ({ignitionOrigin[0]}, {ignitionOrigin[1]})</span>
              </LeafletTooltip>
            </CircleMarker>
          )}

          {/* Water depots */}
          {showDepots &&
            frame?.depots?.map((d, i) => {
              const pos = cellToLatLon(d[0], d[1], n);
              const depotRadius = Math.max(2.5, Math.min(8, (zoom - 7) * 1.1));
              return (
                <CircleMarker
                  key={`depot-${i}`}
                  center={pos}
                  radius={depotRadius}
                  pathOptions={{ color: "#ecfdf5", weight: 2, fillColor: "#10b981", fillOpacity: 0.95 }}
                >
                  <LeafletTooltip direction="top" offset={[0, -6]} permanent={zoom >= 13}>
                    <span className="font-mono text-xs font-semibold">D{i + 1}</span>
                  </LeafletTooltip>
                  <Popup>
                    <div className="space-y-1 text-xs font-mono">
                      <div className="font-bold text-emerald-400">Water Depot D{i + 1}</div>
                      <div>Grid: ({d[0]}, {d[1]})</div>
                      <div>Lat/Lon: {pos[0].toFixed(4)}°N, {pos[1].toFixed(4)}°E</div>
                      <div className="text-xs text-slate-400">Simulated refill station</div>
                    </div>
                  </Popup>
                </CircleMarker>
              );
            })}

          {/* Unit movement paths */}
          {showPaths &&
            frame?.units.map((u) => {
              if (!u.path || u.path.length === 0) return null;
              const coords: [number, number][] = [
                cellToLatLon(u.position[0], u.position[1], n),
                ...u.path.map((p) => cellToLatLon(p[0], p[1], n)),
              ];
              const color =
                u.status === "RETURNING_TO_DEPOT"
                  ? "#10b981"
                  : u.action_mode === "firebreak"
                  ? "#facc15"
                  : "#38bdf8";
              return (
                <Polyline
                  key={`path-${u.id}`}
                  positions={coords}
                  pathOptions={{ color, weight: 2.5, opacity: 0.9, dashArray: u.action_mode === "firebreak" ? "5 4" : undefined }}
                />
              );
            })}

          {/* Firefighting unit markers */}
          {showUnits &&
            frame?.units.map((u) => {
              const pos = cellToLatLon(u.position[0], u.position[1], n);
              const unitRadius = Math.max(3, Math.min(9, (zoom - 7) * 1.25));
              const fill =
                u.status === "OPERATING"
                  ? "#22d3ee"
                  : u.status === "REFILLING" || u.status === "RETURNING_TO_DEPOT"
                  ? "#34d399"
                  : u.status === "UNAVAILABLE"
                  ? "#64748b"
                  : "#e0f2fe";
              return (
                <CircleMarker
                  key={`unit-${u.id}`}
                  center={pos}
                  radius={unitRadius}
                  pathOptions={{ color: "#0284c7", weight: 2.2, fillColor: fill, fillOpacity: 0.95 }}
                >
                  <LeafletTooltip direction="top" offset={[0, -6]} permanent={zoom >= 13}>
                    <span className="font-mono text-xs font-semibold">{u.id}</span>
                  </LeafletTooltip>
                  <Popup>
                    <div className="space-y-1 text-xs">
                      <div className="font-semibold text-cyan-300">
                        Unit {u.id} · {unitStatusLabel(u.status)}
                      </div>
                      <div className="font-mono text-xs text-slate-300">
                        Action: <span className="uppercase text-amber-300">{u.action_mode ?? "suppress"}</span>
                      </div>
                      <div className="font-mono text-xs text-slate-300">
                        Position: ({u.position[0]}, {u.position[1]})
                      </div>
                      <div className="font-mono text-xs text-slate-300">
                        Target: {u.target ? `(${u.target[0]}, ${u.target[1]})` : "None"}
                      </div>
                      <div className="font-mono text-xs text-slate-300">
                        Water: {u.remaining_resource.toFixed(0)} / {u.capacity.toFixed(0)}
                      </div>
                      <div className="font-mono text-xs text-slate-300">
                        Contained: {u.cells_contained} cells · Refills: {u.refill_count ?? 0}
                      </div>
                      <div className="font-mono text-xs text-slate-300">
                        Travel: {(u.total_distance_m / 1000).toFixed(2)} km
                      </div>
                    </div>
                  </Popup>
                </CircleMarker>
              );
            })}
        </MapContainer>

        {/* Floating Honest Provenance Badge */}
        <div className="pointer-events-none absolute left-12 top-3 z-[400] rounded border border-amber-500/40 bg-[#080d16]/85 px-2.5 py-1 font-mono text-xs text-amber-300 backdrop-blur">
          SIMULATION MODE — REFERENCE LOCATION ({CENTER_LAT.toFixed(2)}°N, {CENTER_LON.toFixed(2)}°E)
        </div>

        {/* Compact Hover Cell Readout */}
        {hoverInfo && (
          <div className="pointer-events-none absolute bottom-3 left-20 z-[400] rounded border border-slate-700 bg-[#080d16]/90 px-2.5 py-1 font-mono text-xs text-slate-200 backdrop-blur">
            Cell ({hoverInfo.row}, {hoverInfo.col}) · <span className="text-cyan-300">{hoverInfo.stateLabel}</span>
          </div>
        )}

        {/* Floating Compass & Directional Wind Vector Arrow */}
        {frame && (
          <div className="pointer-events-none absolute right-3 top-3 z-[400] flex items-center gap-2.5 rounded-lg border border-slate-700 bg-[#080d16]/90 px-3 py-1.5 font-mono text-xs text-slate-100 backdrop-blur">
            <span className="flex items-center gap-1 text-slate-300" title="North up">
              <Compass className="h-3.5 w-3.5 text-emerald-400" /> N
            </span>
            <span className="text-slate-600">|</span>
            <span className="flex items-center gap-1.5 text-cyan-300">
              <Navigation
                className="h-3.5 w-3.5 transition-transform"
                style={{ transform: `rotate(${frame.weather.wind_to_deg}deg)` }}
              />
              <span>
                {frame.weather.wind_speed_mps} m/s → {frame.weather.wind_to_deg}°
              </span>
            </span>
            <span className="hidden text-slate-400 sm:inline">
              · {frame.weather.temperature_c}°C · RH {frame.weather.humidity_pct}%
            </span>
          </div>
        )}
      </div>
    </div>
  );
};
