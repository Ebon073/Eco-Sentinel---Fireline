"""Online sensor-source reliability and trust-weighting model for THE BLACKOUT.

1. Learns per-source baseline reliability (bias, RMSE, outlier rate, lag, age) from CAL01
   against `calibration_truth.csv`. Because `calibration_truth.csv` contains ground truth
   only at checkpoint steps (18, 30, 42, 54, 66), packets are aligned strictly to their
   exact `event_step` if truth exists there, or to a checkpoint within `max_age_steps`
   (default 1 step). Stale packets outside that window are excluded.
2. Updates trust dynamically at runtime on BLIND scenarios using ONLY visible packets
   (conflicts between DRONE_A vs DRONE_B, stale packet latency, outlier rate, and
   optional agreement with simulator predictions — never ground truth).
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence

import numpy as np
import pandas as pd

from app.blackout import NUM_CELLS
from app.blackout.loader import BlackoutLoader

SOURCES = ("DRONE_A", "DRONE_B", "GROUND_A", "SAT_A")
MAX_ALIGNMENT_AGE_STEPS = 1
DELAYED_LATENCY_THRESHOLD_STEPS = 4


def _align_packets_to_truth(
    pkts: pd.DataFrame,
    truth: pd.DataFrame,
    cutoff_step: int,
    truth_steps: set[int],
    max_age_steps: int,
) -> pd.DataFrame:
    """Align visible packets to CAL01 truth at exact event_step or checkpoint within max_age_steps.

    Excludes any packet with available_step > cutoff_step or age > max_age_steps.
    """
    if pkts.empty:
        return pd.DataFrame()
    safe = pkts[(pkts["available_step"] <= cutoff_step) & (pkts["event_step"] <= cutoff_step)].copy()
    if safe.empty:
        return pd.DataFrame()

    # Exact event_step match if truth exists at that step, else nearest checkpoint (cutoff_step)
    safe["aligned_truth_step"] = np.where(
        safe["event_step"].isin(truth_steps),
        safe["event_step"],
        cutoff_step,
    )
    safe["age_steps"] = (safe["aligned_truth_step"] - safe["event_step"]).astype(int)
    # Keep only packets within [0, max_age_steps] of their aligned truth step
    safe = safe[(safe["age_steps"] >= 0) & (safe["age_steps"] <= max_age_steps)].copy()
    if safe.empty:
        return pd.DataFrame()

    t_cols = truth[["cutoff_step", "cell_idx", "burning_now", "affected_now"]].rename(
        columns={"cutoff_step": "aligned_truth_step"}
    )
    return safe.merge(t_cols, on=["aligned_truth_step", "cell_idx"], how="inner")


def learn_source_reliability(
    loader: BlackoutLoader,
    checkpoints: Optional[Sequence[int]] = None,
    max_age_steps: int = MAX_ALIGNMENT_AGE_STEPS,
) -> Dict[str, Any]:
    """Learn baseline reliability profile per source on CAL01 only."""
    truth = loader.get_calibration_truth("CAL01")
    truth_steps = set(int(s) for s in truth["cutoff_step"].unique())
    cks = list(checkpoints) if checkpoints is not None else loader.get_checkpoints("CAL01")
    source_meta = loader.get_sensor_sources_map()

    matched_rows: List[pd.DataFrame] = []
    for ck in cks:
        pkts = loader.get_visible_thermal_packets("CAL01", ck)
        aligned = _align_packets_to_truth(pkts, truth, ck, truth_steps, max_age_steps=max_age_steps)
        if not aligned.empty:
            matched_rows.append(aligned)

    all_matched = pd.concat(matched_rows, ignore_index=True) if matched_rows else pd.DataFrame()

    profiles: Dict[str, Any] = {}
    for src in SOURCES:
        meta = source_meta.get(src, {})
        sub = all_matched[all_matched["source_id"] == src] if not all_matched.empty else pd.DataFrame()
        if sub.empty:
            profiles[src] = {
                "sensor_type": meta.get("sensor_type", "unknown"),
                "thermal_units": meta.get("thermal_units", "fraction or pct"),
                "description": meta.get("description", ""),
                "n_matched": 0,
                "mean_age_steps": 0.0,
                "max_age_steps": 0,
                "bias_vs_burning": 0.0,
                "rmse_vs_burning": 0.35,
                "bias_vs_affected": 0.0,
                "rmse_vs_affected": 0.40,
                "outlier_rate": 0.0,
                "mean_latency_steps": 2.6,
                "base_trust": 0.5,
            }
            continue

        y_obs = sub["thermal_frac"].to_numpy(dtype=np.float64)
        y_burn = sub["burning_now"].to_numpy(dtype=np.float64)
        y_aff = sub["affected_now"].to_numpy(dtype=np.float64)

        err_burn = y_obs - y_burn
        err_aff = y_obs - y_aff
        bias_burn = float(np.mean(err_burn))
        rmse_burn = float(np.sqrt(np.mean(err_burn ** 2)))
        bias_aff = float(np.mean(err_aff))
        rmse_aff = float(np.sqrt(np.mean(err_aff ** 2)))

        outlier_rate = float(sub["was_outlier"].mean())
        mean_lat = float(sub["latency_steps"].mean())
        mean_age = float(sub["age_steps"].mean())
        max_age = int(sub["age_steps"].max())

        # Reliability score in [0.15, 0.98] from RMSE vs burning_now & outlier rate
        base_trust = float(np.clip(1.0 - 1.6 * rmse_burn - 0.5 * outlier_rate, 0.15, 0.98))
        corr_burn = (
            float(np.corrcoef(y_obs, y_burn)[0, 1])
            if np.std(y_obs) > 1e-6 and np.std(y_burn) > 1e-6
            else 0.0
        )
        corr_aff = (
            float(np.corrcoef(y_obs, y_aff)[0, 1])
            if np.std(y_obs) > 1e-6 and np.std(y_aff) > 1e-6
            else 0.0
        )

        profiles[src] = {
            "sensor_type": meta.get("sensor_type", "unknown"),
            "thermal_units": meta.get("thermal_units", "fraction or pct"),
            "description": meta.get("description", ""),
            "n_matched": int(len(sub)),
            "mean_age_steps": round(mean_age, 3),
            "max_age_steps": max_age,
            "bias_vs_burning": round(bias_burn, 4),
            "rmse_vs_burning": round(rmse_burn, 4),
            "corr_with_burning": round(corr_burn, 4),
            "bias_vs_affected": round(bias_aff, 4),
            "rmse_vs_affected": round(rmse_aff, 4),
            "corr_with_affected": round(corr_aff, 4),
            "outlier_rate": round(outlier_rate, 4),
            "mean_latency_steps": round(mean_lat, 2),
            "base_trust": round(base_trust, 4),
        }

    return {
        "fitted_on": "CAL01",
        "fitted_checkpoints": [int(c) for c in cks],
        "truth_steps_available": sorted(truth_steps),
        "max_alignment_age_steps": int(max_age_steps),
        "alignment_note": (
            "calibration_truth.csv only contains checkpoint steps (18, 30, 42, 54, 66); "
            f"packets are aligned to exact event_step when present or nearest checkpoint within {max_age_steps} step(s)."
        ),
        "sources": profiles,
    }


def compute_checkpoint_trust(
    visible_packets: pd.DataFrame,
    prior_profiles: Dict[str, Any],
    cutoff_step: int,
    sim_burn_prob: Optional[np.ndarray] = None,
    conflict_window: int = 3,
    conflict_diff_threshold: float = 0.45,
) -> Dict[str, Any]:
    """Compute online per-source trust weights at a checkpoint WITHOUT any ground truth."""
    recent = visible_packets[visible_packets["event_step"] >= max(0, cutoff_step - conflict_window)]
    if recent.empty:
        return {
            "cutoff_step": cutoff_step,
            "sources": {
                s: {
                    "sensor_type": prior_profiles.get(s, {}).get("sensor_type", "unknown"),
                    "thermal_units": prior_profiles.get(s, {}).get("thermal_units", "fraction or pct"),
                    "description": prior_profiles.get(s, {}).get("description", ""),
                    "trust": round(float(prior_profiles.get(s, {}).get("base_trust", 0.5)), 4),
                    "base_trust": round(float(prior_profiles.get(s, {}).get("base_trust", 0.5)), 4),
                    "packet_count": 0,
                    "recent_count": 0,
                    "delayed_packet_count": 0,
                    "mean_latency_steps": 0.0,
                    "max_latency_steps": 0,
                    "outlier_rate": 0.0,
                    "conflict_count": 0,
                    "coverage_fraction": 0.0,
                    "trust_delta": 0.0,
                    "reasons": ["No recent packets visible at this checkpoint."],
                }
                for s in SOURCES
            },
            "pairwise_conflicts": {},
            "conflict_cells": [],
        }

    # Detect pairwise contradictions on overlapping cells within recent window
    latest_by_src_cell = (
        recent.sort_values("event_step")
        .groupby(["source_id", "cell_idx"], as_index=False)["thermal_frac"]
        .mean()
    )
    piv = latest_by_src_cell.pivot(index="cell_idx", columns="source_id", values="thermal_frac")

    conflict_counts: Dict[str, int] = {s: 0 for s in SOURCES}
    pairwise_conflicts: Dict[str, int] = {}
    conflict_cells: List[Dict[str, Any]] = []
    present_sources = [s for s in SOURCES if s in piv.columns]
    for i in range(len(present_sources)):
        for j in range(i + 1, len(present_sources)):
            sa, sb = present_sources[i], present_sources[j]
            both = piv[[sa, sb]].dropna()
            if both.empty:
                continue
            diffs = np.abs(both[sa] - both[sb])
            conf_mask = diffs >= conflict_diff_threshold
            n_conf = int(conf_mask.sum())
            if n_conf > 0:
                pairwise_conflicts[f"{sa}_vs_{sb}"] = n_conf
                conflict_counts[sa] += n_conf
                conflict_counts[sb] += n_conf
                # Record top 20 strongest disagreements for map highlight & timeline
                top_idx = diffs[conf_mask].sort_values(ascending=False).head(20).index
                for cidx in top_idx:
                    ci = int(cidx)
                    conflict_cells.append({
                        "row": ci // 64,
                        "col": ci % 64,
                        "cell_id": f"C{ci:04d}",
                        "sources": [sa, sb],
                        "delta": round(float(diffs.loc[cidx]), 3),
                        "val_a": round(float(both.loc[cidx, sa]), 3),
                        "val_b": round(float(both.loc[cidx, sb]), 3),
                    })

    # Optional simulator-agreement check (no ground truth used!)
    sim_rmse: Dict[str, Optional[float]] = {s: None for s in SOURCES}
    if sim_burn_prob is not None:
        flat_sim = sim_burn_prob.reshape(-1)
        for s in SOURCES:
            sub = latest_by_src_cell[latest_by_src_cell["source_id"] == s]
            if len(sub) >= 10:
                obs = sub["thermal_frac"].to_numpy(dtype=np.float64)
                pred = flat_sim[sub["cell_idx"].to_numpy(dtype=int)]
                sim_rmse[s] = float(np.sqrt(np.mean((obs - pred) ** 2)))

    out_sources: Dict[str, Any] = {}
    for s in SOURCES:
        pinfo = prior_profiles.get(s, {})
        all_s = visible_packets[visible_packets["source_id"] == s]
        rec_s = recent[recent["source_id"] == s]
        base = float(pinfo.get("base_trust", 0.5))
        n_all = int(len(all_s))
        n_rec = int(len(rec_s))
        delayed_cnt = int((all_s["latency_steps"] >= DELAYED_LATENCY_THRESHOLD_STEPS).sum()) if n_all > 0 else 0
        mean_lat = float(all_s["latency_steps"].mean()) if n_all > 0 else 0.0
        max_lat = int(all_s["latency_steps"].max()) if n_all > 0 else 0
        out_rate = float(all_s["was_outlier"].mean()) if n_all > 0 else 0.0
        cov_frac = float(rec_s["cell_idx"].nunique()) / float(NUM_CELLS) if n_rec > 0 else 0.0
        c_cnt = conflict_counts[s]

        # Online adjustments
        penalty = 0.0
        reasons: List[str] = []

        if mean_lat > 4.0:
            p_lat = min(0.20, 0.025 * (mean_lat - 4.0))
            penalty += p_lat
            reasons.append(f"High packet latency ({mean_lat:.1f} steps avg), slightly down-weighted.")

        if out_rate > 0.04:
            p_out = min(0.20, out_rate * 1.2)
            penalty += p_out
            reasons.append(f"Outlier/clipped reading rate {out_rate * 100:.1f}%, down-weighted.")

        if n_rec > 0 and c_cnt > 0:
            c_frac = c_cnt / max(n_rec, 1)
            p_conf = min(0.25, c_frac * 0.45)
            penalty += p_conf
            peer_msgs = [
                f"{k.replace(s, '').replace('_vs_', '')} ({v} cells)"
                for k, v in pairwise_conflicts.items()
                if s in k
            ]
            if peer_msgs:
                reasons.append(f"Contradicted {', '.join(peer_msgs)}; trust reduced.")

        if sim_rmse[s] is not None and sim_rmse[s] > 0.35:
            p_sim = min(0.20, 0.4 * (sim_rmse[s] - 0.35))
            penalty += p_sim
            reasons.append(f"Diverged from ensemble forecast (RMSE {sim_rmse[s]:.2f}).")

        if not reasons:
            reasons.append("Consistent with peer sensors and prior calibration profile.")

        trust = float(np.clip(base - penalty, 0.12, 0.98))
        out_sources[s] = {
            "sensor_type": pinfo.get("sensor_type", "unknown"),
            "thermal_units": pinfo.get("thermal_units", "fraction or pct"),
            "description": pinfo.get("description", ""),
            "trust": round(trust, 4),
            "base_trust": round(base, 4),
            "trust_delta": round(trust - base, 4),
            "packet_count": n_all,
            "recent_count": n_rec,
            "delayed_packet_count": delayed_cnt,
            "mean_latency_steps": round(mean_lat, 2),
            "max_latency_steps": max_lat,
            "outlier_rate": round(out_rate, 4),
            "conflict_count": c_cnt,
            "coverage_fraction": round(cov_frac, 4),
            "sim_rmse": round(sim_rmse[s], 4) if sim_rmse[s] is not None else None,
            "reasons": reasons,
        }

    # Keep strongest conflict cells sorted descending by disagreement magnitude
    conflict_cells.sort(key=lambda x: x["delta"], reverse=True)
    return {
        "cutoff_step": cutoff_step,
        "sources": out_sources,
        "pairwise_conflicts": pairwise_conflicts,
        "conflict_cells": conflict_cells[:60],
    }
