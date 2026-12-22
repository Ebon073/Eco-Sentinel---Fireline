"""Offline binary classification metrics for ignition model evaluation (Milestone 6).

Computes ROC-AUC, PR-AUC, precision, recall, and Brier calibration score in pure NumPy.
"""

from __future__ import annotations

from typing import Dict

import numpy as np


def compute_roc_auc(y_true: np.ndarray, y_prob: np.ndarray) -> float:
    y_t = np.asarray(y_true, dtype=np.int64)
    y_p = np.asarray(y_prob, dtype=np.float64)
    pos = np.sum(y_t == 1)
    neg = np.sum(y_t == 0)
    if pos == 0 or neg == 0:
        return 0.5
    order = np.argsort(-y_p)
    y_sorted = y_t[order]
    tps = np.cumsum(y_sorted == 1)
    fps = np.cumsum(y_sorted == 0)
    tpr = np.concatenate([[0.0], tps / pos])
    fpr = np.concatenate([[0.0], fps / neg])
    return float(np.trapezoid(tpr, fpr))


def compute_pr_auc(y_true: np.ndarray, y_prob: np.ndarray) -> float:
    y_t = np.asarray(y_true, dtype=np.int64)
    y_p = np.asarray(y_prob, dtype=np.float64)
    pos = np.sum(y_t == 1)
    if pos == 0:
        return 0.0
    order = np.argsort(-y_p)
    y_sorted = y_t[order]
    tps = np.cumsum(y_sorted == 1)
    fps = np.cumsum(y_sorted == 0)
    precision = tps / np.maximum(tps + fps, 1)
    recall = tps / pos
    precision = np.concatenate([[1.0], precision])
    recall = np.concatenate([[0.0], recall])
    return float(np.trapezoid(precision, recall))


def evaluate_binary_predictions(
    y_true: np.ndarray,
    y_prob: np.ndarray,
    threshold: float = 0.5,
) -> Dict[str, float]:
    y_t = np.asarray(y_true, dtype=np.int64)
    y_p = np.clip(np.asarray(y_prob, dtype=np.float64), 0.0, 1.0)
    y_hat = (y_p >= threshold).astype(np.int64)

    tp = int(np.sum((y_t == 1) & (y_hat == 1)))
    fp = int(np.sum((y_t == 0) & (y_hat == 1)))
    fn = int(np.sum((y_t == 1) & (y_hat == 0)))

    precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    brier = float(np.mean((y_p - y_t) ** 2))

    return {
        "roc_auc": round(compute_roc_auc(y_t, y_p), 4),
        "pr_auc": round(compute_pr_auc(y_t, y_p), 4),
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "brier_score": round(brier, 4),
    }
