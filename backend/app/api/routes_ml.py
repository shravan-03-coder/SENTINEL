"""Machine Learning training, evaluation, and model registry API routes."""
from typing import Optional
from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy import desc
from sqlalchemy.orm import Session

from backend.app.api.deps import get_accessible_dataset, get_current_user, get_writable_dataset
from backend.app.core.rate_limit import limiter
from backend.app.core.security import record_audit
from backend.app.db.base import get_db
from backend.app.db.models import Dataset, MLModelVersion, User
from backend.app.ml.registry import (
    get_active_models_map,
    serialize_model_version,
    train_all_models_for_dataset,
    train_and_register_model,
)

router = APIRouter(prefix="/api/ml", tags=["ml"])


class TrainRequest(BaseModel):
    horizon_periods: Optional[int] = Field(default=6, ge=1, le=24)
    horizon_months: Optional[int] = Field(default=3, ge=1, le=12)
    n_clusters: Optional[int] = Field(default=None, ge=2, le=8)


@router.get("/{dataset_id}/models")
def list_active_models(
    ds: Dataset = Depends(get_accessible_dataset),
    db: Session = Depends(get_db),
):
    return {"dataset_id": ds.id, "active_models": get_active_models_map(db, ds.id)}


@router.get("/{dataset_id}/history")
def list_model_history(
    ds: Dataset = Depends(get_accessible_dataset),
    db: Session = Depends(get_db),
):
    versions = (
        db.query(MLModelVersion)
        .filter(MLModelVersion.dataset_id == ds.id)
        .order_by(desc(MLModelVersion.created_at))
        .all()
    )
    return {"dataset_id": ds.id, "versions": [serialize_model_version(m) for m in versions]}


@router.post("/{dataset_id}/train/{task_type}")
@limiter.limit("30/minute")
def train_model(
    request: Request,
    task_type: str,
    payload: Optional[TrainRequest] = None,
    ds: Dataset = Depends(get_writable_dataset),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    params = payload.model_dump(exclude_none=True) if payload else {}
    res = train_and_register_model(db, ds, current_user.id, task_type, params=params)
    record_audit(db, current_user.id, "train_model", "ml_model", str(res["id"]), {"task_type": task_type, "version": res["version"]})
    return res


@router.post("/{dataset_id}/train-all")
@limiter.limit("15/minute")
def train_all_models(
    request: Request,
    ds: Dataset = Depends(get_writable_dataset),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    res = train_all_models_for_dataset(db, ds, current_user.id)
    record_audit(db, current_user.id, "train_all_models", "dataset", str(ds.id), {"trained": list(res["trained"].keys())})
    return res
