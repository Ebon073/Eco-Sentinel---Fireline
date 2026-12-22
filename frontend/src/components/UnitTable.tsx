import React from "react";
import { UnitSnapshot } from "../types";
import { unitStatusLabel } from "../utils/labels";

const STATUS_BADGE: Record<string, string> = {
  AVAILABLE: "bg-emerald-900/50 text-emerald-300 border-emerald-700",
  ASSIGNED: "bg-amber-900/50 text-amber-300 border-amber-700",
  MOVING: "bg-sky-900/50 text-sky-300 border-sky-700",
  OPERATING: "bg-cyan-900/60 text-cyan-200 border-cyan-500",
  COOLDOWN: "bg-purple-900/50 text-purple-300 border-purple-700",
  RETURNING_TO_DEPOT: "bg-teal-900/50 text-teal-300 border-teal-700",
  REFILLING: "bg-emerald-800/60 text-emerald-200 border-emerald-400",
  UNAVAILABLE: "bg-slate-800 text-slate-400 border-slate-600",
};

export const UnitTable: React.FC<{ units: UnitSnapshot[] }> = ({ units }) => {
  if (!units.length) {
    return (
      <div className="command-card p-4 text-xs text-slate-400">
        No firefighting units deployed for this strategy (unmitigated reference).
      </div>
    );
  }
  return (
    <div className="command-card overflow-x-auto p-4">
      <h3 className="mb-3 text-xs font-semibold uppercase tracking-wider text-slate-400">
        Firefighting Units
      </h3>
      <table className="w-full text-left text-xs">
        <thead className="border-b border-slate-800 text-slate-400">
          <tr>
            <th className="py-1.5 pr-3">Unit</th>
            <th className="py-1.5 pr-3">Status</th>
            <th className="py-1.5 pr-3">Position</th>
            <th className="py-1.5 pr-3">Target</th>
            <th className="py-1.5 pr-3">Action</th>
            <th className="py-1.5 pr-3">Resources</th>
            <th className="py-1.5 pr-3">Refills</th>
            <th className="py-1.5">Distance</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-800/60 font-mono">
          {units.map((u) => (
            <tr key={u.id}>
              <td className="py-2 pr-3 font-bold text-slate-100">{u.id}</td>
              <td className="py-2 pr-3">
                <span
                  className={`rounded border px-1.5 py-0.5 font-sans text-xs ${
                    STATUS_BADGE[u.status] ?? "bg-slate-800 text-slate-300"
                  }`}
                >
                  {unitStatusLabel(u.status)}
                </span>
              </td>
              <td className="py-2 pr-3 text-slate-300">
                ({u.position[0]}, {u.position[1]})
              </td>
              <td className="py-2 pr-3 text-amber-300">
                {u.target ? `(${u.target[0]}, ${u.target[1]})` : "—"}
              </td>
              <td className="py-2 pr-3 text-xs uppercase text-slate-300">
                {u.action_mode ?? "suppress"}
              </td>
              <td className="py-2 pr-3 text-cyan-300">
                {u.remaining_resource.toFixed(0)}/{u.capacity.toFixed(0)}
              </td>
              <td className="py-2 pr-3 text-emerald-300">{u.refill_count ?? 0}</td>
              <td className="py-2 text-slate-300">{(u.total_distance_m / 1000).toFixed(2)} km</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
};
