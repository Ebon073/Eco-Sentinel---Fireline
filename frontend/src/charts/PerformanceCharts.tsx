import React from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { BenchmarkSummary, SimulationFrame } from "../types";

export const TimelineChart: React.FC<{ frames: SimulationFrame[] }> = ({ frames }) => {
  const data = frames.map((f) => ({
    time: f.time_minutes,
    burnedArea: f.metrics.burned_area_km2,
    burning: f.metrics.burning_cells,
    contained: f.metrics.contained_cells,
  }));

  return (
    <div className="command-card p-4">
      <h3 className="mb-3 text-xs font-semibold uppercase tracking-wider text-slate-400">
        Fire Progression Over Time (km² & Cells)
      </h3>
      <div className="h-56 w-full">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={data}>
            <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
            <XAxis dataKey="time" stroke="#94a3b8" fontSize={11} unit="m" />
            <YAxis stroke="#94a3b8" fontSize={11} />
            <Tooltip
              contentStyle={{
                backgroundColor: "#0f172a",
                borderColor: "#334155",
                fontSize: 12,
              }}
            />
            <Legend wrapperStyle={{ fontSize: 11 }} />
            <Line
              type="monotone"
              dataKey="burnedArea"
              name="Burned Area (km²)"
              stroke="#f97316"
              dot={false}
              strokeWidth={2}
            />
            <Line
              type="monotone"
              dataKey="contained"
              name="Contained Cells"
              stroke="#38bdf8"
              dot={false}
              strokeWidth={2}
            />
          </LineChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
};

export const BenchmarkComparisonChart: React.FC<{
  benchmark: BenchmarkSummary | null;
}> = ({ benchmark }) => {
  if (!benchmark) {
    return (
      <div className="command-card p-4 text-xs text-slate-400">
        No saved benchmark reports found yet. Run{" "}
        <code className="text-orange-300">
          python backend/run_experiment.py --benchmark --trials 30
        </code>{" "}
        to generate paired-seed comparisons.
      </div>
    );
  }

  const chartData = benchmark.strategies.map((s) => ({
    strategy: s.toUpperCase(),
    meanBurnedArea: benchmark.summaries[s]?.final_burned_area_km2?.mean ?? 0,
    meanTravelKm: benchmark.summaries[s]?.total_travel_distance_km?.mean ?? 0,
    meanResources: benchmark.summaries[s]?.resource_consumed?.mean ?? 0,
  }));

  return (
    <div className="command-card p-4">
      <div className="mb-3 flex items-center justify-between">
        <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
          Paired-Seed Strategy Benchmark ({benchmark.scenario}, {benchmark.trials} trials)
        </h3>
        <span className="font-mono text-[11px] text-slate-400">
          seed {benchmark.base_seed}–{benchmark.base_seed + benchmark.trials - 1}
        </span>
      </div>
      <div className="h-56 w-full">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={chartData}>
            <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
            <XAxis dataKey="strategy" stroke="#94a3b8" fontSize={11} />
            <YAxis stroke="#94a3b8" fontSize={11} />
            <Tooltip
              contentStyle={{
                backgroundColor: "#0f172a",
                borderColor: "#334155",
                fontSize: 12,
              }}
            />
            <Legend wrapperStyle={{ fontSize: 11 }} />
            <Bar
              dataKey="meanBurnedArea"
              name="Mean Burned Area (km²)"
              fill="#f97316"
              radius={[4, 4, 0, 0]}
            />
            <Bar
              dataKey="meanTravelKm"
              name="Mean Travel (km)"
              fill="#38bdf8"
              radius={[4, 4, 0, 0]}
            />
          </BarChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
};
