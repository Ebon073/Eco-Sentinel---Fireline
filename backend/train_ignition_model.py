"""Leakage-free wildfire ignition ML pipeline & model comparison harness.

Compares:
  - dummy         : DummyClassifier baseline (most_frequent / prior)
  - logreg        : Logistic Regression (balanced class weights, scaled pipeline)
  - random_forest : Random Forest Classifier (balanced, nonlinear ensemble)
  - xgboost       : XGBoost Classifier (scale_pos_weight for imbalance)

Integrity rules:
  - Never trains on simulator-generated labels to claim real-world wildfire accuracy.
  - Explicitly tags output JSON with `data_provenance`:
      "synthetic_sample_verification" (for pipeline tests on datasets/sample/)
      or "real_historical_data" (for organiser datasets in datasets/raw/).
  - Validation threshold selection occurs strictly INSIDE each training fold via an
    inner split, never on the held-out test fold.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

from app.config import resolve_path
from app.prediction.evaluation import evaluate_binary_predictions


def classify_risk_band(probability: float) -> str:
    """Illustrative initial risk bands (calibrate against real validation data)."""
    pct = max(0.0, min(100.0, probability * 100.0))
    if pct < 20.0:
        return "Very Low"
    if pct < 40.0:
        return "Low"
    if pct < 60.0:
        return "Moderate"
    if pct < 80.0:
        return "High"
    return "Very High"


def select_operational_threshold(
    y_val: np.ndarray,
    val_probs: np.ndarray,
    min_recall: float = 0.65,
) -> float:
    """Select classification threshold on VALIDATION data (never on test data).

    Maximises F1 among thresholds achieving at least `min_recall`; falls back to
    best overall F1 if no threshold meets `min_recall`.
    """
    best_t = 0.5
    best_f1 = -1.0
    fallback_t = 0.5
    fallback_f1 = -1.0
    y_t = np.asarray(y_val, dtype=np.int64)
    p = np.asarray(val_probs, dtype=np.float64)

    for t in np.linspace(0.10, 0.90, 81):
        y_hat = (p >= t).astype(np.int64)
        tp = int(np.sum((y_t == 1) & (y_hat == 1)))
        fp = int(np.sum((y_t == 0) & (y_hat == 1)))
        fn = int(np.sum((y_t == 1) & (y_hat == 0)))
        prec = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        rec = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        f1 = (2.0 * prec * rec / (prec + rec)) if (prec + rec) > 0 else 0.0
        if f1 > fallback_f1:
            fallback_f1 = f1
            fallback_t = float(t)
        if rec >= min_recall and f1 > best_f1:
            best_f1 = f1
            best_t = float(t)

    return round(best_t if best_f1 >= 0.0 else fallback_t, 3)


def compute_extended_metrics(
    y_true: np.ndarray,
    y_prob: np.ndarray,
    threshold: float = 0.5,
) -> Dict[str, Any]:
    base = evaluate_binary_predictions(y_true, y_prob, threshold=threshold)
    y_t = np.asarray(y_true, dtype=np.int64)
    y_hat = (np.asarray(y_prob, dtype=np.float64) >= threshold).astype(np.int64)

    tp = int(np.sum((y_t == 1) & (y_hat == 1)))
    tn = int(np.sum((y_t == 0) & (y_hat == 0)))
    fp = int(np.sum((y_t == 0) & (y_hat == 1)))
    fn = int(np.sum((y_t == 1) & (y_hat == 0)))
    acc = (tp + tn) / max(len(y_t), 1)
    prec = base["precision"]
    rec = base["recall"]
    f1 = (2.0 * prec * rec / (prec + rec)) if (prec + rec) > 0 else 0.0

    return {
        **base,
        "threshold": round(float(threshold), 3),
        "accuracy": round(acc, 4),
        "f1_score": round(f1, 4),
        "confusion_matrix": {"tp": tp, "tn": tn, "fp": fp, "fn": fn},
    }


def engineer_dataframe(
    rows: List[Dict[str, str]],
    numeric_cols: List[str],
    categorical_cols: List[str],
):
    """Build a Pandas DataFrame with derived features (wind_x, wind_y, temp_dryness_interaction)."""
    import pandas as pd  # type: ignore

    data: Dict[str, Any] = {}
    for c in numeric_cols:
        vals = []
        for r in rows:
            raw = r.get(c, "")
            try:
                vals.append(float(raw) if raw not in ("", None, "NaN", "nan") else np.nan)
            except (TypeError, ValueError):
                vals.append(np.nan)
        data[c] = vals

    for c in categorical_cols:
        data[c] = [r.get(c, "") or None for r in rows]

    df = pd.DataFrame(data)
    eng_num = list(numeric_cols)

    if "temperature_c" in df.columns and "humidity_pct" in df.columns:
        df["temp_dryness_interaction"] = df["temperature_c"] * (100.0 - df["humidity_pct"]) / 100.0
        # Magnus-Tetens vapor pressure deficit (kPa) proxy; preserves NaN for imputer
        es = 0.6108 * np.exp((17.27 * df["temperature_c"]) / (df["temperature_c"] + 237.3))
        df["vapor_pressure_deficit_kpa"] = es * (1.0 - np.clip(df["humidity_pct"], 0.0, 100.0) / 100.0)
        eng_num.extend(["temp_dryness_interaction", "vapor_pressure_deficit_kpa"])

    if "wind_speed_mps" in df.columns and "wind_from_deg" in df.columns:
        rad = np.radians(df["wind_from_deg"])
        df["wind_x"] = df["wind_speed_mps"] * np.cos(rad)
        df["wind_y"] = df["wind_speed_mps"] * np.sin(rad)
        df["wind_dir_sin"] = np.sin(rad)
        df["wind_dir_cos"] = np.cos(rad)
        eng_num.extend(["wind_x", "wind_y", "wind_dir_sin", "wind_dir_cos"])
    elif "wind_from_deg" in df.columns:
        rad = np.radians(df["wind_from_deg"])
        df["wind_dir_sin"] = np.sin(rad)
        df["wind_dir_cos"] = np.cos(rad)
        eng_num.extend(["wind_dir_sin", "wind_dir_cos"])

    return df, eng_num, list(categorical_cols)


def make_spatial_blocks(lats: np.ndarray, lons: np.ndarray, n_blocks: int = 3) -> np.ndarray:
    """Assign observations to non-overlapping geographic blocks to prevent spatial leakage."""
    lat_q = np.unique(np.quantile(lats, np.linspace(0, 1, n_blocks + 1)[1:-1]))
    lon_q = np.unique(np.quantile(lons, np.linspace(0, 1, n_blocks + 1)[1:-1]))
    lat_bins = np.digitize(lats, lat_q)
    lon_bins = np.digitize(lons, lon_q)
    return lat_bins * (len(lon_q) + 1) + lon_bins


def build_pipeline(
    model_type: str,
    numeric_cols: List[str],
    categorical_cols: List[str],
    pos_weight: float = 1.0,
    calibrate: bool = True,
    n_train_samples: int = 100,
):
    """Construct a leakage-free scikit-learn preprocessing + (optionally calibrated) estimator Pipeline."""
    from sklearn.calibration import CalibratedClassifierCV  # type: ignore
    from sklearn.compose import ColumnTransformer  # type: ignore
    from sklearn.dummy import DummyClassifier  # type: ignore
    from sklearn.ensemble import RandomForestClassifier  # type: ignore
    from sklearn.impute import SimpleImputer  # type: ignore
    from sklearn.linear_model import LogisticRegression  # type: ignore
    from sklearn.pipeline import Pipeline  # type: ignore
    from sklearn.preprocessing import OneHotEncoder, StandardScaler  # type: ignore

    transformers = []
    if numeric_cols:
        num_pipe = Pipeline([
            ("imputer", SimpleImputer(strategy="median")),
            ("scaler", StandardScaler()),
        ])
        transformers.append(("num", num_pipe, numeric_cols))
    if categorical_cols:
        cat_pipe = Pipeline([
            ("imputer", SimpleImputer(strategy="most_frequent")),
            ("encoder", OneHotEncoder(handle_unknown="ignore", sparse_output=False)),
        ])
        transformers.append(("cat", cat_pipe, categorical_cols))

    preprocessor = ColumnTransformer(transformers=transformers, remainder="drop")

    if model_type == "dummy":
        estimator = DummyClassifier(strategy="most_frequent")
    elif model_type == "logreg":
        estimator = LogisticRegression(max_iter=500, class_weight="balanced", random_state=42)
    elif model_type == "random_forest":
        estimator = RandomForestClassifier(
            n_estimators=80,
            max_depth=8,
            min_samples_leaf=4,
            class_weight="balanced",
            random_state=42,
            n_jobs=1,
        )
    elif model_type == "xgboost":
        import xgboost as xgb  # type: ignore

        estimator = xgb.XGBClassifier(
            n_estimators=100,
            max_depth=4,
            learning_rate=0.07,
            subsample=0.85,
            colsample_bytree=0.85,
            scale_pos_weight=max(0.25, min(10.0, pos_weight)),
            eval_metric="logloss",
            random_state=42,
            n_jobs=1,
        )
    else:
        raise ValueError(f"Unknown model_type: {model_type}")

    if calibrate and model_type != "dummy" and n_train_samples >= 30:
        clf: Any = CalibratedClassifierCV(estimator=estimator, method="sigmoid", cv=3)
    else:
        clf = estimator

    return Pipeline([("prep", preprocessor), ("clf", clf)])


def _extract_native_importance(clf: Any) -> Optional[np.ndarray]:
    """Extract feature importances from a bare or calibrated classifier."""
    if hasattr(clf, "coef_"):
        return np.abs(clf.coef_[0])
    if hasattr(clf, "feature_importances_"):
        return np.asarray(clf.feature_importances_, dtype=np.float64)
    if hasattr(clf, "calibrated_classifiers_") and clf.calibrated_classifiers_:
        parts = []
        for cc in clf.calibrated_classifiers_:
            est = getattr(cc, "estimator", None)
            if est is not None:
                imp = _extract_native_importance(est)
                if imp is not None:
                    parts.append(imp)
        if parts:
            return np.mean(parts, axis=0)
    return None


def _inner_val_split(train_idx: np.ndarray, y: np.ndarray, groups: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    """Select an inner validation split inside train_idx using a disjoint spatial block when possible."""
    train_blocks = np.unique(groups[train_idx])
    if len(train_blocks) >= 2:
        # Pick a block with both classes present if available
        for b in train_blocks[::-1]:
            va_mask = groups[train_idx] == b
            va_idx = train_idx[va_mask]
            tr_idx = train_idx[~va_mask]
            if len(np.unique(y[tr_idx])) >= 2 and len(np.unique(y[va_idx])) >= 2 and len(va_idx) >= 5:
                return tr_idx, va_idx
    from sklearn.model_selection import StratifiedShuffleSplit  # type: ignore

    sss = StratifiedShuffleSplit(n_splits=1, test_size=0.2, random_state=42)
    for tr_rel, va_rel in sss.split(train_idx, y[train_idx]):
        return train_idx[tr_rel], train_idx[va_rel]
    cut = max(1, int(len(train_idx) * 0.8))
    return train_idx[:cut], train_idx[cut:]


def _compute_pr_curve_points(y_true: np.ndarray, y_prob: np.ndarray, max_points: int = 21) -> List[Dict[str, float]]:
    """Compute downsampled Precision-Recall curve points for JSON/UI diagnostics."""
    from sklearn.metrics import precision_recall_curve  # type: ignore

    prec, rec, _ = precision_recall_curve(y_true, y_prob)
    # precision_recall_curve returns recall decreasing from 1 -> 0; reverse to increasing 0 -> 1
    rec_rev = rec[::-1]
    prec_rev = prec[::-1]
    if len(rec_rev) > max_points:
        idx = np.linspace(0, len(rec_rev) - 1, max_points, dtype=int)
        rec_rev = rec_rev[idx]
        prec_rev = prec_rev[idx]
    return [
        {"recall": round(float(r), 4), "precision": round(float(p), 4)}
        for r, p in zip(rec_rev, prec_rev)
    ]


def _compute_calibration_bins(y_true: np.ndarray, y_prob: np.ndarray, n_bins: int = 8) -> List[Dict[str, Any]]:
    """Compute reliability / calibration curve bins with sample counts."""
    y_t = np.asarray(y_true, dtype=np.int64)
    y_p = np.clip(np.asarray(y_prob, dtype=np.float64), 0.0, 1.0)
    edges = np.linspace(0.0, 1.0, n_bins + 1)
    bins_out: List[Dict[str, Any]] = []
    for i in range(n_bins):
        lo, hi = edges[i], edges[i + 1]
        mask = (y_p >= lo) & (y_p <= hi if i == n_bins - 1 else y_p < hi)
        cnt = int(np.sum(mask))
        if cnt == 0:
            continue
        bins_out.append({
            "bin_low": round(float(lo), 3),
            "bin_high": round(float(hi), 3),
            "mean_predicted": round(float(np.mean(y_p[mask])), 4),
            "fraction_positives": round(float(np.mean(y_t[mask])), 4),
            "count": cnt,
        })
    return bins_out


def evaluate_spatial_block_cv(
    df,
    y: np.ndarray,
    groups: np.ndarray,
    numeric_cols: List[str],
    categorical_cols: List[str],
    model_type: str,
    compute_permutation: bool = True,
) -> Tuple[Dict[str, Any], Optional[Dict[str, float]], Optional[Dict[str, Dict[str, float]]]]:
    """Spatial block CV with strict inner validation threshold selection, calibration, and permutation explainability."""
    unique_groups = np.unique(groups)
    oof_probs = np.zeros(len(y), dtype=np.float64)
    oof_raw_probs = np.zeros(len(y), dtype=np.float64)
    oof_mask = np.zeros(len(y), dtype=bool)
    thresholds: List[float] = []
    per_region_records: List[Dict[str, Any]] = []
    importances: List[np.ndarray] = []
    perm_importances: List[np.ndarray] = []
    train_ms = 0.0
    infer_ms = 0.0
    feature_names_out: Optional[List[str]] = None
    raw_input_cols = numeric_cols + categorical_cols

    for g in unique_groups:
        test_mask = groups == g
        train_idx = np.nonzero(~test_mask)[0]
        if len(np.unique(y[train_idx])) < 2 or np.sum(test_mask) == 0:
            continue

        # Inner split inside training fold ONLY for operational threshold selection
        inner_tr, inner_va = _inner_val_split(train_idx, y, groups)
        if len(np.unique(y[inner_tr])) < 2 or len(inner_va) < 5 or len(np.unique(y[inner_va])) < 2:
            chosen_t = 0.5
        else:
            pos = max(1, int(np.sum(y[inner_tr] == 1)))
            neg = max(1, int(np.sum(y[inner_tr] == 0)))
            inner_pipe = build_pipeline(
                model_type, numeric_cols, categorical_cols, pos_weight=neg / pos,
                calibrate=True, n_train_samples=len(inner_tr),
            )
            inner_pipe.fit(df.iloc[inner_tr], y[inner_tr])
            va_probs = inner_pipe.predict_proba(df.iloc[inner_va])[:, 1]
            chosen_t = select_operational_threshold(y[inner_va], va_probs, min_recall=0.65)
        thresholds.append(chosen_t)

        # Fit final fold pipeline on full training blocks (still completely disjoint from test block)
        pos_full = max(1, int(np.sum(y[train_idx] == 1)))
        neg_full = max(1, int(np.sum(y[train_idx] == 0)))
        pipe = build_pipeline(
            model_type, numeric_cols, categorical_cols, pos_weight=neg_full / pos_full,
            calibrate=True, n_train_samples=len(train_idx),
        )

        t0 = time.perf_counter()
        pipe.fit(df.iloc[train_idx], y[train_idx])
        train_ms += (time.perf_counter() - t0) * 1000.0

        t1 = time.perf_counter()
        probs = pipe.predict_proba(df.loc[test_mask])[:, 1]
        infer_ms += (time.perf_counter() - t1) * 1000.0

        oof_probs[test_mask] = probs
        oof_mask[test_mask] = True
        if compute_permutation and len(np.unique(y[test_mask])) >= 2:
            rm = compute_extended_metrics(y[test_mask], probs, threshold=chosen_t)
            per_region_records.append({
                "region_id": int(g),
                "n_samples": int(np.sum(test_mask)),
                "positive_rate": round(float(np.mean(y[test_mask])), 4),
                "roc_auc": rm["roc_auc"],
                "pr_auc": rm["pr_auc"],
                "f1_score": rm["f1_score"],
                "brier_score": rm["brier_score"],
            })

        # Measure uncalibrated Brier score on same fold for calibration comparison
        if model_type != "dummy":
            raw_pipe = build_pipeline(
                model_type, numeric_cols, categorical_cols, pos_weight=neg_full / pos_full,
                calibrate=False, n_train_samples=len(train_idx),
            )
            raw_pipe.fit(df.iloc[train_idx], y[train_idx])
            oof_raw_probs[test_mask] = raw_pipe.predict_proba(df.loc[test_mask])[:, 1]
        else:
            oof_raw_probs[test_mask] = probs

        clf = pipe.named_steps["clf"]
        if feature_names_out is None:
            try:
                feature_names_out = list(pipe.named_steps["prep"].get_feature_names_out())
            except Exception:
                feature_names_out = numeric_cols + categorical_cols
        native_imp = _extract_native_importance(clf)
        if native_imp is not None:
            importances.append(native_imp)

        if compute_permutation and model_type != "dummy" and len(np.unique(y[test_mask])) >= 2 and np.sum(test_mask) >= 15:
            try:
                from sklearn.inspection import permutation_importance  # type: ignore

                pi = permutation_importance(
                    pipe,
                    df.loc[test_mask, raw_input_cols],
                    y[test_mask],
                    scoring="roc_auc",
                    n_repeats=3,
                    random_state=42,
                    n_jobs=1,
                )
                perm_importances.append(pi.importances_mean)
            except Exception:
                pass

    if not np.any(oof_mask):
        return {"error": "Insufficient class diversity across spatial blocks"}, None, None

    mean_t = float(np.mean(thresholds)) if thresholds else 0.5
    metrics = compute_extended_metrics(y[oof_mask], oof_probs[oof_mask], threshold=mean_t)
    raw_brier = float(np.mean((np.clip(oof_raw_probs[oof_mask], 0.0, 1.0) - y[oof_mask]) ** 2))
    metrics["raw_brier_score"] = round(raw_brier, 4)
    metrics["calibrated"] = model_type != "dummy"
    metrics["training_time_ms"] = round(train_ms, 2)
    metrics["inference_time_ms"] = round(infer_ms, 2)
    metrics["n_folds_evaluated"] = int(len(thresholds))
    metrics["mean_operational_threshold"] = round(mean_t, 3)
    if compute_permutation:
        metrics["pr_curve"] = _compute_pr_curve_points(y[oof_mask], oof_probs[oof_mask])
        metrics["calibration_curve"] = _compute_calibration_bins(y[oof_mask], oof_probs[oof_mask])
        if per_region_records:
            aucs = [r["roc_auc"] for r in per_region_records]
            metrics["spatial_generalization"] = {
                "regions": per_region_records,
                "mean_roc_auc": round(float(np.mean(aucs)), 4),
                "std_roc_auc": round(float(np.std(aucs, ddof=1)) if len(aucs) > 1 else 0.0, 4),
                "min_roc_auc": round(float(np.min(aucs)), 4),
                "max_roc_auc": round(float(np.max(aucs)), 4),
            }

    imp_dict: Optional[Dict[str, float]] = None
    if importances and feature_names_out and len(importances[0]) == len(feature_names_out):
        mean_imp = np.mean(importances, axis=0)
        total = float(np.sum(mean_imp))
        if total > 0:
            mean_imp = mean_imp / total
        pairs = sorted(
            [(name.replace("num__", "").replace("cat__", ""), round(float(val), 4)) for name, val in zip(feature_names_out, mean_imp)],
            key=lambda x: x[1],
            reverse=True,
        )
        imp_dict = dict(pairs)

    perm_dict: Optional[Dict[str, Dict[str, float]]] = None
    if perm_importances and len(perm_importances[0]) == len(raw_input_cols):
        arr = np.asarray(perm_importances, dtype=np.float64)
        means = np.mean(arr, axis=0)
        stds = np.std(arr, axis=0)
        perm_pairs = sorted(
            [
                (col, {"mean_auc_drop": round(float(m), 4), "std": round(float(s), 4)})
                for col, m, s in zip(raw_input_cols, means, stds)
            ],
            key=lambda x: x[1]["mean_auc_drop"],
            reverse=True,
        )
        perm_dict = dict(perm_pairs)

    return metrics, imp_dict, perm_dict


def run_ml_comparison(
    csv_path: Path,
    label_col: str = "label",
    env_cols: Optional[List[str]] = None,
    weather_cols: Optional[List[str]] = None,
    categorical_cols: Optional[List[str]] = None,
    time_col: Optional[str] = None,
    lat_col: str = "latitude",
    lon_col: str = "longitude",
    is_synthetic_verification: bool = False,
) -> Dict[str, Any]:
    rows: List[Dict[str, str]] = []
    with csv_path.open("r", encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh))
    if not rows:
        raise ValueError(f"No rows found in {csv_path}")

    header = set(rows[0].keys())
    env_c = [c for c in (env_cols or ["fuel_moisture", "elevation", "slope_deg", "fuel_load"]) if c in header]
    wea_c = [c for c in (weather_cols or ["temperature_c", "humidity_pct", "wind_speed_mps", "wind_from_deg"]) if c in header]
    cat_c = [c for c in (categorical_cols or []) if c in header]

    df_all, num_all, cat_all = engineer_dataframe(rows, env_c + wea_c, cat_c)
    df_now, num_now, _ = engineer_dataframe(rows, env_c, cat_c)
    y = np.array([int(float(r[label_col])) for r in rows], dtype=np.int64)
    lats = np.array([float(r[lat_col]) for r in rows], dtype=np.float64)
    lons = np.array([float(r[lon_col]) for r in rows], dtype=np.float64)
    groups = make_spatial_blocks(lats, lons, n_blocks=3)

    provenance = "synthetic_sample_verification" if is_synthetic_verification else "real_historical_data"
    disclaimer = (
        "PIPELINE VERIFICATION ONLY — trained on synthetic sample data (datasets/sample/). "
        "Do NOT interpret these metrics as real-world wildfire prediction accuracy."
        if is_synthetic_verification
        else "Trained and evaluated on historical dataset using spatial block cross-validation."
    )

    models_out: Dict[str, Any] = {}
    for model_name in ("dummy", "logreg", "random_forest", "xgboost"):
        try:
            m_with, imp, perm_imp = evaluate_spatial_block_cv(
                df_all, y, groups, num_all, cat_all, model_name, compute_permutation=True
            )
            m_without, _, _ = evaluate_spatial_block_cv(
                df_now, y, groups, num_now, cat_all, model_name, compute_permutation=False
            )
            entry: Dict[str, Any] = {
                "with_weather": m_with,
                "without_weather": m_without,
            }
            if imp:
                entry["feature_importance"] = imp
            if perm_imp:
                entry["permutation_importance"] = perm_imp

            # Untouched final spatial test holdout (outer blocks held out strictly until final evaluation)
            unique_blocks = np.unique(groups)
            if len(unique_blocks) >= 4:
                n_hold = max(1, len(unique_blocks) // 4)
                hold_blocks = unique_blocks[-n_hold:]
                te_mask = np.isin(groups, hold_blocks)
                tr_idx = np.nonzero(~te_mask)[0]
                if len(np.unique(y[tr_idx])) >= 2 and np.sum(te_mask) > 0 and len(np.unique(y[te_mask])) >= 2:
                    in_tr, in_va = _inner_val_split(tr_idx, y, groups)
                    if len(np.unique(y[in_tr])) >= 2 and len(np.unique(y[in_va])) >= 2:
                        pos_in = max(1, int(np.sum(y[in_tr] == 1)))
                        neg_in = max(1, int(np.sum(y[in_tr] == 0)))
                        val_pipe = build_pipeline(
                            model_name, num_all, cat_all, pos_weight=neg_in / pos_in,
                            calibrate=True, n_train_samples=len(in_tr),
                        )
                        val_pipe.fit(df_all.iloc[in_tr], y[in_tr])
                        chosen_t_sp = select_operational_threshold(y[in_va], val_pipe.predict_proba(df_all.iloc[in_va])[:, 1], min_recall=0.65)
                    else:
                        chosen_t_sp = 0.5
                    pos_tr = max(1, int(np.sum(y[tr_idx] == 1)))
                    neg_tr = max(1, int(np.sum(y[tr_idx] == 0)))
                    final_pipe = build_pipeline(
                        model_name, num_all, cat_all, pos_weight=neg_tr / pos_tr,
                        calibrate=True, n_train_samples=len(tr_idx),
                    )
                    t0_s = time.perf_counter()
                    final_pipe.fit(df_all.iloc[tr_idx], y[tr_idx])
                    sp_tr_ms = (time.perf_counter() - t0_s) * 1000.0
                    t1_s = time.perf_counter()
                    sp_probs = final_pipe.predict_proba(df_all.loc[te_mask])[:, 1]
                    sp_in_ms = (time.perf_counter() - t1_s) * 1000.0
                    sp_metrics = compute_extended_metrics(y[te_mask], sp_probs, threshold=chosen_t_sp)
                    sp_metrics["training_time_ms"] = round(sp_tr_ms, 2)
                    sp_metrics["inference_time_ms"] = round(sp_in_ms, 2)
                    entry["final_spatial_holdout"] = sp_metrics

            # Chronological temporal holdout: 70% train / 15% validation (threshold) / 15% untouched final test
            if time_col and time_col in header:
                ts = [r.get(time_col, "") for r in rows]
                order = np.argsort(np.array(ts))
                tr_end = max(1, int(len(order) * 0.70))
                va_end = max(tr_end + 1, int(len(order) * 0.85))
                tr_i = order[:tr_end]
                va_i = order[tr_end:va_end]
                te_i = order[va_end:]
                if len(np.unique(y[tr_i])) >= 2 and len(te_i) > 0:
                    if len(va_i) >= 5 and len(np.unique(y[va_i])) >= 2:
                        pos_v = max(1, int(np.sum(y[tr_i] == 1)))
                        neg_v = max(1, int(np.sum(y[tr_i] == 0)))
                        vp = build_pipeline(
                            model_name, num_all, cat_all, pos_weight=neg_v / pos_v,
                            calibrate=True, n_train_samples=len(tr_i),
                        )
                        vp.fit(df_all.iloc[tr_i], y[tr_i])
                        t_thr = select_operational_threshold(y[va_i], vp.predict_proba(df_all.iloc[va_i])[:, 1], min_recall=0.65)
                    else:
                        t_thr = 0.5
                    tr_full = np.concatenate([tr_i, va_i])
                    pos = max(1, int(np.sum(y[tr_full] == 1)))
                    neg = max(1, int(np.sum(y[tr_full] == 0)))
                    pipe = build_pipeline(
                        model_name, num_all, cat_all, pos_weight=neg / pos,
                        calibrate=True, n_train_samples=len(tr_full),
                    )
                    t0_t = time.perf_counter()
                    pipe.fit(df_all.iloc[tr_full], y[tr_full])
                    t_tr_ms = (time.perf_counter() - t0_t) * 1000.0
                    t1_t = time.perf_counter()
                    probs = pipe.predict_proba(df_all.iloc[te_i])[:, 1]
                    t_in_ms = (time.perf_counter() - t1_t) * 1000.0
                    t_metrics = compute_extended_metrics(y[te_i], probs, threshold=t_thr)
                    t_metrics["training_time_ms"] = round(t_tr_ms, 2)
                    t_metrics["inference_time_ms"] = round(t_in_ms, 2)
                    entry["temporal_holdout"] = t_metrics
            else:
                entry["temporal_holdout"] = {"status": "unavailable_no_timestamp_column"}
            models_out[model_name] = entry
        except ImportError as exc:
            models_out[model_name] = {"error": f"Package unavailable: {exc}"}

    # Feature ablation on the highest-ROC-AUC non-dummy model
    best_model = "logreg"
    best_auc = -1.0
    for m_name in ("logreg", "random_forest", "xgboost"):
        m_auc = models_out.get(m_name, {}).get("with_weather", {}).get("roc_auc", -1.0)
        if m_auc > best_auc:
            best_auc = m_auc
            best_model = m_name

    feature_ablation: Dict[str, Any] = {}
    if best_model in models_out and "with_weather" in models_out[best_model]:
        m_full = models_out[best_model]["with_weather"]
        m_now = models_out[best_model]["without_weather"]
        feature_ablation["all_features"] = {
            "roc_auc": m_full.get("roc_auc"),
            "pr_auc": m_full.get("pr_auc"),
            "brier_score": m_full.get("brier_score"),
            "f1_score": m_full.get("f1_score"),
        }
        feature_ablation["without_weather"] = {
            "roc_auc": m_now.get("roc_auc"),
            "pr_auc": m_now.get("pr_auc"),
            "brier_score": m_now.get("brier_score"),
            "f1_score": m_now.get("f1_score"),
        }
        if wea_c:
            df_w, num_w, _ = engineer_dataframe(rows, wea_c, [])
            mw, _, _ = evaluate_spatial_block_cv(df_w, y, groups, num_w, [], best_model, compute_permutation=False)
            feature_ablation["weather_only"] = {
                "roc_auc": mw.get("roc_auc"),
                "pr_auc": mw.get("pr_auc"),
                "brier_score": mw.get("brier_score"),
                "f1_score": mw.get("f1_score"),
            }
        terrain_c = [c for c in ("elevation", "slope_deg") if c in header]
        if terrain_c:
            df_t, num_t, _ = engineer_dataframe(rows, terrain_c, [])
            mt, _, _ = evaluate_spatial_block_cv(df_t, y, groups, num_t, [], best_model, compute_permutation=False)
            feature_ablation["terrain_only"] = {
                "roc_auc": mt.get("roc_auc"),
                "pr_auc": mt.get("pr_auc"),
                "brier_score": mt.get("brier_score"),
                "f1_score": mt.get("f1_score"),
            }

    return {
        "dataset": str(csv_path.name),
        "data_provenance": provenance,
        "disclaimer": disclaimer,
        "n_samples": int(len(y)),
        "positive_rate": round(float(np.mean(y)), 4),
        "n_spatial_blocks": int(len(np.unique(groups))),
        "engineered_features": num_all + cat_all,
        "selected_model_by_validation": best_model,
        "validation_strategy": "spatial_block_cv_inner_threshold" + (" + temporal_holdout" if (time_col and time_col in header) else ""),
        "models": models_out,
        "feature_ablation": feature_ablation,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Train & compare wildfire ignition ML models")
    parser.add_argument("--data", type=str, default="", help="Path to labelled CSV dataset")
    parser.add_argument("--label-col", type=str, default="label")
    parser.add_argument("--time-col", type=str, default="")
    parser.add_argument("--env-cols", type=str, default="fuel_moisture,elevation,slope_deg,fuel_load")
    parser.add_argument("--weather-cols", type=str, default="temperature_c,humidity_pct,wind_speed_mps,wind_from_deg")
    parser.add_argument("--cat-cols", type=str, default="")
    parser.add_argument("--synthetic-verification", action="store_true", help="Explicitly flag synthetic sample test run")
    parser.add_argument("--output", type=str, default="results/metrics/ignition_ml_report.json")
    args = parser.parse_args()

    if not args.data:
        print(
            "Status: Limited Data — Historical Training Data Not Yet Available.\n"
            "No real dataset supplied in datasets/raw/. Use --data datasets/sample/ignitions_sample.csv "
            "--synthetic-verification ONLY to verify the ML pipeline end-to-end."
        )
        return

    csv_path = Path(args.data)
    if not csv_path.exists():
        raise FileNotFoundError(f"Dataset not found: {csv_path}")

    is_synth = args.synthetic_verification or ("datasets\\sample" in str(csv_path).lower()) or ("datasets/sample" in str(csv_path).lower())
    report = run_ml_comparison(
        csv_path=csv_path,
        label_col=args.label_col,
        env_cols=[c.strip() for c in args.env_cols.split(",") if c.strip()],
        weather_cols=[c.strip() for c in args.weather_cols.split(",") if c.strip()],
        categorical_cols=[c.strip() for c in args.cat_cols.split(",") if c.strip()],
        time_col=args.time_col.strip() or None,
        is_synthetic_verification=is_synth,
    )

    out_path = resolve_path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"Saved ML report ({report['data_provenance']}) -> {out_path}")
    for name, info in report["models"].items():
        if "error" in info:
            print(f"  {name:14s} | ERROR: {info['error']}")
            continue
        m = info["with_weather"]
        print(
            f"  {name:14s} | ROC-AUC={m['roc_auc']:.4f} | PR-AUC={m['pr_auc']:.4f} "
            f"| F1={m['f1_score']:.4f} | Rec={m['recall']:.4f} | Brier={m['brier_score']:.4f} "
            f"| thr={m['threshold']:.2f} | train={m['training_time_ms']:.1f}ms"
        )


if __name__ == "__main__":
    main()
