"""Module E: Anomaly Detection (Isolation Forest + Statistical Z-Score / IQR)."""
from typing import Any, Dict, List
import numpy as np
import pandas as pd
from fastapi import HTTPException, status
from sklearn.ensemble import IsolationForest
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import RobustScaler


def run_anomaly_detection(df: pd.DataFrame, mapping: Dict[str, Any]) -> Dict[str, Any]:
    """
    Detect transaction-level multivariate outliers (Isolation Forest + Robust Z-score)
    and daily time-series revenue/order anomalies.
    """
    rev_col = mapping.get("revenue")
    if not rev_col or rev_col not in df.columns:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Anomaly detection requires a mapped 'revenue' column.",
        )

    work = df.copy()
    date_col = mapping.get("date")
    cost_col = mapping.get("cost")
    profit_col = mapping.get("profit")
    qty_col = mapping.get("quantity")
    deliv_col = mapping.get("delivery_cost")
    prod_col = mapping.get("product")
    cust_col = mapping.get("customer_id")

    candidate_features: List[str] = []
    work["_rev"] = pd.to_numeric(work[rev_col], errors="coerce").fillna(0.0)
    candidate_features.append("_rev")

    if cost_col and cost_col in work.columns:
        work["_cost"] = pd.to_numeric(work[cost_col], errors="coerce").fillna(0.0)
        candidate_features.append("_cost")
    if profit_col and profit_col in work.columns:
        work["_profit"] = pd.to_numeric(work[profit_col], errors="coerce").fillna(0.0)
        candidate_features.append("_profit")
    if qty_col and qty_col in work.columns:
        work["_qty"] = pd.to_numeric(work[qty_col], errors="coerce").fillna(1.0)
        candidate_features.append("_qty")
    if deliv_col and deliv_col in work.columns:
        work["_deliv"] = pd.to_numeric(work[deliv_col], errors="coerce").fillna(0.0)
        candidate_features.append("_deliv")

    if len(work) < 15:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="At least 15 rows are required for statistical anomaly detection.",
        )

    X = work[candidate_features].astype(float).values
    pipe = Pipeline([
        ("scaler", RobustScaler()),
        ("iforest", IsolationForest(n_estimators=150, contamination=0.025, random_state=42)),
    ])
    preds = pipe.fit_predict(X)
    scores = -pipe.decision_function(X)  # higher = more anomalous

    # Compute robust medians & MAD for human-readable explanations
    medians = {c: float(work[c].median()) for c in candidate_features}
    mads = {}
    for c in candidate_features:
        mad = float(np.median(np.abs(work[c].values - medians[c])))
        mads[c] = mad if mad > 1e-6 else max(1e-6, float(work[c].std()))

    col_labels = {
        "_rev": "Revenue",
        "_cost": "Cost",
        "_profit": "Profit",
        "_qty": "Quantity",
        "_deliv": "Delivery Cost",
    }

    work["_anom_score"] = scores
    work["_is_anom"] = preds == -1
    anomalous_rows = work[work["_is_anom"]].sort_values("_anom_score", ascending=False).head(40)

    tx_anomalies: List[Dict[str, Any]] = []
    for idx, r in anomalous_rows.iterrows():
        reasons = []
        for c in candidate_features:
            z = abs(float(r[c]) - medians[c]) / (1.4826 * mads[c])
            if z >= 3.0:
                ratio = float(r[c]) / medians[c] if abs(medians[c]) > 1e-6 else 0.0
                reasons.append(f"{col_labels[c]}={round(float(r[c]), 2)} (robust z={round(z, 1)}, {round(ratio, 1)}x median)")
        if not reasons:
            reasons.append("Multivariate combination outlier via Isolation Forest")

        tx_anomalies.append(
            {
                "row_index": int(idx),
                "transaction_id": str(r.get("transaction_id", f"ROW-{idx}")),
                "date": r[date_col].strftime("%Y-%m-%d") if (date_col and date_col in work.columns and pd.notna(r[date_col])) else None,
                "product": str(r[prod_col]) if prod_col and prod_col in work.columns else None,
                "customer_id": str(r[cust_col]) if cust_col and cust_col in work.columns else None,
                "revenue": round(float(r["_rev"]), 2),
                "profit": round(float(r["_profit"]), 2) if "_profit" in work.columns else None,
                "anomaly_score": round(float(r["_anom_score"]), 4),
                "severity": "critical" if float(r["_anom_score"]) > 0.12 else "warning",
                "reasons": reasons,
            }
        )

    # Time-series daily revenue anomalies (Rolling Z-Score)
    daily_anomalies: List[Dict[str, Any]] = []
    if date_col and date_col in work.columns:
        ts = work.dropna(subset=[date_col]).copy()
        ts["_day"] = ts[date_col].dt.strftime("%Y-%m-%d")
        daily = ts.groupby("_day", as_index=False).agg(revenue=("_rev", "sum"), orders=("_rev", "count")).sort_values("_day")
        if len(daily) >= 14:
            roll_mean = daily["revenue"].rolling(14, min_periods=7).mean().shift(1)
            roll_std = daily["revenue"].rolling(14, min_periods=7).std().shift(1).fillna(daily["revenue"].std())
            daily["z_score"] = (daily["revenue"] - roll_mean) / np.maximum(1.0, roll_std)
            outliers = daily[daily["z_score"].abs() >= 2.5].sort_values("z_score", key=lambda s: s.abs(), ascending=False)
            for _, dr in outliers.head(25).iterrows():
                z_v = float(dr["z_score"])
                daily_anomalies.append(
                    {
                        "date": str(dr["_day"]),
                        "revenue": round(float(dr["revenue"]), 2),
                        "orders": int(dr["orders"]),
                        "z_score": round(z_v, 2),
                        "direction": "spike" if z_v > 0 else "drop",
                        "severity": "critical" if abs(z_v) >= 3.5 else "warning",
                    }
                )

    total_flagged = int((preds == -1).sum())
    return {
        "model_artifact": pipe,
        "algorithm": "Isolation Forest + Rolling Z-Score",
        "training_rows": int(len(work)),
        "test_rows": 0,
        "feature_columns": candidate_features,
        "hyperparams": {"n_estimators": 150, "contamination": 0.025, "daily_z_threshold": 2.5},
        "split_strategy": "Unsupervised Outlier Detection (RobustScaler + IsolationForest)",
        "metrics": {
            "silhouette_score": None,
        },
        "cv_scores": {
            "anomaly_rate_pct": round(total_flagged / len(work) * 100.0, 2),
            "daily_spikes_or_drops": len(daily_anomalies),
        },
        "model_comparison": [],
        "leakage_checks": [
            {
                "check": "rolling_prior_window_zscore",
                "passed": True,
                "detail": "Daily Z-score baseline uses strictly shifted (t-1 and earlier) 14-day rolling window.",
            }
        ],
        "limitations": [
            "Contamination prior (2.5%) controls baseline transaction flagging sensitivity.",
            "Flagged records require human analyst review to distinguish fraud/errors from legitimate bulk enterprise deals.",
        ],
        "predictions": {
            "total_transactions_scanned": int(len(work)),
            "flagged_transaction_count": total_flagged,
            "daily_anomaly_count": len(daily_anomalies),
            "transaction_anomalies": tx_anomalies,
            "daily_anomalies": daily_anomalies,
        },
    }
