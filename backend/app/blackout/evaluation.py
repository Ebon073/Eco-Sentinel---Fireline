"""Evaluation metrics & reliability curves for THE BLACKOUT on CAL01."""

from __future__ import annotations

from typing import Any, Dict, List

import numpy as np
from sklearn.metrics import average_precision_score, brier_score_loss, log_loss, roc_auc_score

from app.blackout import TARGETS


def compute_ece_and_curve(y_true: np.ndarray, y_prob: np.ndarray, n_bins: int = 10) -> Dict[str, Any]:
    y = y_true.reshape(-1).astype(np.float64)
    p = np.clip(y_prob.reshape(-1).astype(np.float64), 0.0, 1.0)
    edges = np.linspace(0.0, 1.0, n_bins + 1)
    ece = 0.0
    bins: List[Dict[str, Any]] = []
    n = max(len(y), 1)
    for i in range(n_bins):
        lo, hi = edges[i], edges[i + 1]
        if i == n_bins - 1:
            mask = (p >= lo) & (p <= hi)
        else:
            mask = (p >= lo) & (p < hi)
        cnt = int(mask.sum())
        if cnt == 0:
            continue
        conf = float(np.mean(p[mask]))
        acc = float(np.mean(y[mask]))
        ece += (cnt / n) * abs(acc - conf)
        bins.append({
            "bin_lo": round(float(lo), 2),
            "bin_hi": round(float(hi), 2),
            "count": cnt,
            "mean_pred": round(conf, 4),
            "empirical_rate": round(acc, 4),
        })
    return {"ece": round(float(ece), 5), "bins": bins}


def compute_target_metrics(
    y_true: np.ndarray,
    y_prob: np.ndarray,
    n_bootstrap: int = 0,
    seed: int = 42,
) -> Dict[str, Any]:
    y = y_true.reshape(-1).astype(np.int64)
    p = np.clip(y_prob.reshape(-1).astype(np.float64), 1e-6, 1.0 - 1e-6)
    brier = float(brier_score_loss(y, p))
    ll = float(log_loss(y, p, labels=[0, 1]))
    pos_rate = float(np.mean(y))
    b_const = pos_rate * (1.0 - pos_rate)
    bss = (1.0 - brier / b_const) if b_const > 0 else 0.0
    if len(np.unique(y)) >= 2:
        roc = float(roc_auc_score(y, p))
        pr = float(average_precision_score(y, p))
    else:
        roc = 0.0
        pr = pos_rate
    cal = compute_ece_and_curve(y, p)
    out: Dict[str, Any] = {
        "brier": round(brier, 5),
        "constant_brier": round(b_const, 5),
        "brier_skill_score": round(float(bss), 4),
        "log_loss": round(ll, 5),
        "roc_auc": round(roc, 4),
        "pr_auc": round(pr, 4),
        "ece": cal["ece"],
        "positive_rate": round(pos_rate, 4),
        "mean_pred": round(float(np.mean(p)), 4),
        "reliability_curve": cal["bins"],
    }
    if n_bootstrap > 0 and len(y) > 10:
        rng = np.random.default_rng(seed)
        n = len(y)
        b_samples = np.empty(n_bootstrap, dtype=np.float64)
        bss_samples = np.empty(n_bootstrap, dtype=np.float64)
        for i in range(n_bootstrap):
            idx = rng.integers(0, n, size=n)
            yb = y[idx]
            pb = p[idx]
            b_i = float(np.mean((pb - yb) ** 2))
            b_samples[i] = b_i
            p_i = float(np.mean(yb))
            bc_i = p_i * (1.0 - p_i)
            bss_samples[i] = (1.0 - b_i / bc_i) if bc_i > 1e-8 else 0.0
        out["brier_ci95_low"] = round(float(np.percentile(b_samples, 2.5)), 5)
        out["brier_ci95_high"] = round(float(np.percentile(b_samples, 97.5)), 5)
        out["bss_ci95_low"] = round(float(np.percentile(bss_samples, 2.5)), 4)
        out["bss_ci95_high"] = round(float(np.percentile(bss_samples, 97.5)), 4)
    return out


def evaluate_predictions_vs_truth(
    preds_by_model: Dict[str, Dict[int, Dict[str, np.ndarray]]],
    truth_by_ck: Dict[int, Dict[str, np.ndarray]],
    n_bootstrap: int = 200,
) -> Dict[str, Any]:
    """Compute overall (with bootstrap 95% CIs) and per-checkpoint metrics for every model on CAL01."""
    checkpoints = sorted(truth_by_ck.keys())
    summary: Dict[str, Any] = {}
    for model_name, by_ck in preds_by_model.items():
        overall: Dict[str, Any] = {}
        per_ck: Dict[str, Any] = {}
        for target in TARGETS:
            pkey = f"p_{target}"
            y_all = np.concatenate([truth_by_ck[ck][target].reshape(-1) for ck in checkpoints])
            p_all = np.concatenate([by_ck[ck][pkey].reshape(-1) for ck in checkpoints])
            overall[target] = compute_target_metrics(y_all, p_all, n_bootstrap=n_bootstrap)
        for ck in checkpoints:
            per_ck[str(ck)] = {
                target: compute_target_metrics(truth_by_ck[ck][target], by_ck[ck][f"p_{target}"], n_bootstrap=0)
                for target in TARGETS
            }
        mean_brier = float(np.mean([overall[t]["brier"] for t in TARGETS]))
        summary[model_name] = {
            "mean_brier": round(mean_brier, 5),
            "overall": overall,
            "per_checkpoint": per_ck,
        }
    return summary
