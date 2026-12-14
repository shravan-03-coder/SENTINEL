"""Shared ML metrics, validation helpers, and leakage prevention utilities."""
from typing import Any, Dict, List
import numpy as np
from sklearn.metrics import (
    f1_score,
    mean_absolute_error,
    precision_score,
    r2_score,
    recall_score,
    roc_auc_score,
    root_mean_squared_error,
)


def compute_regression_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> Dict[str, float]:
    y_t = np.asarray(y_true, dtype=float)
    y_p = np.asarray(y_pred, dtype=float)
    mae = float(mean_absolute_error(y_t, y_p))
    rmse = float(root_mean_squared_error(y_t, y_p))
    non_zero = np.abs(y_t) > 1e-6
    if np.any(non_zero):
        mape = float(np.mean(np.abs((y_t[non_zero] - y_p[non_zero]) / y_t[non_zero])) * 100.0)
    else:
        mape = 0.0
    r2 = float(r2_score(y_t, y_p)) if len(y_t) >= 2 and np.std(y_t) > 1e-9 else 0.0
    return {
        "mae": round(mae, 4),
        "rmse": round(rmse, 4),
        "mape": round(mape, 2),
        "r2_score": round(r2, 4),
    }


def compute_classification_metrics(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    y_prob: np.ndarray,
) -> Dict[str, float]:
    y_t = np.asarray(y_true, dtype=int)
    y_p = np.asarray(y_pred, dtype=int)
    y_pr = np.asarray(y_prob, dtype=float)

    precision = float(precision_score(y_t, y_p, zero_division=0))
    recall = float(recall_score(y_t, y_p, zero_division=0))
    f1 = float(f1_score(y_t, y_p, zero_division=0))
    if len(np.unique(y_t)) >= 2:
        auc = float(roc_auc_score(y_t, y_pr))
    else:
        auc = 0.5

    return {
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1_score": round(f1, 4),
        "roc_auc": round(auc, 4),
    }


def verify_no_target_leakage(feature_cols: List[str], forbidden_cols: List[str]) -> Dict[str, Any]:
    overlap = sorted(set(feature_cols).intersection(set(forbidden_cols)))
    return {
        "check": "target_column_exclusion",
        "passed": len(overlap) == 0,
        "detail": "No target or post-outcome columns present in feature matrix."
        if len(overlap) == 0
        else f"Leakage detected in columns: {overlap}",
    }
