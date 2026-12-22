"""Submission CSV writer and strict schema validator for THE BLACKOUT."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

import numpy as np
import pandas as pd

from app.blackout import CHECKPOINT_STEPS, GRID_SIZE, NUM_CELLS
from app.blackout.cleaning import rc_to_cell_id

SUBMISSION_COLUMNS = [
    "scenario_id",
    "cutoff_step",
    "cell_id",
    "p_burning_now",
    "p_affected_now",
    "p_new_affected_3",
    "p_new_affected_6",
]

CELL_ID_RE = re.compile(r"^C\d{4}$")


def build_submission_rows(
    blind_predictions: Dict[str, Dict[int, Dict[str, np.ndarray]]],
) -> pd.DataFrame:
    """Build prediction DataFrame for blind scenarios."""
    cell_ids = [rc_to_cell_id(r, c) for r in range(GRID_SIZE) for c in range(GRID_SIZE)]
    frames: List[pd.DataFrame] = []
    for scenario_id in sorted(blind_predictions.keys()):
        for ck in sorted(blind_predictions[scenario_id].keys()):
            pred = blind_predictions[scenario_id][ck]
            df = pd.DataFrame({
                "scenario_id": scenario_id,
                "cutoff_step": int(ck),
                "cell_id": cell_ids,
                "p_burning_now": np.round(pred["p_burning_now"].reshape(-1), 6),
                "p_affected_now": np.round(pred["p_affected_now"].reshape(-1), 6),
                "p_new_affected_3": np.round(pred["p_new_affected_3"].reshape(-1), 6),
                "p_new_affected_6": np.round(pred["p_new_affected_6"].reshape(-1), 6),
            })
            frames.append(df)
    out = pd.concat(frames, ignore_index=True)
    return out[SUBMISSION_COLUMNS]


def validate_submission(
    df: pd.DataFrame,
    expected_scenarios: Optional[Sequence[str]] = None,
    expected_checkpoints_map: Optional[Dict[str, Sequence[int]]] = None,
    expected_cell_ids: Optional[Sequence[str]] = None,
    tol: float = 1e-6,
) -> Dict[str, Any]:
    """Validate every hard submission constraint against catalog, checkpoints & terrain."""
    prob_cols = ["p_burning_now", "p_affected_now", "p_new_affected_3", "p_new_affected_6"]
    exp_scs = sorted(expected_scenarios) if expected_scenarios is not None else ["BLIND01", "BLIND02"]
    exp_ck_map = (
        {sc: sorted(int(c) for c in expected_checkpoints_map[sc]) for sc in exp_scs}
        if expected_checkpoints_map is not None
        else {sc: list(CHECKPOINT_STEPS) for sc in exp_scs}
    )
    exp_cells = (
        set(str(c) for c in expected_cell_ids)
        if expected_cell_ids is not None
        else {rc_to_cell_id(r, c) for r in range(GRID_SIZE) for c in range(GRID_SIZE)}
    )
    expected_rows = sum(len(exp_ck_map[sc]) * len(exp_cells) for sc in exp_scs)

    issues: List[str] = []
    if list(df.columns) != SUBMISSION_COLUMNS:
        issues.append(f"Column mismatch: {list(df.columns)} != {SUBMISSION_COLUMNS}")
        return {
            "valid": False,
            "rows": int(len(df)),
            "expected_rows": expected_rows,
            "issues": issues,
        }

    if len(df) != expected_rows:
        issues.append(f"Row count mismatch: {len(df)} != {expected_rows}")

    if df.isna().any().any():
        issues.append("NaN values detected in submission.")

    # Check cutoff_step dtype is integer
    if not pd.api.types.is_integer_dtype(df["cutoff_step"]):
        issues.append(f"cutoff_step must be integer dtype, got {df['cutoff_step'].dtype}.")

    # Check numeric dtypes and no inf/-inf
    for c in prob_cols:
        if not pd.api.types.is_numeric_dtype(df[c]):
            issues.append(f"Column {c} must be numeric dtype, got {df[c].dtype}.")
            continue
        vals = df[c].to_numpy(dtype=np.float64)
        if not np.isfinite(vals).all():
            issues.append(f"Non-finite (inf/-inf/NaN) values detected in {c}.")
            continue
        mn, mx = float(vals.min()), float(vals.max())
        if mn < -tol or mx > 1.0 + tol:
            issues.append(f"Column {c} out of [0,1]: min={mn}, max={mx}")

    # Check cell_id format C####
    bad_fmt = int((~df["cell_id"].astype(str).str.match(CELL_ID_RE)).sum())
    if bad_fmt > 0:
        issues.append(f"{bad_fmt} rows have invalid cell_id format (expected C####).")

    # Exact scenario set check
    actual_scs = sorted(str(x) for x in df["scenario_id"].unique())
    if actual_scs != exp_scs:
        issues.append(f"Scenario set mismatch: {actual_scs} != {exp_scs}")

    # Exact checkpoint set per scenario and exact 4,096 unique cells per (scenario, checkpoint)
    for sc in exp_scs:
        sc_df = df[df["scenario_id"] == sc]
        actual_cks = sorted(int(x) for x in sc_df["cutoff_step"].unique())
        if actual_cks != exp_ck_map[sc]:
            issues.append(f"Checkpoint set mismatch for {sc}: {actual_cks} != {exp_ck_map[sc]}")
        for ck in exp_ck_map[sc]:
            sub = sc_df[sc_df["cutoff_step"] == ck]
            actual_cells = set(sub["cell_id"].astype(str))
            missing = exp_cells - actual_cells
            extra = actual_cells - exp_cells
            if missing or extra or len(sub) != len(exp_cells):
                issues.append(
                    f"{sc}@{ck}: cell set mismatch (rows={len(sub)}, missing={len(missing)}, extra={len(extra)})."
                )

    # Structural probability constraints
    mono_violations = int((df["p_new_affected_6"] + tol < df["p_new_affected_3"]).sum())
    if mono_violations > 0:
        issues.append(f"Monotonicity violation p_new_affected_6 < p_new_affected_3 on {mono_violations} rows.")

    burn_gt_aff = int((df["p_burning_now"] > df["p_affected_now"] + tol).sum())
    if burn_gt_aff > 0:
        issues.append(f"Structural violation p_burning_now > p_affected_now on {burn_gt_aff} rows.")

    cap_n3 = int((df["p_new_affected_3"] > (1.0 - df["p_affected_now"]) + tol).sum())
    cap_n6 = int((df["p_new_affected_6"] > (1.0 - df["p_affected_now"]) + tol).sum())
    if cap_n3 > 0 or cap_n6 > 0:
        issues.append(
            f"Upper-bound violation p_new_affected > 1 - p_affected_now (n3={cap_n3}, n6={cap_n6} rows)."
        )

    dup_keys = int(df.duplicated(subset=["scenario_id", "cutoff_step", "cell_id"]).sum())
    if dup_keys > 0:
        issues.append(f"Duplicate (scenario_id, cutoff_step, cell_id) keys: {dup_keys}")

    return {
        "valid": len(issues) == 0,
        "rows": int(len(df)),
        "expected_rows": expected_rows,
        "scenarios": actual_scs,
        "checkpoints": {sc: sorted(int(x) for x in df[df["scenario_id"] == sc]["cutoff_step"].unique()) for sc in actual_scs},
        "mono_violations": mono_violations,
        "burn_gt_aff_violations": burn_gt_aff,
        "new_gt_remaining_violations": cap_n3 + cap_n6,
        "issues": issues,
    }


def write_submission(
    blind_predictions: Dict[str, Dict[int, Dict[str, np.ndarray]]],
    output_path: Path,
    repo_root: Path | None = None,
    expected_scenarios: Optional[Sequence[str]] = None,
    expected_checkpoints_map: Optional[Dict[str, Sequence[int]]] = None,
    expected_cell_ids: Optional[Sequence[str]] = None,
) -> Dict[str, Any]:
    df = build_submission_rows(blind_predictions)
    report = validate_submission(
        df,
        expected_scenarios=expected_scenarios,
        expected_checkpoints_map=expected_checkpoints_map,
        expected_cell_ids=expected_cell_ids,
    )
    if not report["valid"]:
        raise ValueError(f"Submission validation failed: {report['issues']}")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(output_path, index=False, lineterminator="\n")
    if repo_root is not None:
        try:
            report["output_path"] = output_path.resolve().relative_to(repo_root.resolve()).as_posix()
        except ValueError:
            report["output_path"] = output_path.name
    else:
        report["output_path"] = output_path.as_posix()
    report["file_bytes"] = int(output_path.stat().st_size)
    report["line_endings"] = "LF"
    return report
