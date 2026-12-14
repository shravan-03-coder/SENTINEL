"""Report Generation and Download API routes (PDF and Excel)."""
from pathlib import Path
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import desc
from sqlalchemy.orm import Session

from backend.app.api.deps import get_accessible_dataset, get_current_user
from backend.app.core.security import ensure_dataset_access, record_audit
from backend.app.db.base import get_db
from backend.app.db.models import Dataset, ReportRecord, User
from backend.app.reports.service import generate_report_file

router = APIRouter(prefix="/api/reports", tags=["reports"])


class GenerateReportRequest(BaseModel):
    report_type: str = Field(pattern="^(executive|forecast|customer_risk|scenario)$")
    format: str = Field(pattern="^(pdf|xlsx)$")
    scenario_id: Optional[int] = None


@router.post("/{dataset_id}/generate", status_code=status.HTTP_201_CREATED)
def create_report(
    payload: GenerateReportRequest,
    ds: Dataset = Depends(get_accessible_dataset),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    rec = generate_report_file(
        db=db,
        dataset=ds,
        owner_id=current_user.id,
        report_type=payload.report_type,
        fmt=payload.format,
        scenario_id=payload.scenario_id,
    )
    record_audit(db, current_user.id, "generate_report", "report", str(rec.id), {"type": rec.report_type, "format": rec.format})
    return {
        "id": rec.id,
        "dataset_id": rec.dataset_id,
        "report_type": rec.report_type,
        "format": rec.format,
        "download_url": f"/api/reports/download/{rec.id}",
        "created_at": rec.created_at.isoformat() if rec.created_at else None,
    }


@router.get("/{dataset_id}/list")
def list_reports(
    ds: Dataset = Depends(get_accessible_dataset),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(ReportRecord)
        .filter(ReportRecord.dataset_id == ds.id)
        .order_by(desc(ReportRecord.created_at))
        .limit(30)
        .all()
    )
    return {
        "reports": [
            {
                "id": r.id,
                "dataset_id": r.dataset_id,
                "report_type": r.report_type,
                "format": r.format,
                "download_url": f"/api/reports/download/{r.id}",
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in rows
        ]
    }


@router.get("/download/{report_id}")
def download_report(
    report_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    rec = db.query(ReportRecord).filter(ReportRecord.id == report_id).first()
    if not rec:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report not found.")
    ds = db.query(Dataset).filter(Dataset.id == rec.dataset_id).first()
    ensure_dataset_access(ds, current_user, require_write=False)

    path = Path(rec.file_path)
    if not path.exists():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report file missing from storage.")

    media_type = (
        "application/pdf"
        if rec.format == "pdf"
        else "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    return FileResponse(path=str(path), media_type=media_type, filename=path.name)
