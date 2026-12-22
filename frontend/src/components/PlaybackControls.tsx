import React from "react";
import { Pause, Play, RotateCcw, SkipBack, SkipForward } from "lucide-react";

interface Props {
  step: number;
  maxStep: number;
  isPlaying: boolean;
  speed: number;
  onTogglePlay: () => void;
  onRestart: () => void;
  onStepBack: () => void;
  onStepForward: () => void;
  onSeek: (step: number) => void;
  onSpeedChange: (speed: number) => void;
}

export const PlaybackControls: React.FC<Props> = ({
  step,
  maxStep,
  isPlaying,
  speed,
  onTogglePlay,
  onRestart,
  onStepBack,
  onStepForward,
  onSeek,
  onSpeedChange,
}) => {
  const noFrames = maxStep <= 0;

  return (
    <div className="command-card flex flex-wrap items-center gap-3 px-4 py-3">
      <div className="flex items-center gap-1.5">
        <button
          type="button"
          onClick={onRestart}
          disabled={noFrames || step <= 0}
          aria-label="Restart simulation"
          title="Restart"
          className="rounded-md border border-slate-700 bg-slate-800/90 p-2 text-slate-200 transition hover:bg-slate-700 disabled:cursor-not-allowed disabled:opacity-40"
        >
          <RotateCcw className="h-4 w-4" />
        </button>
        <button
          type="button"
          onClick={onStepBack}
          disabled={noFrames || step <= 0}
          aria-label="Step backward"
          title="Step backward"
          className="rounded-md border border-slate-700 bg-slate-800/90 p-2 text-slate-200 transition hover:bg-slate-700 disabled:cursor-not-allowed disabled:opacity-40"
        >
          <SkipBack className="h-4 w-4" />
        </button>
        <button
          type="button"
          onClick={onTogglePlay}
          disabled={noFrames}
          aria-label={isPlaying ? "Pause simulation" : "Play simulation"}
          title={isPlaying ? "Pause" : "Play"}
          className="rounded-md bg-gradient-to-r from-orange-600 to-amber-600 px-3.5 py-2 text-white shadow-md shadow-orange-950/50 transition hover:from-orange-500 hover:to-amber-500 disabled:cursor-not-allowed disabled:opacity-40"
        >
          {isPlaying ? <Pause className="h-4 w-4" /> : <Play className="h-4 w-4" />}
        </button>
        <button
          type="button"
          onClick={onStepForward}
          disabled={noFrames || step >= maxStep}
          aria-label="Step forward"
          title="Step forward"
          className="rounded-md border border-slate-700 bg-slate-800/90 p-2 text-slate-200 transition hover:bg-slate-700 disabled:cursor-not-allowed disabled:opacity-40"
        >
          <SkipForward className="h-4 w-4" />
        </button>
      </div>

      <div className="flex min-w-[180px] flex-1 items-center gap-3">
        <input
          type="range"
          min={0}
          max={Math.max(0, maxStep)}
          value={step}
          disabled={noFrames}
          onChange={(e) => onSeek(Number(e.target.value))}
          aria-label="Simulation timeline step"
          className="w-full"
        />
        <span className="whitespace-nowrap font-mono text-xs tabular-nums text-slate-300">
          {step}/{maxStep} ({step * 10} min)
        </span>
      </div>

      <div className="flex items-center gap-1.5 text-xs text-slate-400">
        <span className="mr-0.5">Speed</span>
        {[1, 2, 4].map((s) => (
          <button
            type="button"
            key={s}
            onClick={() => onSpeedChange(s)}
            aria-pressed={speed === s}
            className={`rounded-md px-2.5 py-1 font-mono transition ${
              speed === s
                ? "bg-orange-600 text-white shadow-sm"
                : "border border-slate-700 bg-slate-800/90 text-slate-300 hover:bg-slate-700"
            }`}
          >
            {s}×
          </button>
        ))}
      </div>
    </div>
  );
};
