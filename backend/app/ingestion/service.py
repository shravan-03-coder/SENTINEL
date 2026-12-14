"""Data ingestion, validation, profiling, cleaning, and external DB connector."""
import io
import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
import numpy as np
import pandas as pd
from fastapi import HTTPException, status
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import Session

from backend.app.core.config import settings
from backend.app.core.logging_config import logger
from backend.app.db.models import Dataset

ALLOWED_EXTENSIONS = {".csv", ".xlsx", ".xls", ".json"}
SAFE_IDENTIFIER_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*(\.[A-Za-z_][A-Za-z0-9_]*)?$")
FORBIDDEN_SQL_RE = re.compile(
    r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|CREATE|TRUNCATE|EXEC|EXECUTE|GRANT|REVOKE|MERGE|CALL|ATTACH|COPY)\b",
    re.IGNORECASE,
)

CANONICAL_SYNONYMS: Dict[str, List[str]] = {
    "date": ["date", "order_date", "transaction_date", "created_at", "timestamp", "period", "invoice_date"],
    "revenue": ["revenue", "sales", "amount", "total_amount", "gmv", "total_sales", "net_sales", "gross_revenue"],
    "cost": ["cost", "cogs", "total_cost", "expense", "expenses"],
    "profit": ["profit", "net_profit", "gross_profit", "margin", "ebitda"],
    "quantity": ["quantity", "qty", "units", "units_sold", "volume", "count"],
    "unit_price": ["unit_price", "price", "selling_price", "item_price"],
    "customer_id": ["customer_id", "client_id", "account_id", "user_id", "customer", "cust_id"],
    "product": ["product", "product_name", "sku", "item", "product_id", "offering"],
    "category": ["category", "product_category", "department", "product_line"],
    "region": ["region", "country", "market", "territory", "area", "state", "geography"],
    "churned": ["churned", "is_churned", "churn", "attrited", "canceled", "cancelled"],
    "marketing_spend": ["marketing_spend", "ad_spend", "marketing_cost", "promo_spend"],
    "delivery_cost": ["delivery_cost", "shipping_cost", "freight", "logistics_cost"],
    "discount_pct": ["discount_pct", "discount", "discount_rate"],
    "support_tickets": ["support_tickets", "tickets", "complaints", "cases"],
    "tenure_months": ["tenure_months", "tenure", "months_active", "account_age"],
}


def sanitize_filename(filename: str) -> str:
    base = Path(filename).name
    cleaned = re.sub(r"[^A-Za-z0-9._-]", "_", base)
    return cleaned or "dataset.csv"


def parse_uploaded_bytes(content: bytes, filename: str) -> Tuple[pd.DataFrame, str]:
    """Parse CSV, Excel, or JSON bytes into a validated DataFrame."""
    max_bytes = settings.MAX_UPLOAD_MB * 1024 * 1024
    if len(content) == 0:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded file is empty.")
    if len(content) > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File exceeds maximum allowed size of {settings.MAX_UPLOAD_MB} MB.",
        )

    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported file format '{ext}'. Supported formats: CSV, Excel (.xlsx/.xls), JSON.",
        )

    try:
        if ext == ".csv":
            df = pd.read_csv(io.BytesIO(content))
            source_type = "csv"
        elif ext in {".xlsx", ".xls"}:
            df = pd.read_excel(io.BytesIO(content))
            source_type = "excel"
        else:
            text_data = content.decode("utf-8")
            try:
                parsed = json.loads(text_data)
                if isinstance(parsed, list):
                    df = pd.DataFrame(parsed)
                elif isinstance(parsed, dict):
                    # Support {"data": [...]} or {"records": [...]} or dict-of-lists
                    for key in ("data", "records", "rows", "items"):
                        if key in parsed and isinstance(parsed[key], list):
                            df = pd.DataFrame(parsed[key])
                            break
                    else:
                        df = pd.DataFrame(parsed)
                else:
                    raise ValueError("JSON root must be an array of records or object.")
            except json.JSONDecodeError:
                # Try NDJSON
                df = pd.read_json(io.StringIO(text_data), lines=True)
            source_type = "json"
    except HTTPException:
        raise
    except Exception as exc:
        logger.warning(f"Failed parsing file '{filename}': {exc}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unable to parse {ext} file: {exc}",
        ) from exc

    if df.empty or len(df.columns) == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Parsed dataset contains zero rows or zero columns.",
        )

    # Normalize column names cleanly
    df.columns = [str(c).strip() for c in df.columns]
    return df, source_type


def load_from_external_db(
    db_type: str,
    host: str,
    port: int,
    database: str,
    username: str,
    password: str,
    table_name: Optional[str] = None,
    select_query: Optional[str] = None,
    limit: int = 50000,
) -> pd.DataFrame:
    """Safely connect to PostgreSQL or MySQL and import tabular data without arbitrary SQL execution."""
    db_type_clean = db_type.lower().strip()
    if db_type_clean not in {"postgresql", "mysql"}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="db_type must be 'postgresql' or 'mysql'.",
        )

    if not table_name and not select_query:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Either table_name or a read-only select_query must be provided.",
        )

    if db_type_clean == "postgresql":
        url = f"postgresql+psycopg2://{username}:{password}@{host}:{port}/{database}"
    else:
        url = f"mysql+pymysql://{username}:{password}@{host}:{port}/{database}"

    safe_limit = max(1, min(int(limit), 100000))
    engine = create_engine(url, pool_pre_ping=True, connect_args={"connect_timeout": 10})

    try:
        with engine.connect() as conn:
            if table_name:
                if not SAFE_IDENTIFIER_RE.match(table_name.strip()):
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="Invalid table_name format.",
                    )
                inspector = inspect(engine)
                schema = None
                tbl = table_name.strip()
                if "." in tbl:
                    schema, tbl = tbl.split(".", 1)
                available = inspector.get_table_names(schema=schema)
                if tbl not in available:
                    raise HTTPException(
                        status_code=status.HTTP_404_NOT_FOUND,
                        detail=f"Table '{table_name}' not found in database.",
                    )
                quoted = f'"{schema}"."{tbl}"' if (db_type_clean == "postgresql" and schema) else (
                    f'"{tbl}"' if db_type_clean == "postgresql" else f"`{tbl}`"
                )
                stmt = text(f"SELECT * FROM {quoted} LIMIT :lim")
                df = pd.read_sql(stmt, conn, params={"lim": safe_limit})
            else:
                q = (select_query or "").strip().rstrip(";")
                if not q.lower().startswith("select "):
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="Only single read-only SELECT queries are permitted.",
                    )
                if ";" in q or FORBIDDEN_SQL_RE.search(q):
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="Query contains forbidden keywords or multiple statements.",
                    )
                wrapped = text(f"SELECT * FROM ({q}) AS sentinel_subq LIMIT :lim")
                df = pd.read_sql(wrapped, conn, params={"lim": safe_limit})
    except HTTPException:
        raise
    except Exception as exc:
        logger.error(f"External DB ingestion failed ({db_type_clean}): {exc}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Database connection/query failed: {exc}",
        ) from exc
    finally:
        engine.dispose()

    if df.empty:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Query returned 0 rows.")
    df.columns = [str(c).strip() for c in df.columns]
    return df


def infer_column_mapping(df: pd.DataFrame) -> Dict[str, Optional[str]]:
    """Map dataset columns to canonical business concepts using synonym + type heuristics."""
    lower_cols = {c.lower().strip(): c for c in df.columns}
    mapping: Dict[str, Optional[str]] = {}

    for canonical, synonyms in CANONICAL_SYNONYMS.items():
        matched = None
        for syn in synonyms:
            if syn in lower_cols:
                matched = lower_cols[syn]
                break
        if matched is None:
            # Substring match fallback
            for lc, orig in lower_cols.items():
                if any(syn == lc or f"_{syn}" in lc or f"{syn}_" in lc for syn in synonyms):
                    matched = orig
                    break
        mapping[canonical] = matched

    # Fallback date detection if none matched by name
    if mapping.get("date") is None:
        for col in df.columns:
            if pd.api.types.is_datetime64_any_dtype(df[col]):
                mapping["date"] = col
                break
            if df[col].dtype == object:
                sample = df[col].dropna().astype(str).head(25)
                if len(sample) > 0:
                    parsed = pd.to_datetime(sample, errors="coerce", format="mixed")
                    if parsed.notna().mean() >= 0.8:
                        mapping["date"] = col
                        break

    return mapping


def profile_dataframe(df: pd.DataFrame, mapping: Optional[Dict[str, Optional[str]]] = None) -> Dict[str, Any]:
    """Generate comprehensive statistical profile, validation status, and cleaning recommendations."""
    n_rows, n_cols = df.shape
    duplicate_rows = int(df.duplicated().sum())
    total_cells = max(1, n_rows * n_cols)
    total_missing = int(df.isna().sum().sum())
    missing_pct_overall = round(float(total_missing / total_cells * 100.0), 2)

    column_profiles: List[Dict[str, Any]] = []
    cleaning_recs: List[Dict[str, Any]] = []

    if duplicate_rows > 0:
        cleaning_recs.append(
            {
                "id": "deduplicate_rows",
                "severity": "medium" if duplicate_rows < n_rows * 0.05 else "high",
                "column": "*",
                "issue": f"Detected {duplicate_rows} exact duplicate rows ({round(duplicate_rows / max(1, n_rows) * 100, 2)}%).",
                "recommendation": "Remove duplicate rows to prevent double-counting revenue and skewed ML weights.",
                "auto_fixable": True,
            }
        )

    date_col = (mapping or {}).get("date")

    for col in df.columns:
        series = df[col]
        missing_count = int(series.isna().sum())
        missing_pct = round(float(missing_count / max(1, n_rows) * 100.0), 2)
        nunique = int(series.nunique(dropna=True))

        is_numeric = bool(pd.api.types.is_numeric_dtype(series))
        is_date = bool(col == date_col or pd.api.types.is_datetime64_any_dtype(series))

        col_info: Dict[str, Any] = {
            "name": col,
            "dtype": str(series.dtype),
            "inferred_role": next((k for k, v in (mapping or {}).items() if v == col), None),
            "missing_count": missing_count,
            "missing_pct": missing_pct,
            "unique_count": nunique,
        }

        if is_numeric:
            clean_s = pd.to_numeric(series, errors="coerce").dropna()
            if len(clean_s) > 0:
                q1 = float(clean_s.quantile(0.25))
                q3 = float(clean_s.quantile(0.75))
                iqr = q3 - q1
                outlier_count = int(((clean_s < (q1 - 1.5 * iqr)) | (clean_s > (q3 + 1.5 * iqr))).sum()) if iqr > 0 else 0
                col_info["stats"] = {
                    "min": round(float(clean_s.min()), 4),
                    "max": round(float(clean_s.max()), 4),
                    "mean": round(float(clean_s.mean()), 4),
                    "median": round(float(clean_s.median()), 4),
                    "std": round(float(clean_s.std(ddof=1)) if len(clean_s) > 1 else 0.0, 4),
                    "iqr_outliers": outlier_count,
                }
                if col == (mapping or {}).get("revenue") and (clean_s < 0).any():
                    neg_count = int((clean_s < 0).sum())
                    cleaning_recs.append(
                        {
                            "id": f"negative_{col}",
                            "severity": "high",
                            "column": col,
                            "issue": f"{neg_count} negative values found in revenue column '{col}'.",
                            "recommendation": "Verify whether negative values are refunds/credits or data entry errors; clip or separate refunds.",
                            "auto_fixable": False,
                        }
                    )
        elif is_date:
            parsed_dates = pd.to_datetime(series, errors="coerce", format="mixed")
            invalid_dates = int(parsed_dates.isna().sum() - missing_count)
            valid_dates = parsed_dates.dropna()
            if len(valid_dates) > 0:
                col_info["date_range"] = {
                    "min": valid_dates.min().strftime("%Y-%m-%d"),
                    "max": valid_dates.max().strftime("%Y-%m-%d"),
                    "span_days": int((valid_dates.max() - valid_dates.min()).days),
                }
            if invalid_dates > 0:
                cleaning_recs.append(
                    {
                        "id": f"invalid_dates_{col}",
                        "severity": "high",
                        "column": col,
                        "issue": f"{invalid_dates} unparseable date values in '{col}'.",
                        "recommendation": "Standardize date formats to ISO-8601 (YYYY-MM-DD) or drop malformed timestamps.",
                        "auto_fixable": True,
                    }
                )
        else:
            top_vals = series.dropna().astype(str).value_counts().head(5)
            col_info["top_values"] = [{"value": str(k), "count": int(v)} for k, v in top_vals.items()]

        if missing_count > 0:
            cleaning_recs.append(
                {
                    "id": f"missing_{col}",
                    "severity": "high" if missing_pct > 15 else "medium" if missing_pct > 2 else "low",
                    "column": col,
                    "issue": f"{missing_count} missing values ({missing_pct}%) in '{col}'.",
                    "recommendation": (
                        "Impute numeric gaps with column median."
                        if is_numeric
                        else ("Drop or forward-fill missing timestamps." if is_date else "Fill missing categories with 'Unknown' or mode.")
                    ),
                    "auto_fixable": True,
                }
            )

        if nunique <= 1 and n_rows > 1:
            cleaning_recs.append(
                {
                    "id": f"constant_{col}",
                    "severity": "low",
                    "column": col,
                    "issue": f"Column '{col}' has <= 1 unique value (zero variance).",
                    "recommendation": "Exclude constant column from ML feature matrices.",
                    "auto_fixable": False,
                }
            )

        column_profiles.append(col_info)

    # Quality score (0-100)
    penalty = min(45.0, missing_pct_overall * 1.8) + min(25.0, (duplicate_rows / max(1, n_rows)) * 100.0)
    if date_col is None:
        penalty += 10.0
    if (mapping or {}).get("revenue") is None:
        penalty += 10.0
    quality_score = round(max(5.0, 100.0 - penalty), 1)

    validation_status = "valid" if quality_score >= 75 else ("needs_cleaning" if quality_score >= 45 else "critical_issues")

    profile = {
        "row_count": n_rows,
        "col_count": n_cols,
        "duplicate_rows": duplicate_rows,
        "total_missing": total_missing,
        "missing_pct": missing_pct_overall,
        "quality_score": quality_score,
        "columns": column_profiles,
    }
    return {
        "profile": profile,
        "cleaning_recommendations": cleaning_recs,
        "validation_status": validation_status,
    }


def apply_auto_cleaning(df: pd.DataFrame, mapping: Dict[str, Optional[str]]) -> Tuple[pd.DataFrame, List[str]]:
    """Apply safe, deterministic cleaning operations and return cleaned DataFrame + log of actions."""
    cleaned = df.copy()
    actions: List[str] = []

    before_rows = len(cleaned)
    cleaned = cleaned.drop_duplicates().reset_index(drop=True)
    removed_dups = before_rows - len(cleaned)
    if removed_dups > 0:
        actions.append(f"Removed {removed_dups} exact duplicate rows.")

    date_col = mapping.get("date")
    if date_col and date_col in cleaned.columns:
        parsed = pd.to_datetime(cleaned[date_col], errors="coerce", format="mixed")
        bad_dates = int(parsed.isna().sum())
        if bad_dates > 0:
            cleaned = cleaned[parsed.notna()].copy()
            parsed = parsed[parsed.notna()]
            actions.append(f"Dropped {bad_dates} rows with invalid/missing '{date_col}'.")
        cleaned[date_col] = parsed.dt.strftime("%Y-%m-%d")

    for col in cleaned.columns:
        if col == date_col:
            continue
        missing = int(cleaned[col].isna().sum())
        if missing == 0:
            continue
        if pd.api.types.is_numeric_dtype(cleaned[col]):
            median_val = cleaned[col].median()
            fill_val = 0.0 if pd.isna(median_val) else float(median_val)
            cleaned[col] = cleaned[col].fillna(fill_val)
            actions.append(f"Imputed {missing} missing values in '{col}' with median ({round(fill_val, 4)}).")
        else:
            cleaned[col] = cleaned[col].fillna("Unknown")
            actions.append(f"Filled {missing} missing values in '{col}' with 'Unknown'.")

    if not actions:
        actions.append("Dataset already clean; standardized column whitespace and date formatting.")
    return cleaned, actions


def save_dataset_record(
    db: Session,
    owner_id: int,
    name: str,
    description: str,
    source_type: str,
    df: pd.DataFrame,
    custom_mapping: Optional[Dict[str, Optional[str]]] = None,
    parent_dataset_id: Optional[int] = None,
    version: int = 1,
    is_shared_org: bool = False,
) -> Dataset:
    """Persist DataFrame to storage and record Dataset metadata in SQLAlchemy."""
    mapping = infer_column_mapping(df)
    if custom_mapping:
        for k, v in custom_mapping.items():
            if v in df.columns or v is None:
                mapping[k] = v

    analysis = profile_dataframe(df, mapping)

    # Create DB record first to get ID
    ds = Dataset(
        owner_id=owner_id,
        name=name.strip(),
        description=description.strip(),
        source_type=source_type,
        file_path="",
        row_count=int(len(df)),
        col_count=int(len(df.columns)),
        columns_json=list(df.columns),
        column_mapping_json=mapping,
        profile_json=analysis["profile"],
        cleaning_recs_json=analysis["cleaning_recommendations"],
        validation_status=analysis["validation_status"],
        version=version,
        parent_dataset_id=parent_dataset_id,
        is_shared_org=is_shared_org,
    )
    db.add(ds)
    db.flush()

    storage_dir = settings.storage_path / "datasets"
    file_path = storage_dir / f"dataset_{ds.id}_v{version}.csv"
    df.to_csv(file_path, index=False)
    ds.file_path = str(file_path)

    db.commit()
    db.refresh(ds)
    return ds


def load_dataset_df(dataset: Dataset) -> pd.DataFrame:
    """Load a persisted dataset safely from disk and parse its mapped date column."""
    path = Path(dataset.file_path)
    if not path.exists():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Dataset storage file is missing on disk.",
        )
    df = pd.read_csv(path)
    date_col = (dataset.column_mapping_json or {}).get("date")
    if date_col and date_col in df.columns:
        df[date_col] = pd.to_datetime(df[date_col], errors="coerce", format="mixed")
    return df
