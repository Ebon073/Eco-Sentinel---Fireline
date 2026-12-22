import React, { useEffect, useRef, useState } from "react";
import { Compass, Map as MapIcon, RotateCcw, ZoomIn, ZoomOut } from "lucide-react";
import { CellInspection, MapLayer, RiskMapData, SimulationFrame } from "../types";

interface Props {
  frame: SimulationFrame | null;
  riskMap: RiskMapData | null;
  layer: MapLayer;
  sizePx?: number;
  title?: string;
  showControls?: boolean;
  onSelectCell?: (cell: CellInspection | null) => void;
}

const CENTER_LAT = 11.41;
const CENTER_LON = 76.70;
const HALF_KM = 3.2;
const DLAT = HALF_KM / 111.32;
const DLON = HALF_KM / (111.32 * Math.cos((CENTER_LAT * Math.PI) / 180));
const MIN_LAT = CENTER_LAT - DLAT;
const MAX_LAT = CENTER_LAT + DLAT;
const MIN_LON = CENTER_LON - DLON;
const MAX_LON = CENTER_LON + DLON;

function cellToLatLon(r: number, c: number, n: number): { lat: number; lon: number } {
  const lat = MAX_LAT - ((r + 0.5) / n) * (MAX_LAT - MIN_LAT);
  const lon = MIN_LON + ((c + 0.5) / n) * (MAX_LON - MIN_LON);
  return { lat, lon };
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

const TACTICAL_FUEL_COLORS: Record<number, [number, number, number]> = {
  0: [42, 53, 72],
  1: [54, 83, 20],
  2: [31, 64, 40],
  3: [19, 46, 34],
  4: [62, 76, 94],
};

// Google-Terrain-inspired dark cartographic palette
const GIS_FUEL_COLORS: Record<number, [number, number, number]> = {
  0: [35, 92, 138], // river / water channel
  1: [74, 102, 54], // grassland
  2: [52, 82, 52],  // shrubland
  3: [30, 62, 42],  // dense forest canopy
  4: [84, 92, 108], // urban / built interface
};

function heatColor(v: number, palette: "ignition" | "propagation" | "vulnerability"): string {
  const t = Math.max(0, Math.min(1, v));
  if (t <= 0.02) return "#0b111c";
  if (palette === "ignition") {
    const r = Math.round(32 + 220 * Math.min(1, t * 1.35));
    const g = Math.round(165 * (1 - t * 0.55));
    const b = Math.round(45 * (1 - t));
    return `rgb(${r},${g},${b})`;
  }
  if (palette === "propagation") {
    const r = Math.round(25 + 228 * Math.min(1, t * 1.25));
    const g = Math.round(55 + 110 * (1 - Math.abs(t - 0.5) * 2));
    const b = Math.round(150 * (1 - t));
    return `rgb(${r},${g},${b})`;
  }
  const r = Math.round(65 + 185 * t);
  const g = Math.round(25 + 125 * Math.pow(t, 2));
  const b = Math.round(155 * (1 - t * 0.65));
  return `rgb(${r},${g},${b})`;
}

export const FireGridCanvas: React.FC<Props> = ({
  frame,
  riskMap,
  layer,
  sizePx = 512,
  title,
  showControls = true,
  onSelectCell,
}) => {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const [zoom, setZoom] = useState(1);
  const [offset, setOffset] = useState({ x: 0, y: 0 });
  const [gisMode, setGisMode] = useState(true);
  const [hoverInfo, setHoverInfo] = useState<{ r: number; c: number; lat: number; lon: number } | null>(null);
  const dragRef = useRef<{ active: boolean; sx: number; sy: number; ox: number; oy: number; moved: boolean }>({
    active: false,
    sx: 0,
    sy: 0,
    ox: 0,
    oy: 0,
    moved: false,
  });
  const [selected, setSelected] = useState<{ r: number; c: number } | null>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas || !frame) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const grid = frame.grid_state;
    const n = grid.length;
    const cellPx = sizePx / n;

    ctx.save();
    ctx.fillStyle = "#080d16";
    ctx.fillRect(0, 0, sizePx, sizePx);

    ctx.translate(offset.x, offset.y);
    ctx.scale(zoom, zoom);

    const fuelGrid = riskMap?.fuel_type;
    const elevGrid = riskMap?.elevation;
    const overlayGrid =
      layer === "ignition"
        ? riskMap?.ignition_probability
        : layer === "propagation"
        ? riskMap?.propagation_probability
        : layer === "vulnerability"
        ? riskMap?.vulnerability
        : null;

    for (let r = 0; r < n; r++) {
      for (let c = 0; c < n; c++) {
        const s = grid[r][c];
        if (overlayGrid && layer !== "fire") {
          ctx.fillStyle = heatColor(overlayGrid[r][c] ?? 0, layer);
        } else if (s === 0) {
          const fc = fuelGrid ? fuelGrid[r][c] : 2;
          const base = (gisMode ? GIS_FUEL_COLORS : TACTICAL_FUEL_COLORS)[fc] ?? [31, 64, 40];
          // Subtle NW hillshade relief when elevation data is available in GIS mode
          let shade = 1.0;
          if (gisMode && elevGrid && r > 0 && c > 0 && r < n - 1 && c < n - 1) {
            const dzdx = (elevGrid[r][c + 1] - elevGrid[r][c - 1]) / 200;
            const dzdy = (elevGrid[r + 1][c] - elevGrid[r - 1][c]) / 200;
            shade = Math.max(0.72, Math.min(1.28, 1.0 - dzdx * 0.9 - dzdy * 0.7));
          }
          const cr = Math.min(255, Math.round(base[0] * shade));
          const cg = Math.min(255, Math.round(base[1] * shade));
          const cb = Math.min(255, Math.round(base[2] * shade));
          ctx.fillStyle = `rgb(${cr},${cg},${cb})`;
        } else if (s === 1) {
          ctx.fillStyle = "#f97316";
        } else if (s === 2) {
          ctx.fillStyle = gisMode ? "#1c1917" : "#18202c";
        } else if (s === 3) {
          ctx.fillStyle = "#38bdf8";
        } else {
          ctx.fillStyle = gisMode ? "#25638f" : "#3b495c";
        }
        ctx.fillRect(c * cellPx, r * cellPx, cellPx + 0.25, cellPx + 0.25);

        // Topographic elevation contour accent every 25 m
        if (gisMode && layer === "fire" && elevGrid && s === 0 && r < n - 1 && c < n - 1) {
          const e0 = Math.floor(elevGrid[r][c] / 25);
          if (e0 !== Math.floor(elevGrid[r][c + 1] / 25) || e0 !== Math.floor(elevGrid[r + 1][c] / 25)) {
            ctx.fillStyle = "rgba(226, 232, 240, 0.14)";
            ctx.fillRect(c * cellPx, r * cellPx, cellPx + 0.25, cellPx + 0.25);
          }
        }
      }
    }

    // Active fire overlay on risk layers
    if (layer !== "fire") {
      ctx.fillStyle = "rgba(249, 115, 22, 0.85)";
      for (let r = 0; r < n; r++) {
        for (let c = 0; c < n; c++) {
          if (grid[r][c] === 1) {
            ctx.fillRect(c * cellPx, r * cellPx, cellPx + 0.25, cellPx + 0.25);
          }
        }
      }
    }

    // 1 km GIS graticule lines (every 10 cells)
    if (gisMode) {
      ctx.strokeStyle = "rgba(148, 163, 184, 0.16)";
      ctx.lineWidth = 0.8 / zoom;
      for (let k = 10; k < n; k += 10) {
        const pos = k * cellPx;
        ctx.beginPath();
        ctx.moveTo(pos, 0);
        ctx.lineTo(pos, sizePx);
        ctx.stroke();
        ctx.beginPath();
        ctx.moveTo(0, pos);
        ctx.lineTo(sizePx, pos);
        ctx.stroke();
      }
    }

    // Depots
    if (frame.depots && frame.depots.length > 0) {
      for (const d of frame.depots) {
        const dx = (d[1] + 0.5) * cellPx;
        const dy = (d[0] + 0.5) * cellPx;
        const s = Math.max(8, cellPx * 1.18);
        ctx.fillStyle = "#10b981";
        ctx.strokeStyle = "#ecfdf5";
        ctx.lineWidth = 1.2 / zoom;
        ctx.fillRect(dx - s / 2, dy - s / 2, s, s);
        ctx.strokeRect(dx - s / 2, dy - s / 2, s, s);
        ctx.fillStyle = "#022c22";
        ctx.font = `bold ${Math.max(6, 8 / Math.sqrt(zoom))}px sans-serif`;
        ctx.textAlign = "center";
        ctx.textBaseline = "middle";
        ctx.fillText("D", dx, dy);
      }
    }

    // Unit paths, targets & markers
    for (const u of frame.units) {
      if (u.path && u.path.length > 0) {
        ctx.strokeStyle =
          u.status === "RETURNING_TO_DEPOT"
            ? "rgba(16, 185, 129, 0.85)"
            : u.action_mode === "firebreak"
            ? "rgba(250, 204, 21, 0.85)"
            : "rgba(56, 189, 248, 0.75)";
        ctx.lineWidth = 1.6 / Math.sqrt(zoom);
        ctx.beginPath();
        ctx.moveTo((u.position[1] + 0.5) * cellPx, (u.position[0] + 0.5) * cellPx);
        for (const p of u.path) {
          ctx.lineTo((p[1] + 0.5) * cellPx, (p[0] + 0.5) * cellPx);
        }
        ctx.stroke();
      }

      if (u.target) {
        ctx.strokeStyle = u.action_mode === "firebreak" ? "#facc15" : "#38bdf8";
        ctx.lineWidth = 1.4 / Math.sqrt(zoom);
        const tx = (u.target[1] + 0.5) * cellPx;
        const ty = (u.target[0] + 0.5) * cellPx;
        ctx.strokeRect(tx - cellPx * 0.6, ty - cellPx * 0.6, cellPx * 1.2, cellPx * 1.2);
      }

      const ux = (u.position[1] + 0.5) * cellPx;
      const uy = (u.position[0] + 0.5) * cellPx;
      ctx.fillStyle =
        u.status === "OPERATING"
          ? "#22d3ee"
          : u.status === "REFILLING" || u.status === "RETURNING_TO_DEPOT"
          ? "#6ee7b7"
          : u.status === "UNAVAILABLE"
          ? "#64748b"
          : "#e0f2fe";
      ctx.strokeStyle = u.status === "REFILLING" ? "#059669" : "#0284c7";
      ctx.lineWidth = 1.8 / Math.sqrt(zoom);
      ctx.beginPath();
      ctx.arc(ux, uy, Math.max(4.5, cellPx * 0.72), 0, Math.PI * 2);
      ctx.fill();
      ctx.stroke();

      ctx.fillStyle = "#070b12";
      ctx.font = `bold ${Math.max(6, 8.5)}px sans-serif`;
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillText(u.id, ux, uy);
    }

    // Selected cell highlight
    if (selected) {
      ctx.strokeStyle = "#f8fafc";
      ctx.lineWidth = 1.6 / zoom;
      ctx.strokeRect(selected.c * cellPx, selected.r * cellPx, cellPx, cellPx);
    }

    ctx.restore();

    // Screen-space GIS overlays (Scale Bar, Compass Rose, Coord Label)
    if (gisMode) {
      // Scale bar (1 km = 10 cells * zoom)
      const barPx = 10 * cellPx * zoom;
      const clampedBar = Math.min(sizePx * 0.4, barPx);
      const barKm = (clampedBar / (cellPx * zoom)) * 0.1;
      ctx.fillStyle = "rgba(7, 11, 18, 0.78)";
      ctx.fillRect(10, sizePx - 30, clampedBar + 16, 20);
      ctx.strokeStyle = "#e2e8f0";
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.moveTo(18, sizePx - 16);
      ctx.lineTo(18 + clampedBar, sizePx - 16);
      ctx.moveTo(18, sizePx - 20);
      ctx.lineTo(18, sizePx - 16);
      ctx.moveTo(18 + clampedBar, sizePx - 20);
      ctx.lineTo(18 + clampedBar, sizePx - 16);
      ctx.stroke();
      ctx.fillStyle = "#e2e8f0";
      ctx.font = "bold 9px monospace";
      ctx.textAlign = "left";
      ctx.fillText(`${barKm.toFixed(barKm >= 1 ? 1 : 2)} km`, 18, sizePx - 22);

      // North arrow compass badge (top-right)
      ctx.fillStyle = "rgba(7, 11, 18, 0.78)";
      ctx.beginPath();
      ctx.arc(sizePx - 24, 24, 14, 0, Math.PI * 2);
      ctx.fill();
      ctx.strokeStyle = "rgba(148,163,184,0.4)";
      ctx.lineWidth = 1;
      ctx.stroke();
      ctx.fillStyle = "#f87171";
      ctx.beginPath();
      ctx.moveTo(sizePx - 24, 14);
      ctx.lineTo(sizePx - 28, 25);
      ctx.lineTo(sizePx - 20, 25);
      ctx.closePath();
      ctx.fill();
      ctx.fillStyle = "#e2e8f0";
      ctx.font = "bold 8px sans-serif";
      ctx.textAlign = "center";
      ctx.fillText("N", sizePx - 24, 33);

      // WGS84 bbox badge (top-left)
      ctx.fillStyle = "rgba(7, 11, 18, 0.78)";
      ctx.fillRect(10, 10, 152, 18);
      ctx.fillStyle = "#cbd5e1";
      ctx.font = "9px monospace";
      ctx.textAlign = "left";
      ctx.fillText(`${CENTER_LAT.toFixed(2)}°N ${CENTER_LON.toFixed(2)}°E · WGS84`, 16, 22);
    }
  }, [frame, riskMap, layer, sizePx, zoom, offset, selected, gisMode]);

  const handleWheel = (e: React.WheelEvent<HTMLCanvasElement>) => {
    e.preventDefault();
    const factor = e.deltaY < 0 ? 1.2 : 0.85;
    setZoom((z) => Math.max(1, Math.min(6, Number((z * factor).toFixed(2)))));
  };

  const getCellFromEvent = (e: React.MouseEvent<HTMLCanvasElement>) => {
    if (!frame || !canvasRef.current) return null;
    const rect = canvasRef.current.getBoundingClientRect();
    const scaleX = sizePx / rect.width;
    const scaleY = sizePx / rect.height;
    const cx = ((e.clientX - rect.left) * scaleX - offset.x) / zoom;
    const cy = ((e.clientY - rect.top) * scaleY - offset.y) / zoom;
    const n = frame.grid_state.length;
    const cellPx = sizePx / n;
    const c = Math.floor(cx / cellPx);
    const r = Math.floor(cy / cellPx);
    if (r >= 0 && r < n && c >= 0 && c < n) {
      return { r, c, n };
    }
    return null;
  };

  const handleMouseDown = (e: React.MouseEvent<HTMLCanvasElement>) => {
    dragRef.current = {
      active: true,
      sx: e.clientX,
      sy: e.clientY,
      ox: offset.x,
      oy: offset.y,
      moved: false,
    };
  };

  const handleMouseMove = (e: React.MouseEvent<HTMLCanvasElement>) => {
    const hit = getCellFromEvent(e);
    if (hit) {
      const { lat, lon } = cellToLatLon(hit.r, hit.c, hit.n);
      setHoverInfo({ r: hit.r, c: hit.c, lat, lon });
    } else {
      setHoverInfo(null);
    }
    if (!dragRef.current.active) return;
    const dx = e.clientX - dragRef.current.sx;
    const dy = e.clientY - dragRef.current.sy;
    if (Math.hypot(dx, dy) > 4) dragRef.current.moved = true;
    setOffset({ x: dragRef.current.ox + dx, y: dragRef.current.oy + dy });
  };

  const handleMouseUp = (e: React.MouseEvent<HTMLCanvasElement>) => {
    const wasDrag = dragRef.current.moved;
    dragRef.current.active = false;
    if (wasDrag || !frame) return;
    const hit = getCellFromEvent(e);
    if (hit) {
      const { r, c, n } = hit;
      const { lat, lon } = cellToLatLon(r, c, n);
      setSelected({ r, c });
      if (onSelectCell) {
        const s = frame.grid_state[r][c];
        const fuelCode = riskMap?.fuel_type?.[r]?.[c] ?? null;
        onSelectCell({
          row: r,
          col: c,
          lat,
          lon,
          state: s,
          stateLabel: STATE_LABELS[s] ?? "UNKNOWN",
          fuelCode,
          fuelLabel: fuelCode !== null ? FUEL_LABELS[fuelCode] ?? "UNKNOWN" : "N/A",
          elevationM: riskMap?.elevation?.[r]?.[c] ?? null,
          ignitionProb: riskMap?.ignition_probability?.[r]?.[c] ?? null,
          burnProb: riskMap?.propagation_probability?.[r]?.[c] ?? null,
          vulnerability: riskMap?.vulnerability?.[r]?.[c] ?? null,
        });
      }
    }
  };

  return (
    <div className="flex flex-col items-center gap-2">
      {(title || showControls) && (
        <div className="flex w-full flex-wrap items-center justify-between gap-2 px-1">
          <div className="text-xs font-semibold uppercase tracking-wider text-slate-400">
            {title ?? "64×64 GIS Terrain Grid · 100 m / cell"}
          </div>
          {showControls && (
            <div className="flex items-center gap-1">
              <button
                onClick={() => setGisMode((m) => !m)}
                className={`flex items-center gap-1 rounded border px-2 py-1 text-xs font-medium transition ${
                  gisMode
                    ? "border-emerald-500/40 bg-emerald-950/50 text-emerald-300"
                    : "border-slate-700/80 bg-slate-900 text-slate-300"
                }`}
                title="Toggle GIS topographic basemap vs flat tactical grid"
              >
                {gisMode ? <Compass className="h-3 w-3" /> : <MapIcon className="h-3 w-3" />}
                {gisMode ? "GIS Topo" : "Tactical"}
              </button>
              <button
                onClick={() => setZoom((z) => Math.min(6, Number((z * 1.25).toFixed(2))))}
                className="rounded border border-slate-700/80 bg-slate-900 p-1 text-slate-300 hover:bg-slate-800"
                title="Zoom in"
              >
                <ZoomIn className="h-3.5 w-3.5" />
              </button>
              <button
                onClick={() => setZoom((z) => Math.max(1, Number((z * 0.8).toFixed(2))))}
                className="rounded border border-slate-700/80 bg-slate-900 p-1 text-slate-300 hover:bg-slate-800"
                title="Zoom out"
              >
                <ZoomOut className="h-3.5 w-3.5" />
              </button>
              <button
                onClick={() => {
                  setZoom(1);
                  setOffset({ x: 0, y: 0 });
                }}
                className="rounded border border-slate-700/80 bg-slate-900 p-1 text-slate-300 hover:bg-slate-800"
                title="Reset view"
              >
                <RotateCcw className="h-3.5 w-3.5" />
              </button>
              <span className="ml-1 font-mono text-xs text-slate-500">{zoom.toFixed(1)}×</span>
            </div>
          )}
        </div>
      )}
      <canvas
        ref={canvasRef}
        role="img"
        aria-label={
          frame
            ? `64 by 64 wildfire simulation grid: ${frame.metrics.burning_cells} cells burning, ${frame.metrics.burned_cells} burned, ${frame.metrics.contained_cells} contained`
            : "64 by 64 wildfire simulation grid"
        }
        width={sizePx}
        height={sizePx}
        onWheel={handleWheel}
        onMouseDown={handleMouseDown}
        onMouseMove={handleMouseMove}
        onMouseUp={handleMouseUp}
        onMouseLeave={() => {
          dragRef.current.active = false;
          setHoverInfo(null);
        }}
        className="cursor-crosshair rounded-lg border border-[#1a2538] bg-[#080d16] shadow-inner"
        style={{ width: "100%", maxWidth: sizePx, height: "auto", aspectRatio: "1 / 1" }}
      />
      {hoverInfo && (
        <div className="font-mono text-xs text-slate-400">
          Cursor: ({hoverInfo.r}, {hoverInfo.c}) · {hoverInfo.lat.toFixed(5)}°N, {hoverInfo.lon.toFixed(5)}°E
        </div>
      )}
    </div>
  );
};
