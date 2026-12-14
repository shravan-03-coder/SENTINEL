"""Business Intelligence and Custom KPI API routes."""
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.app.api.deps import get_accessible_dataset, get_current_user, get_writable_dataset
from backend.app.bi.service import compute_bi_overview, evaluate_kpi_formula
from backend.app.db.base import get_db
from backend.app.db.models import CustomKPI, Dataset, User
from backend.app.ingestion.service import load_dataset_df

router = APIRouter(prefix="/api/bi", tags=["bi"])


class CustomKPICreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    description: str = Field(default="", max_length=300)
    formula: str = Field(min_length=3, max_length=255)
    unit: str = Field(default="", max_length=32)
    target_value: Optional[float] = None
    warning_threshold: Optional[float] = None
    critical_threshold: Optional[float] = None
    direction: str = Field(default="higher_is_better", pattern="^(higher_is_better|lower_is_better)$")


@router.get("/{dataset_id}/overview")
def get_bi_overview(
    ds: Dataset = Depends(get_accessible_dataset),
    db: Session = Depends(get_db),
):
    custom_kpis = db.query(CustomKPI).filter(CustomKPI.dataset_id == ds.id).all()
    return compute_bi_overview(ds, custom_kpis=custom_kpis)


@router.post("/{dataset_id}/kpis", status_code=status.HTTP_201_CREATED)
def create_custom_kpi(
    payload: CustomKPICreate,
    ds: Dataset = Depends(get_writable_dataset),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    df = load_dataset_df(ds)
    # Validate formula safely against actual dataset columns
    computed_value = evaluate_kpi_formula(df, payload.formula)

    kpi = CustomKPI(
        dataset_id=ds.id,
        owner_id=current_user.id,
        name=payload.name.strip(),
        description=payload.description.strip(),
        formula=payload.formula.strip(),
        unit=payload.unit.strip(),
        target_value=payload.target_value,
        warning_threshold=payload.warning_threshold,
        critical_threshold=payload.critical_threshold,
        direction=payload.direction,
    )
    db.add(kpi)
    db.commit()
    db.refresh(kpi)
    return {
        "id": kpi.id,
        "name": kpi.name,
        "formula": kpi.formula,
        "computed_value": computed_value,
        "unit": kpi.unit,
    }


@router.delete("/{dataset_id}/kpis/{kpi_id}")
def delete_custom_kpi(
    kpi_id: int,
    ds: Dataset = Depends(get_writable_dataset),
    db: Session = Depends(get_db),
):
    kpi = db.query(CustomKPI).filter(CustomKPI.id == kpi_id, CustomKPI.dataset_id == ds.id).first()
    if not kpi:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Custom KPI not found.")
    db.delete(kpi)
    db.commit()
    return {"deleted": True, "kpi_id": kpi_id}
