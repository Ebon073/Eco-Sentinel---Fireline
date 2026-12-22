"""Calibrate wildfire spread-transition coefficients on historical_transitions.csv.

Fits a logistic regression model:
    logit(P_ignite) = intercept + b_fuel * fuel_density + b_moist * moisture
                      + b_slope * slope_deg + b_wind * wind_toward_target_ms
                      + b_dist * (distance_m / 100.0)

Persists fitted parameters to config/blackout_params.json.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss, roc_auc_score

from app.blackout.loader import BlackoutLoader


def fit_spread_parameters(
    loader: BlackoutLoader,
    output_path: Path,
) -> Dict[str, Any]:
    ht = loader.historical_transitions
    if ht is None or ht.empty:
        raise FileNotFoundError("Cleaned historical_transitions_clean.csv not found.")

    X = np.column_stack([
        ht["fuel_density"].to_numpy(dtype=np.float64),
        ht["moisture"].to_numpy(dtype=np.float64),
        ht["slope_deg"].to_numpy(dtype=np.float64),
        ht["wind_toward_target_ms"].to_numpy(dtype=np.float64),
        ht["distance_m"].to_numpy(dtype=np.float64) / 100.0,
    ])
    y = ht["ignited_next_step"].to_numpy(dtype=np.int64)

    clf = LogisticRegression(max_iter=1000)
    clf.fit(X, y)
    probs = clf.predict_proba(X)[:, 1]

    coef = clf.coef_[0]
    params = {
        "model": "logistic_regression_historical_transitions",
        "n_samples": int(len(y)),
        "positive_rate": round(float(np.mean(y)), 4),
        "train_roc_auc": round(float(roc_auc_score(y, probs)), 4),
        "train_brier": round(float(brier_score_loss(y, probs)), 4),
        "intercept": round(float(clf.intercept_[0]), 6),
        "coef_fuel_density": round(float(coef[0]), 6),
        "coef_moisture": round(float(coef[1]), 6),
        "coef_slope_deg": round(float(coef[2]), 6),
        "coef_wind_toward_ms": round(float(coef[3]), 6),
        "coef_distance_norm": round(float(coef[4]), 6),
    }

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(params, indent=2), encoding="utf-8")
    return params


def load_spread_parameters(path: Path) -> Dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))
