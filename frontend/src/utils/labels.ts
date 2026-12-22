import type { Strategy } from "../types";

export interface StrategyMeta {
  id: Strategy;
  label: string;
  shortLabel: string;
  technicalName: string;
  description: string;
  advantage: string;
  limitation: string;
  badgeColor: string;
}

export const STRATEGY_META: Record<Strategy, StrategyMeta> = {
  hungarian: {
    id: "hungarian",
    label: "Optimal Resource Allocation",
    shortLabel: "Optimal Allocation",
    technicalName: "Hungarian Algorithm (SciPy) + A* Cost + MC Firebreaks + Counterfactual",
    description:
      "Calculates coordinated unit assignments across the entire incident to minimise overall deployment cost and protect high-risk areas.",
    advantage:
      "Proactively cuts off predicted fire paths with 3–5 cell firebreaks and achieves the lowest average burned area across multi-seed trials.",
    limitation:
      "Slightly higher computation time per run; offers minimal advantage when very few units (e.g., 2) are available.",
    badgeColor: "border-emerald-500/40 bg-emerald-950/40 text-emerald-300",
  },
  greedy_firebreak: {
    id: "greedy_firebreak",
    label: "Standard Deployment (Firebreaks)",
    shortLabel: "Standard + Firebreaks",
    technicalName: "Greedy Nearest-Target + 2-Cell Downwind Firebreaks",
    description:
      "Sends available units to the closest valid fireline or active front and allows them to construct defensive firebreaks.",
    advantage:
      "Fast, intuitive baseline that captures most of the benefit of defensive firebreak construction.",
    limitation:
      "Makes local decisions per unit without global coordination across multiple fire fronts.",
    badgeColor: "border-sky-500/40 bg-sky-950/40 text-sky-300",
  },
  greedy: {
    id: "greedy",
    label: "Fast Response Allocation",
    shortLabel: "Fast Response",
    technicalName: "Greedy Nearest-Target (Direct Suppression Only)",
    description:
      "Prioritises quickly assigning available firefighting units to the closest burning cell for direct suppression.",
    advantage:
      "Very simple and fast response with low travel distances to the nearest active flame.",
    limitation:
      "Does not construct firebreaks ahead of the front; can lose ground on fast wind-driven fires.",
    badgeColor: "border-amber-500/40 bg-amber-950/40 text-amber-300",
  },
  random: {
    id: "random",
    label: "Unplanned Baseline",
    shortLabel: "Unplanned",
    technicalName: "Seeded Random Target Assignment",
    description:
      "Assigns available units to eligible fire targets at random as a scientific lower-bound comparison.",
    advantage:
      "Useful benchmark to verify that structured planning outperforms uncoordinated dispatch.",
    limitation:
      "Inefficient travel routes and poor resource prioritisation; not intended for field operations.",
    badgeColor: "border-slate-600/60 bg-slate-900 text-slate-300",
  },
  none: {
    id: "none",
    label: "No Automated Optimisation",
    shortLabel: "Unmitigated",
    technicalName: "No Units Deployed (Baseline Reference)",
    description:
      "Allows the wildfire to evolve without firefighting intervention to establish the uncontrolled reference area.",
    advantage:
      "Provides a clear baseline to measure total area and resources saved by active response.",
    limitation:
      "No suppression or containment actions are performed.",
    badgeColor: "border-red-500/40 bg-red-950/40 text-red-300",
  },
};

export const STRATEGY_ORDER: Strategy[] = [
  "hungarian",
  "greedy_firebreak",
  "greedy",
  "random",
  "none",
];

export function strategyLabel(id: string): string {
  return STRATEGY_META[id as Strategy]?.label ?? id;
}

export function strategyShortLabel(id: string): string {
  return STRATEGY_META[id as Strategy]?.shortLabel ?? id;
}

export function strategyTechnicalName(id: string): string {
  return STRATEGY_META[id as Strategy]?.technicalName ?? id;
}

export type SystemStatusLevel =
  | "Operational"
  | "Limited Data"
  | "Pending Integration"
  | "Unavailable"
  | "Failed";

export function statusBadgeClass(level: SystemStatusLevel): string {
  switch (level) {
    case "Operational":
      return "border-emerald-500/40 bg-emerald-950/40 text-emerald-300";
    case "Limited Data":
      return "border-amber-500/40 bg-amber-950/40 text-amber-300";
    case "Pending Integration":
      return "border-sky-500/40 bg-sky-950/40 text-sky-300";
    case "Unavailable":
    case "Failed":
      return "border-red-500/40 bg-red-950/40 text-red-300";
  }
}

export interface RiskClass {
  label: "Very Low" | "Low" | "Moderate" | "High" | "Very High";
  colorClass: string;
}

/** Illustrative initial thresholds (should be calibrated against validation data). */
export function classifyIgnitionRisk(probability: number): RiskClass {
  const pct = Math.max(0, Math.min(100, probability * 100));
  if (pct < 20) return { label: "Very Low", colorClass: "text-emerald-400" };
  if (pct < 40) return { label: "Low", colorClass: "text-lime-400" };
  if (pct < 60) return { label: "Moderate", colorClass: "text-amber-300" };
  if (pct < 80) return { label: "High", colorClass: "text-orange-400" };
  return { label: "Very High", colorClass: "text-red-400" };
}

export const UNIT_STATUS_LABELS: Record<string, string> = {
  AVAILABLE: "Ready for Dispatch",
  ASSIGNED: "Task Assigned",
  MOVING: "En Route",
  OPERATING: "Active on Fireline",
  COOLDOWN: "Short Rest / Reset",
  RETURNING_TO_DEPOT: "Returning for Refill",
  REFILLING: "Refilling Water",
  UNAVAILABLE: "Out of Service",
};

export function unitStatusLabel(status: string): string {
  return UNIT_STATUS_LABELS[status] ?? status;
}
