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
  return (
    <div className="command-card flex flex-wrap items-center gap-3 px-4 py-3">
      <div className="flex items-center gap-1.5">
        <button
          onClick={onRestart}
          className="rounded-md border border-slate-700 bg-slate-800 p-2 text-slate-200 hover:bg-slate-700"
          title="Restart"
        >
          <RotateCcw className="h-4 w-4" />
        </button>
        <button
          onClick={onStepBack}
          className="rounded-md border border-slate-700 bg-slate-800 p-2 text-slate-200 hover:bg-slate-700"
          title="Step backward"
        >
          <SkipBack className="h-4 w-4" />
        </button>
        <button
          onClick={onTogglePlay}
          className="rounded-md bg-orange-600 px-3 py-2 text-white hover:bg-orange-500"
          title={isPlaying ? "Pause" : "Play"}
        >
          {isPlaying ? <Pause className="h-4 w-4" /> : <Play className="h-4 w-4" />}
        </button>
        <button
          onClick={onStepForward}
          className="rounded-md border border-slate-700 bg-slate-800 p-2 text-slate-200 hover:bg-slate-700"
          title="Step forward"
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
          onChange={(e) => onSeek(Number(e.target.value))}
          className="w-full"
        />
        <span className="whitespace-nowrap font-mono text-xs text-slate-300">
          {step}/{maxStep} ({step * 10} min)
        </span>
      </div>

      <div className="flex items-center gap-2 text-xs text-slate-400">
        <span>Speed</span>
        {[1, 2, 4].map((s) => (
          <button
            key={s}
            onClick={() => onSpeedChange(s)}
            className={`rounded px-2 py-1 font-mono ${
              speed === s
                ? "bg-orange-600 text-white"
                : "border border-slate-700 bg-slate-800 text-slate-300"
            }`}
          >
            {s}×
          </button>
        ))}
      </div>
    </div>
  );
};
