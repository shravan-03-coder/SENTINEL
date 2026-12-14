"""ML Model Registry, Version Persistence, Evaluation Tracking, and Risk Synthesis."""
from typing import Any, Dict, List, Optional
import joblib
from fastapi import HTTPException, status
from sqlalchemy import desc
from sqlalchemy.orm import Session

from backend.app.core.config import settings
from backend.app.db.models import Dataset, MLModelVersion, ModelEvaluation
from backend.app.ingestion.service import load_dataset_df
from backend.app.ml.anomaly_detection import run_anomaly_detection
from backend.app.ml.churn_model import train_churn_predictor
from backend.app.ml.demand_forecast import train_product_demand_forecaster
from backend.app.ml.revenue_forecast import train_revenue_forecaster
from backend.app.ml.segmentation_model import train_customer_segmentation

TASK_LABELS = {
    "revenue_forecast": "Revenue Forecasting Model",
    "churn_prediction": "Customer Churn Classifier",
    "customer_segmentation": "Customer Segmentation (K-Means)",
    "demand_forecast": "Product Demand Forecaster",
    "anomaly_detection": "Anomaly & Outlier Detector",
}


def train_and_register_model(
    db: Session,
    dataset: Dataset,
    owner_id: int,
    task_type: str,
    params: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Train specified ML module, persist artifact & evaluation metrics, and return structured summary."""
    if task_type not in TASK_LABELS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unknown ML task_type '{task_type}'. Valid: {sorted(TASK_LABELS)}",
        )

    df = load_dataset_df(dataset)
    mapping = dataset.column_mapping_json or {}
    cfg = params or {}

    if task_type == "revenue_forecast":
        result = train_revenue_forecaster(df, mapping, horizon_periods=int(cfg.get("horizon_periods", 6)))
    elif task_type == "churn_prediction":
        result = train_churn_predictor(df, mapping)
    elif task_type == "customer_segmentation":
        k_val = cfg.get("n_clusters")
        result = train_customer_segmentation(df, mapping, n_clusters=int(k_val) if k_val is not None else None)
    elif task_type == "demand_forecast":
        result = train_product_demand_forecaster(df, mapping, horizon_months=int(cfg.get("horizon_months", 3)))
    else:
        result = run_anomaly_detection(df, mapping)

    # Determine next version number for (dataset_id, task_type)
    latest = (
        db.query(MLModelVersion)
        .filter(MLModelVersion.dataset_id == dataset.id, MLModelVersion.task_type == task_type)
        .order_by(desc(MLModelVersion.version))
        .first()
    )
    next_version = (latest.version + 1) if latest else 1

    # Deactivate prior versions of this task for this dataset
    db.query(MLModelVersion).filter(
        MLModelVersion.dataset_id == dataset.id,
        MLModelVersion.task_type == task_type,
        MLModelVersion.is_active == True,  # noqa: E712
    ).update({"is_active": False})

    model_dir = settings.storage_path / "models"
    artifact_path = model_dir / f"ds{dataset.id}_{task_type}_v{next_version}.joblib"
    joblib.dump(result["model_artifact"], artifact_path)

    mv = MLModelVersion(
        dataset_id=dataset.id,
        owner_id=owner_id,
        task_type=task_type,
        model_name=TASK_LABELS[task_type],
        algorithm=result["algorithm"],
        version=next_version,
        artifact_path=str(artifact_path),
        feature_columns_json=result["feature_columns"],
        hyperparams_json=result["hyperparams"],
        training_rows=result["training_rows"],
        test_rows=result["test_rows"],
        leakage_checks_json=result["leakage_checks"],
        limitations_json=result["limitations"],
        predictions_cache_json=result["predictions"],
        is_active=True,
    )
    db.add(mv)
    db.flush()

    m = result["metrics"]
    ev = ModelEvaluation(
        model_version_id=mv.id,
        split_strategy=result["split_strategy"],
        mae=m.get("mae"),
        rmse=m.get("rmse"),
        mape=m.get("mape"),
        r2_score=m.get("r2_score"),
        precision=m.get("precision"),
        recall=m.get("recall"),
        f1_score=m.get("f1_score"),
        roc_auc=m.get("roc_auc"),
        silhouette_score=m.get("silhouette_score"),
        cv_scores_json=result["cv_scores"],
        extra_metrics_json={"model_comparison": result["model_comparison"]},
    )
    db.add(ev)
    db.commit()
    db.refresh(mv)
    db.refresh(ev)

    return serialize_model_version(mv, ev)


def serialize_model_version(mv: MLModelVersion, ev: Optional[ModelEvaluation] = None) -> Dict[str, Any]:
    if ev is None and mv.evaluations:
        ev = mv.evaluations[-1]
    return {
        "id": mv.id,
        "dataset_id": mv.dataset_id,
        "task_type": mv.task_type,
        "model_name": mv.model_name,
        "algorithm": mv.algorithm,
        "version": mv.version,
        "is_active": mv.is_active,
        "training_rows": mv.training_rows,
        "test_rows": mv.test_rows,
        "feature_columns": mv.feature_columns_json,
        "hyperparams": mv.hyperparams_json,
        "leakage_checks": mv.leakage_checks_json,
        "limitations": mv.limitations_json,
        "predictions": mv.predictions_cache_json,
        "created_at": mv.created_at.isoformat() if mv.created_at else None,
        "evaluation": {
            "split_strategy": ev.split_strategy,
            "mae": ev.mae,
            "rmse": ev.rmse,
            "mape": ev.mape,
            "r2_score": ev.r2_score,
            "precision": ev.precision,
            "recall": ev.recall,
            "f1_score": ev.f1_score,
            "roc_auc": ev.roc_auc,
            "silhouette_score": ev.silhouette_score,
            "cv_scores": ev.cv_scores_json,
            "model_comparison": (ev.extra_metrics_json or {}).get("model_comparison", []),
        }
        if ev
        else None,
    }


def get_active_models_map(db: Session, dataset_id: int) -> Dict[str, Dict[str, Any]]:
    models = (
        db.query(MLModelVersion)
        .filter(MLModelVersion.dataset_id == dataset_id, MLModelVersion.is_active == True)  # noqa: E712
        .all()
    )
    return {m.task_type: serialize_model_version(m) for m in models}


def train_all_models_for_dataset(
    db: Session, dataset: Dataset, owner_id: int
) -> Dict[str, Any]:
    """Train all 5 ML modules sequentially, capturing individual task errors gracefully if a dataset lacks a required column."""
    results: Dict[str, Any] = {}
    errors: Dict[str, str] = {}
    for task_type in TASK_LABELS:
        try:
            results[task_type] = train_and_register_model(db, dataset, owner_id, task_type)
        except HTTPException as exc:
            errors[task_type] = str(exc.detail)
    return {"trained": results, "skipped_or_errors": errors}
