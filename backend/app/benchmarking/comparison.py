"""Statistical comparison utilities for paired-seed benchmarking (incl. 95% CIs)."""

from __future__ import annotations

import math
from typing import Any, Dict, List

import numpy as np


def _t_critical_95(df: int) -> float:
    """Two-sided 95% Student's t critical value using SciPy when available."""
    if df <= 0:
        return 1.96
    try:
        from scipy.stats import t as student_t  # type: ignore

        return float(student_t.ppf(0.975, df))
    except ImportError:
        return 2.045 if df < 30 else 1.96


def summarise_metric(values: List[float]) -> Dict[str, float]:
    if not values:
        return {
            "mean": 0.0,
            "std": 0.0,
            "median": 0.0,
            "q25": 0.0,
            "q75": 0.0,
            "iqr": 0.0,
            "p95": 0.0,
            "min": 0.0,
            "max": 0.0,
            "ci95_low": 0.0,
            "ci95_high": 0.0,
        }
    arr = np.asarray(values, dtype=np.float64)
    n = len(arr)
    mean = float(np.mean(arr))
    std = float(np.std(arr, ddof=1)) if n > 1 else 0.0
    se = std / math.sqrt(n) if n > 1 else 0.0
    margin = _t_critical_95(n - 1) * se if n > 1 else 0.0
    q25 = float(np.percentile(arr, 25))
    q75 = float(np.percentile(arr, 75))
    p95 = float(np.percentile(arr, 95))
    return {
        "mean": round(mean, 4),
        "std": round(std, 4),
        "median": round(float(np.median(arr)), 4),
        "q25": round(q25, 4),
        "q75": round(q75, 4),
        "iqr": round(q75 - q25, 4),
        "p95": round(p95, 4),
        "min": round(float(np.min(arr)), 4),
        "max": round(float(np.max(arr)), 4),
        "ci95_low": round(mean - margin, 4),
        "ci95_high": round(mean + margin, 4),
    }


def paired_comparison(
    baseline_results: List[Dict[str, Any]],
    candidate_results: List[Dict[str, Any]],
    metric_key: str = "final_burned_area_km2",
) -> Dict[str, Any]:
    """Compare two strategies over identical paired seeds with 95% CI & Wilcoxon test."""
    base_by_seed = {r["seed"]: float(r[metric_key]) for r in baseline_results if r.get(metric_key) is not None}
    cand_by_seed = {r["seed"]: float(r[metric_key]) for r in candidate_results if r.get(metric_key) is not None}
    common_seeds = sorted(set(base_by_seed.keys()) & set(cand_by_seed.keys()))
    if not common_seeds:
        return {"metric": metric_key, "paired_trials": 0}

    diffs = np.asarray([cand_by_seed[s] - base_by_seed[s] for s in common_seeds], dtype=np.float64)
    base_arr = np.asarray([base_by_seed[s] for s in common_seeds], dtype=np.float64)
    cand_arr = np.asarray([cand_by_seed[s] for s in common_seeds], dtype=np.float64)

    n = len(diffs)
    mean_diff = float(np.mean(diffs))
    std_diff = float(np.std(diffs, ddof=1)) if n > 1 else 0.0
    se = std_diff / math.sqrt(n) if n > 1 else 0.0
    margin = _t_critical_95(n - 1) * se if n > 1 else 0.0
    t_stat = (mean_diff / se) if se > 1e-12 else 0.0

    cand_better = int(np.sum(diffs < -1e-9))
    ties = int(np.sum(np.abs(diffs) <= 1e-9))
    base_better = int(np.sum(diffs > 1e-9))

    rel_change_pct = (
        ((float(np.mean(cand_arr)) - float(np.mean(base_arr))) / float(np.mean(base_arr))) * 100.0
        if float(np.mean(base_arr)) > 1e-9
        else 0.0
    )

    p_value: float | None = None
    rank_biserial_r: float | None = None
    cohens_d = (mean_diff / std_diff) if std_diff > 1e-12 else 0.0
    try:
        from scipy.stats import rankdata, wilcoxon  # type: ignore

        nz_mask = np.abs(diffs) > 1e-12
        if np.any(nz_mask):
            _, pv = wilcoxon(diffs)
            p_value = round(float(pv), 6)
            nz = diffs[nz_mask]
            ranks = rankdata(np.abs(nz))
            w_plus = float(np.sum(ranks[nz > 0]))
            w_minus = float(np.sum(ranks[nz < 0]))
            denom = len(nz) * (len(nz) + 1) / 2.0
            rank_biserial_r = round((w_plus - w_minus) / denom, 4) if denom > 0 else 0.0
        else:
            rank_biserial_r = 0.0
    except ImportError:
        p_value = None

    return {
        "metric": metric_key,
        "paired_trials": n,
        "baseline_mean": round(float(np.mean(base_arr)), 4),
        "candidate_mean": round(float(np.mean(cand_arr)), 4),
        "mean_difference_cand_minus_base": round(mean_diff, 4),
        "ci95_low": round(mean_diff - margin, 4),
        "ci95_high": round(mean_diff + margin, 4),
        "relative_change_pct": round(rel_change_pct, 2),
        "paired_t_statistic": round(t_stat, 3),
        "cohens_d": round(cohens_d, 4),
        "rank_biserial_r": rank_biserial_r,
        "wilcoxon_p_value": p_value,
        "candidate_wins": cand_better,
        "ties": ties,
        "baseline_wins": base_better,
    }


def holm_bonferroni_adjust(p_values: List[float | None]) -> List[float | None]:
    """Apply Holm-Bonferroni step-down family-wise error rate correction."""
    indexed = [(i, float(p)) for i, p in enumerate(p_values) if p is not None]
    out: List[float | None] = [None] * len(p_values)
    if not indexed:
        return out
    indexed.sort(key=lambda x: x[1])
    m = len(indexed)
    running_max = 0.0
    for rank, (orig_idx, p) in enumerate(indexed):
        adj = min(1.0, p * (m - rank))
        running_max = max(running_max, adj)
        out[orig_idx] = round(running_max, 6)
    return out
