"""Module C: Customer Segmentation using K-Means Clustering & Silhouette Optimization."""
from typing import Any, Dict, List, Optional
import numpy as np
import pandas as pd
from fastapi import HTTPException, status
from sklearn.cluster import KMeans
from sklearn.decomposition import PCA
from sklearn.metrics import silhouette_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler


def train_customer_segmentation(
    df: pd.DataFrame,
    mapping: Dict[str, Any],
    n_clusters: Optional[int] = None,
) -> Dict[str, Any]:
    """Build RFM + Margin customer features, optimize K via Silhouette score, and profile segments."""
    cust_col = mapping.get("customer_id")
    rev_col = mapping.get("revenue")
    if not cust_col or cust_col not in df.columns or not rev_col or rev_col not in df.columns:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Customer segmentation requires mapped 'customer_id' and 'revenue' columns.",
        )

    work = df.copy()
    date_col = mapping.get("date")
    profit_col = mapping.get("profit")
    cost_col = mapping.get("cost")

    work["_rev"] = pd.to_numeric(work[rev_col], errors="coerce").fillna(0.0)
    if profit_col and profit_col in work.columns:
        work["_profit"] = pd.to_numeric(work[profit_col], errors="coerce").fillna(0.0)
    elif cost_col and cost_col in work.columns:
        work["_profit"] = work["_rev"] - pd.to_numeric(work[cost_col], errors="coerce").fillna(0.0)
    else:
        work["_profit"] = work["_rev"] * 0.25

    has_date = bool(date_col and date_col in work.columns)
    if has_date:
        work[date_col] = pd.to_datetime(work[date_col], errors="coerce", format="mixed")
        ref_date = work[date_col].max()
        if pd.isna(ref_date):
            has_date = False

    agg = work.groupby(cust_col, as_index=False).agg(
        frequency=("_rev", "count"),
        monetary=("_rev", "sum"),
        avg_order_value=("_rev", "mean"),
        total_profit=("_profit", "sum"),
    )

    if has_date:
        last_order = work.groupby(cust_col)[date_col].max().reindex(agg[cust_col])
        agg["recency_days"] = np.maximum(0.0, (ref_date - last_order).dt.days.fillna(90.0).values)
    else:
        agg["recency_days"] = 30.0

    agg["margin_pct"] = np.where(agg["monetary"] > 0, agg["total_profit"] / agg["monetary"] * 100.0, 0.0)

    if len(agg) < 8:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="At least 8 unique customers are required for K-Means segmentation.",
        )

    feature_cols = ["recency_days", "frequency", "monetary", "avg_order_value", "margin_pct"]
    X = agg[feature_cols].astype(float).values

    scaler = StandardScaler()
    X_scaled = scaler.fit_transform(X)

    # Evaluate K in [2, min(6, len(agg)-1)]
    max_k = min(6, len(agg) - 1)
    k_evaluations: List[Dict[str, Any]] = []
    best_k = 3 if max_k >= 3 else 2
    best_sil = -1.0

    for k in range(2, max_k + 1):
        km = KMeans(n_clusters=k, n_init=10, random_state=42)
        labels = km.fit_predict(X_scaled)
        sil = float(silhouette_score(X_scaled, labels)) if len(np.unique(labels)) > 1 else 0.0
        k_evaluations.append({"k": k, "silhouette_score": round(sil, 4), "inertia": round(float(km.inertia_), 2)})
        if sil > best_sil:
            best_sil = sil
            best_k = k

    chosen_k = int(n_clusters) if (n_clusters is not None and 2 <= n_clusters <= max_k) else best_k
    pipe = Pipeline([("scaler", StandardScaler()), ("kmeans", KMeans(n_clusters=chosen_k, n_init=10, random_state=42))])
    cluster_ids = pipe.fit_predict(X)
    chosen_sil = float(silhouette_score(pipe.named_steps["scaler"].transform(X), cluster_ids)) if len(np.unique(cluster_ids)) > 1 else 0.0

    agg["cluster"] = cluster_ids

    # PCA 2D projection for scatter plot
    pca = PCA(n_components=2, random_state=42)
    coords = pca.fit_transform(pipe.named_steps["scaler"].transform(X))
    agg["pca_x"] = coords[:, 0]
    agg["pca_y"] = coords[:, 1]

    # Profile clusters and assign meaningful names dynamically by monetary & recency rank
    overall_mon = float(agg["monetary"].median())
    overall_rec = float(agg["recency_days"].median())
    overall_freq = float(agg["frequency"].median())

    profiles = []
    label_map: Dict[int, str] = {}
    for cid, sub in agg.groupby("cluster"):
        med_mon = float(sub["monetary"].mean())
        med_rec = float(sub["recency_days"].mean())
        med_freq = float(sub["frequency"].mean())

        if med_mon >= overall_mon * 1.15 and med_rec <= overall_rec * 1.1:
            seg_name = "Champions & Core Enterprise"
        elif med_mon >= overall_mon and med_rec > overall_rec * 1.1:
            seg_name = "At-Risk High-Value"
        elif med_freq >= overall_freq and med_mon < overall_mon * 1.15:
            seg_name = "Frequent Growth Accounts"
        else:
            seg_name = "Low-Engagement / Occasional"

        # Ensure unique label if collision
        if seg_name in label_map.values():
            seg_name = f"{seg_name} ({cid + 1})"
        label_map[int(cid)] = seg_name

        profiles.append(
            {
                "cluster_id": int(cid),
                "segment_name": seg_name,
                "customer_count": int(len(sub)),
                "share_pct": round(float(len(sub) / len(agg) * 100.0), 1),
                "total_revenue": round(float(sub["monetary"].sum()), 2),
                "avg_monetary": round(med_mon, 2),
                "avg_frequency": round(med_freq, 2),
                "avg_recency_days": round(med_rec, 1),
                "avg_order_value": round(float(sub["avg_order_value"].mean()), 2),
                "avg_margin_pct": round(float(sub["margin_pct"].mean()), 2),
            }
        )

    profiles.sort(key=lambda p: p["total_revenue"], reverse=True)

    sample_points = [
        {
            "customer_id": str(r[cust_col]),
            "cluster_id": int(r["cluster"]),
            "segment_name": label_map[int(r["cluster"])],
            "pca_x": round(float(r["pca_x"]), 3),
            "pca_y": round(float(r["pca_y"]), 3),
            "monetary": round(float(r["monetary"]), 2),
            "frequency": int(r["frequency"]),
            "recency_days": round(float(r["recency_days"]), 1),
        }
        for _, r in agg.head(250).iterrows()
    ]

    return {
        "model_artifact": pipe,
        "algorithm": f"K-Means Clustering (k={chosen_k})",
        "training_rows": int(len(agg)),
        "test_rows": 0,
        "feature_columns": feature_cols,
        "hyperparams": {"n_clusters": chosen_k, "n_init": 10},
        "split_strategy": "Unsupervised Clustering with Silhouette & Elbow Optimization",
        "metrics": {
            "silhouette_score": round(chosen_sil, 4),
            "inertia": round(float(pipe.named_steps["kmeans"].inertia_), 2),
        },
        "cv_scores": {"k_evaluations": k_evaluations},
        "model_comparison": [
            {"algorithm": f"K-Means (k={ev['k']})", "metrics": {"silhouette_score": ev["silhouette_score"]}}
            for ev in k_evaluations
        ],
        "leakage_checks": [
            {
                "check": "standard_scaling_pipeline",
                "passed": True,
                "detail": "Features standardized via zero-mean unit-variance pipeline prior to Euclidean distance clustering.",
            }
        ],
        "limitations": [
            "K-Means assumes roughly spherical clusters in standardized RFM-margin space.",
            "Segment boundaries should be re-fitted after major pricing changes or seasonal shifts.",
        ],
        "predictions": {
            "total_customers": int(len(agg)),
            "chosen_k": chosen_k,
            "silhouette_score": round(chosen_sil, 4),
            "segments": profiles,
            "pca_points": sample_points,
        },
    }
