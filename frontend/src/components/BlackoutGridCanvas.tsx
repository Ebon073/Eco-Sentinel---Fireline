import React, { useEffect, useRef } from "react";

export type BlackoutCanvasMode = "raw_obs" | "state" | "entropy" | "forecast" | "coverage";

interface ConflictCell {
  row: number;
  col: number;
  delta?: number;
}

interface BlackoutGridCanvasProps {
  title: string;
  subtitle?: string;
  mode: BlackoutCanvasMode;
  grid?: number[][];
  affectedGrid?: number[][];
  rawCells?: [number, number, string, number, number][]; // [r, c, source_id, thermal_frac, age]
  conflictCells?: ConflictCell[];
  highlightConflicts?: boolean;
  truthGrid?: number[][] | null;
  showTruthOverlay?: boolean;
  colorBlindSafe?: boolean;
  ariaLabel: string;
}

const SOURCE_COLORS: Record<string, string> = {
  DRONE_A: "#38bdf8",
  DRONE_B: "#f472b6",
  GROUND_A: "#a3e635",
  SAT_A: "#fbbf24",
};

const SOURCE_COLORS_CB: Record<string, string> = {
  DRONE_A: "#0072B2",
  DRONE_B: "#CC79A7",
  GROUND_A: "#E69F00",
  SAT_A: "#56B4E9",
};

function lerpRgb(c1: [number, number, number], c2: [number, number, number], t: number): string {
  const k = Math.max(0, Math.min(1, t));
  const r = Math.round(c1[0] + (c2[0] - c1[0]) * k);
  const g = Math.round(c1[1] + (c2[1] - c1[1]) * k);
  const b = Math.round(c1[2] + (c2[2] - c1[2]) * k);
  return `rgb(${r},${g},${b})`;
}

export const BlackoutGridCanvas: React.FC<BlackoutGridCanvasProps> = ({
  title,
  subtitle,
  mode,
  grid,
  affectedGrid,
  rawCells,
  conflictCells,
  highlightConflicts = false,
  truthGrid,
  showTruthOverlay = false,
  colorBlindSafe = false,
  ariaLabel,
}) => {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const N = 64;
    const cellPx = 4;
    const size = N * cellPx;
    if (canvas.width !== size || canvas.height !== size) {
      canvas.width = size;
      canvas.height = size;
    }

    ctx.fillStyle = mode === "raw_obs" || mode === "coverage" ? "#0f172a" : "#0b1220";
    ctx.fillRect(0, 0, size, size);

    if (mode === "raw_obs") {
      ctx.strokeStyle = "rgba(100,116,139,0.16)";
      ctx.lineWidth = 1;
      for (let i = -size; i < size * 2; i += 10) {
        ctx.beginPath();
        ctx.moveTo(i, 0);
        ctx.lineTo(i + size, size);
        ctx.stroke();
      }
      const palette = colorBlindSafe ? SOURCE_COLORS_CB : SOURCE_COLORS;
      for (const [r, c, src, val] of rawCells ?? []) {
        const base = palette[src] ?? "#94a3b8";
        ctx.globalAlpha = 0.35 + 0.65 * Math.min(1, Math.max(0.15, val));
        ctx.fillStyle = base;
        ctx.fillRect(c * cellPx, r * cellPx, cellPx, cellPx);
      }
      ctx.globalAlpha = 1;
    } else if (mode === "coverage" && grid) {
      // Hatched = missing coverage; solid teal/blue = covered
      ctx.strokeStyle = "rgba(148,163,184,0.22)";
      ctx.lineWidth = 1;
      for (let i = -size; i < size * 2; i += 8) {
        ctx.beginPath();
        ctx.moveTo(i, 0);
        ctx.lineTo(i + size, size);
        ctx.stroke();
      }
      for (let r = 0; r < N; r++) {
        for (let c = 0; c < N; c++) {
          if ((grid[r]?.[c] ?? 0) > 0.5) {
            ctx.fillStyle = colorBlindSafe ? "#0072B2" : "#0d9488";
            ctx.fillRect(c * cellPx, r * cellPx, cellPx, cellPx);
          }
        }
      }
    } else if (grid) {
      for (let r = 0; r < N; r++) {
        const row = grid[r];
        if (!row) continue;
        for (let c = 0; c < N; c++) {
          const v = Math.max(0, Math.min(1, row[c] ?? 0));
          if (mode === "state") {
            const aff = affectedGrid?.[r]?.[c] ?? 0;
            if (v > 0.08) {
              ctx.fillStyle = colorBlindSafe
                ? lerpRgb([230, 159, 0], [213, 94, 0], v)
                : lerpRgb([245, 158, 11], [239, 68, 68], v);
              ctx.fillRect(c * cellPx, r * cellPx, cellPx, cellPx);
            } else if (aff > 0.15) {
              ctx.fillStyle = lerpRgb([30, 41, 59], [100, 116, 139], aff * 0.7);
              ctx.fillRect(c * cellPx, r * cellPx, cellPx, cellPx);
            }
          } else if (mode === "entropy") {
            if (v > 0.03) {
              ctx.fillStyle = colorBlindSafe
                ? lerpRgb([15, 23, 42], [86, 180, 233], v)
                : lerpRgb([30, 27, 75], [192, 132, 252], v);
              ctx.fillRect(c * cellPx, r * cellPx, cellPx, cellPx);
            }
          } else if (mode === "forecast") {
            if (v > 0.02) {
              ctx.fillStyle = colorBlindSafe
                ? lerpRgb([12, 74, 110], [240, 228, 66], v)
                : lerpRgb([17, 94, 89], [250, 204, 21], v);
              ctx.fillRect(c * cellPx, r * cellPx, cellPx, cellPx);
            }
          }
        }
      }
    }

    // Highlight inter-source conflict cells with high-contrast ring
    if (highlightConflicts && conflictCells && conflictCells.length > 0) {
      ctx.strokeStyle = colorBlindSafe ? "#F0E442" : "#fb7185";
      ctx.lineWidth = 1.5;
      for (const cc of conflictCells) {
        ctx.strokeRect(cc.col * cellPx - 1, cc.row * cellPx - 1, cellPx + 2, cellPx + 2);
      }
    }

    if (showTruthOverlay && truthGrid) {
      ctx.strokeStyle = colorBlindSafe ? "#FFFFFF" : "#22d3ee";
      ctx.lineWidth = 1;
      for (let r = 0; r < N; r++) {
        for (let c = 0; c < N; c++) {
          if ((truthGrid[r]?.[c] ?? 0) === 1) {
            ctx.strokeRect(c * cellPx + 0.5, r * cellPx + 0.5, cellPx - 1, cellPx - 1);
          }
        }
      }
    }
  }, [mode, grid, affectedGrid, rawCells, conflictCells, highlightConflicts, truthGrid, showTruthOverlay, colorBlindSafe]);

  return (
    <div className="command-card flex flex-col gap-2 p-3">
      <div className="flex items-start justify-between gap-2">
        <div>
          <div className="text-xs font-semibold text-slate-100">{title}</div>
          {subtitle && <div className="text-[11px] text-slate-400">{subtitle}</div>}
        </div>
        {showTruthOverlay && truthGrid && (
          <span className="rounded border border-cyan-500/40 bg-cyan-950/50 px-1.5 py-0.5 text-[10px] font-medium text-cyan-200">
            CAL01 Truth
          </span>
        )}
      </div>
      <div className="overflow-hidden rounded border border-slate-800 bg-slate-950">
        <canvas
          ref={canvasRef}
          role="img"
          aria-label={ariaLabel}
          className="block aspect-square w-full"
          style={{ imageRendering: "pixelated" }}
        />
      </div>
    </div>
  );
};
