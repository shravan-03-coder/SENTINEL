"""Dataset ingestion, profiling, cleaning, mapping, and historical dataset management routes."""
from pathlib import Path
from typing import Dict, Optional
from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile, status
from pydantic import BaseModel, Field
from sqlalchemy import desc, or_
from sqlalchemy.orm import Session

from backend.app.api.deps import get_accessible_dataset, get_current_user, get_writable_dataset
from backend.app.core.rate_limit import limiter
from backend.app.core.security import enforce_roles, record_audit
from backend.app.db.base import get_db
from backend.app.db.models import Dataset, User
from backend.app.ingestion.sample_data import generate_enterprise_sample_df
from backend.app.ingestion.service import (
    apply_auto_cleaning,
    load_dataset_df,
    load_from_external_db,
    parse_uploaded_bytes,
    profile_dataframe,
    sanitize_filename,
    save_dataset_record,
)

router = APIRouter(prefix="/api/datasets", tags=["datasets"])


class DBImportRequest(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    description: str = Field(default="", max_length=500)
    db_type: str = Field(pattern="^(postgresql|mysql)$")
    host: str = Field(min_length=1, max_length=255)
    port: int = Field(ge=1, le=65535)
    database: str = Field(min_length=1, max_length=120)
    username: str = Field(min_length=1, max_length=120)
    password: str = Field(default="", max_length=255)
    table_name: Optional[str] = None
    select_query: Optional[str] = None
    limit: int = Field(default=50000, ge=1, le=100000)


class MappingUpdateRequest(BaseModel):
    column_mapping: Dict[str, Optional[str]]


def _serialize_dataset(ds: Dataset) -> dict:
    return {
        "id": ds.id,
        "owner_id": ds.owner_id,
        "name": ds.name,
        "description": ds.description,
        "source_type": ds.source_type,
        "row_count": ds.row_count,
        "col_count": ds.col_count,
        "columns": ds.columns_json,
        "column_mapping": ds.column_mapping_json,
        "profile": ds.profile_json,
        "cleaning_recommendations": ds.cleaning_recs_json,
        "validation_status": ds.validation_status,
        "version": ds.version,
        "parent_dataset_id": ds.parent_dataset_id,
        "is_shared_org": ds.is_shared_org,
        "created_at": ds.created_at.isoformat() if ds.created_at else None,
    }


@router.get("")
def list_datasets(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    q = db.query(Dataset)
    if current_user.role != "admin":
        q = q.filter(or_(Dataset.owner_id == current_user.id, Dataset.is_shared_org == True))  # noqa: E712
    items = q.order_by(desc(Dataset.created_at)).all()
    return {"datasets": [_serialize_dataset(d) for d in items]}


@router.post("/upload", status_code=status.HTTP_201_CREATED)
@limiter.limit("30/minute")
async def upload_dataset(
    request: Request,
    file: UploadFile = File(...),
    name: str = Form(""),
    description: str = Form(""),
    is_shared_org: bool = Form(False),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    enforce_roles(current_user, {"admin", "analyst"})
    safe_name = sanitize_filename(file.filename or "upload.csv")
    content = await file.read()
    df, source_type = parse_uploaded_bytes(content, safe_name)

    ds_name = name.strip() or Path(safe_name).stem
    ds = save_dataset_record(
        db=db,
        owner_id=current_user.id,
        name=ds_name,
        description=description,
        source_type=source_type,
        df=df,
        is_shared_org=is_shared_org,
    )
    record_audit(db, current_user.id, "upload_dataset", "dataset", str(ds.id), {"source_type": source_type, "rows": ds.row_count})
    return _serialize_dataset(ds)


@router.post("/load-sample", status_code=status.HTTP_201_CREATED)
def load_sample_dataset(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    enforce_roles(current_user, {"admin", "analyst"})
    df = generate_enterprise_sample_df(seed=42)
    ds = save_dataset_record(
        db=db,
        owner_id=current_user.id,
        name="SENTINEL Enterprise Commerce Dataset (Sample)",
        description="24-month multi-region B2B/B2C historical transactions with seasonal cycles, churn drivers, and margin drift.",
        source_type="sample",
        df=df,
        is_shared_org=True,
    )
    record_audit(db, current_user.id, "load_sample_dataset", "dataset", str(ds.id), {"rows": ds.row_count})
    return _serialize_dataset(ds)


@router.post("/db-import", status_code=status.HTTP_201_CREATED)
def import_from_database(
    payload: DBImportRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    enforce_roles(current_user, {"admin", "analyst"})
    df = load_from_external_db(
        db_type=payload.db_type,
        host=payload.host,
        port=payload.port,
        database=payload.database,
        username=payload.username,
        password=payload.password,
        table_name=payload.table_name,
        select_query=payload.select_query,
        limit=payload.limit,
    )
    ds = save_dataset_record(
        db=db,
        owner_id=current_user.id,
        name=payload.name,
        description=payload.description,
        source_type=payload.db_type,
        df=df,
    )
    record_audit(db, current_user.id, "db_import", "dataset", str(ds.id), {"db_type": payload.db_type, "rows": ds.row_count})
    return _serialize_dataset(ds)


@router.get("/{dataset_id}")
def get_dataset_detail(ds: Dataset = Depends(get_accessible_dataset)):
    return _serialize_dataset(ds)


@router.get("/{dataset_id}/preview")
def preview_dataset(
    limit: int = 50,
    ds: Dataset = Depends(get_accessible_dataset),
):
    df = load_dataset_df(ds)
    safe_limit = max(1, min(limit, 200))
    head_df = df.head(safe_limit).copy()
    for col in head_df.columns:
        if str(head_df[col].dtype).startswith("datetime"):
            head_df[col] = head_df[col].dt.strftime("%Y-%m-%d")
    records = head_df.fillna("").to_dict(orient="records")
    return {"columns": list(head_df.columns), "rows": records, "total_rows": ds.row_count}


@router.put("/{dataset_id}/mapping")
def update_column_mapping(
    payload: MappingUpdateRequest,
    ds: Dataset = Depends(get_writable_dataset),
    db: Session = Depends(get_db),
):
    df = load_dataset_df(ds)
    valid_cols = set(df.columns)
    updated_map = dict(ds.column_mapping_json or {})
    for role, col_name in payload.column_mapping.items():
        if col_name is not None and col_name != "" and col_name not in valid_cols:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Column '{col_name}' does not exist in dataset.",
            )
        updated_map[role] = col_name if col_name else None

    analysis = profile_dataframe(df, updated_map)
    ds.column_mapping_json = updated_map
    ds.profile_json = analysis["profile"]
    ds.cleaning_recs_json = analysis["cleaning_recommendations"]
    ds.validation_status = analysis["validation_status"]
    db.commit()
    db.refresh(ds)
    return _serialize_dataset(ds)


@router.post("/{dataset_id}/clean", status_code=status.HTTP_201_CREATED)
def clean_dataset_create_version(
    ds: Dataset = Depends(get_writable_dataset),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    df = load_dataset_df(ds)
    cleaned_df, actions = apply_auto_cleaning(df, ds.column_mapping_json or {})
    new_ds = save_dataset_record(
        db=db,
        owner_id=current_user.id,
        name=f"{ds.name} (Cleaned)",
        description=f"Auto-cleaned version of dataset #{ds.id}: " + " ".join(actions),
        source_type=ds.source_type,
        df=cleaned_df,
        custom_mapping=ds.column_mapping_json,
        parent_dataset_id=ds.id,
        version=ds.version + 1,
        is_shared_org=ds.is_shared_org,
    )
    record_audit(db, current_user.id, "clean_dataset", "dataset", str(new_ds.id), {"parent_id": ds.id, "actions": actions})
    out = _serialize_dataset(new_ds)
    out["cleaning_actions_applied"] = actions
    return out


@router.delete("/{dataset_id}", status_code=status.HTTP_200_OK)
def delete_dataset(
    ds: Dataset = Depends(get_writable_dataset),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    file_p = Path(ds.file_path)
    ds_id = ds.id
    db.delete(ds)
    db.commit()
    if file_p.exists():
        try:
            file_p.unlink()
        except OSError:
            pass
    record_audit(db, current_user.id, "delete_dataset", "dataset", str(ds_id))
    return {"deleted": True, "dataset_id": ds_id}
