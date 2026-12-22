"""Ignition prediction model interface (Milestone 6A).

Important scientific honesty rule:
- Never train on simulator-generated labels and present them as historical ignition intelligence.
- When historical wildfire records are supplied, train Logistic Regression (baseline)
  and XGBoost (advanced) using spatially aware validation (block CV).
- When historical wildfire labels are NOT yet supplied, explicitly return status
  'pending_historical_data' and provide a clearly-labelled heuristic environmental
  susceptibility index for UI demonstration.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict

import numpy as np

from app.data.feature_engineering import normalise_layer
from app.data.grid_builder import EnvironmentalGridData
from app.simulation.weather_model import WeatherState


@dataclass
class IgnitionModelResult:
    probability_map: np.ndarray
    mode: str  # "trained_historical" or "heuristic_pending_data"
    model_name: str
    metrics: Dict[str, float] = field(default_factory=dict)
    limitations: str = ""


def compute_heuristic_ignition_susceptibility(
    env: EnvironmentalGridData,
    weather: WeatherState,
) -> IgnitionModelResult:
    """Compute a transparent, rule-based ignition susceptibility index in [0, 1].

    Clearly marked as a heuristic placeholder until historical wildfire labels are supplied
    in datasets/raw/ for Logistic Regression / XGBoost training.
    """
    dryness = np.clip(1.0 - env.fuel_moisture / 0.45, 0.0, 1.0)
    fuel_avail = normalise_layer(env.fuel_load)
    # Mild elevation/slope drying effect
    slope_norm = normalise_layer(env.slope_deg)
    # Weather multiplier
    rh_risk = float(np.clip((100.0 - weather.humidity_pct) / 80.0, 0.1, 1.0))
    temp_risk = float(np.clip((weather.temperature_c - 10.0) / 35.0, 0.1, 1.0))
    wind_risk = float(np.clip(weather.wind_speed_mps / 18.0, 0.05, 1.0))
    weather_idx = 0.45 * rh_risk + 0.35 * temp_risk + 0.20 * wind_risk

    score = (0.50 * dryness + 0.30 * fuel_avail + 0.20 * slope_norm) * (0.45 + 0.55 * weather_idx)
    score[env.fuel_type == 0] = 0.0
    score = np.clip(score, 0.0, 1.0).astype(np.float32)

    return IgnitionModelResult(
        probability_map=score,
        mode="heuristic_pending_data",
        model_name="EnvironmentalSusceptibilityHeuristic (pending historical labels)",
        metrics={},
        limitations=(
            "Historical wildfire ignition labels have not been supplied in datasets/raw/. "
            "This map shows a derived environmental susceptibility index (dryness, fuel load, "
            "slope, weather), NOT a trained ML model evaluated on historical fires."
        ),
    )


def train_historical_ignition_models(
    X: np.ndarray,
    y: np.ndarray,
    spatial_groups: np.ndarray,
) -> Dict[str, Any]:
    """Train Logistic Regression baseline and XGBoost (if installed) with spatial group split.

    Requires real historical labels y in {0, 1} and spatial block IDs to prevent leakage.
    """
    unique_groups = np.unique(spatial_groups)
    if len(unique_groups) < 2:
        raise ValueError("Need at least 2 spatial blocks for leak-free validation.")

    # Hold out one spatial block (roughly 25%) for test
    n_test_blocks = max(1, len(unique_groups) // 4)
    test_blocks = set(unique_groups[-n_test_blocks:])
    test_mask = np.isin(spatial_groups, list(test_blocks))
    train_mask = ~test_mask

    X_train, y_train = X[train_mask], y[train_mask]
    X_test, y_test = X[test_mask], y[test_mask]

    results: Dict[str, Any] = {}
    try:
        from sklearn.linear_model import LogisticRegression  # type: ignore
        from app.prediction.evaluation import evaluate_binary_predictions

        lr = LogisticRegression(max_iter=500)
        lr.fit(X_train, y_train)
        probs = lr.predict_proba(X_test)[:, 1]
        results["logistic_regression"] = evaluate_binary_predictions(y_test, probs)
    except ImportError:
        results["logistic_regression"] = {"error": "scikit-learn not installed"}

    try:
        import xgboost as xgb  # type: ignore
        from app.prediction.evaluation import evaluate_binary_predictions

        model = xgb.XGBClassifier(
            n_estimators=100,
            max_depth=4,
            learning_rate=0.08,
            eval_metric="logloss",
            random_state=42,
        )
        model.fit(X_train, y_train)
        probs = model.predict_proba(X_test)[:, 1]
        results["xgboost"] = evaluate_binary_predictions(y_test, probs)
    except ImportError:
        results["xgboost"] = {"error": "xgboost not installed"}

    return results
