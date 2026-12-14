"""SQLAlchemy ORM models for SENTINEL platform."""
from datetime import datetime, timezone
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    JSON,
    String,
    Text,
)
from sqlalchemy.orm import relationship
from backend.app.db.base import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(255), unique=True, index=True, nullable=False)
    full_name = Column(String(255), nullable=False)
    hashed_password = Column(String(255), nullable=False)
    role = Column(String(32), nullable=False, default="analyst")  # admin, analyst, viewer
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    datasets = relationship("Dataset", back_populates="owner", cascade="all, delete-orphan")


class Dataset(Base):
    __tablename__ = "datasets"

    id = Column(Integer, primary_key=True, index=True)
    owner_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(255), nullable=False)
    description = Column(Text, default="", nullable=False)
    source_type = Column(String(32), nullable=False)  # csv, excel, json, postgresql, mysql, sample
    file_path = Column(String(512), nullable=False)
    row_count = Column(Integer, default=0, nullable=False)
    col_count = Column(Integer, default=0, nullable=False)
    columns_json = Column(JSON, default=list, nullable=False)
    column_mapping_json = Column(JSON, default=dict, nullable=False)
    profile_json = Column(JSON, default=dict, nullable=False)
    cleaning_recs_json = Column(JSON, default=list, nullable=False)
    validation_status = Column(String(32), default="valid", nullable=False)
    version = Column(Integer, default=1, nullable=False)
    parent_dataset_id = Column(Integer, ForeignKey("datasets.id", ondelete="SET NULL"), nullable=True)
    is_shared_org = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    owner = relationship("User", back_populates="datasets")
    custom_kpis = relationship("CustomKPI", back_populates="dataset", cascade="all, delete-orphan")
    models = relationship("MLModelVersion", back_populates="dataset", cascade="all, delete-orphan")


class CustomKPI(Base):
    __tablename__ = "custom_kpis"

    id = Column(Integer, primary_key=True, index=True)
    dataset_id = Column(Integer, ForeignKey("datasets.id", ondelete="CASCADE"), nullable=False, index=True)
    owner_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    name = Column(String(120), nullable=False)
    description = Column(Text, default="", nullable=False)
    formula = Column(String(255), nullable=False)
    unit = Column(String(32), default="", nullable=False)
    target_value = Column(Float, nullable=True)
    warning_threshold = Column(Float, nullable=True)
    critical_threshold = Column(Float, nullable=True)
    direction = Column(String(32), default="higher_is_better", nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    dataset = relationship("Dataset", back_populates="custom_kpis")


class MLModelVersion(Base):
    __tablename__ = "ml_model_versions"

    id = Column(Integer, primary_key=True, index=True)
    dataset_id = Column(Integer, ForeignKey("datasets.id", ondelete="CASCADE"), nullable=False, index=True)
    owner_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    task_type = Column(String(64), nullable=False, index=True)
    model_name = Column(String(128), nullable=False)
    algorithm = Column(String(128), nullable=False)
    version = Column(Integer, default=1, nullable=False)
    artifact_path = Column(String(512), nullable=False)
    feature_columns_json = Column(JSON, default=list, nullable=False)
    hyperparams_json = Column(JSON, default=dict, nullable=False)
    training_rows = Column(Integer, default=0, nullable=False)
    test_rows = Column(Integer, default=0, nullable=False)
    leakage_checks_json = Column(JSON, default=list, nullable=False)
    limitations_json = Column(JSON, default=list, nullable=False)
    predictions_cache_json = Column(JSON, default=dict, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    dataset = relationship("Dataset", back_populates="models")
    evaluations = relationship("ModelEvaluation", back_populates="model_version", cascade="all, delete-orphan")


class ModelEvaluation(Base):
    __tablename__ = "model_evaluations"

    id = Column(Integer, primary_key=True, index=True)
    model_version_id = Column(Integer, ForeignKey("ml_model_versions.id", ondelete="CASCADE"), nullable=False, index=True)
    split_strategy = Column(String(128), nullable=False)
    mae = Column(Float, nullable=True)
    rmse = Column(Float, nullable=True)
    mape = Column(Float, nullable=True)
    r2_score = Column(Float, nullable=True)
    precision = Column(Float, nullable=True)
    recall = Column(Float, nullable=True)
    f1_score = Column(Float, nullable=True)
    roc_auc = Column(Float, nullable=True)
    silhouette_score = Column(Float, nullable=True)
    cv_scores_json = Column(JSON, default=dict, nullable=False)
    extra_metrics_json = Column(JSON, default=dict, nullable=False)
    evaluated_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    model_version = relationship("MLModelVersion", back_populates="evaluations")


class ScenarioRun(Base):
    __tablename__ = "scenario_runs"

    id = Column(Integer, primary_key=True, index=True)
    dataset_id = Column(Integer, ForeignKey("datasets.id", ondelete="CASCADE"), nullable=False, index=True)
    owner_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    name = Column(String(200), nullable=False)
    parameters_json = Column(JSON, default=dict, nullable=False)
    baseline_json = Column(JSON, default=dict, nullable=False)
    scenario_json = Column(JSON, default=dict, nullable=False)
    monte_carlo_json = Column(JSON, default=dict, nullable=False)
    sensitivity_json = Column(JSON, default=list, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class AdvisorSession(Base):
    __tablename__ = "advisor_sessions"

    id = Column(Integer, primary_key=True, index=True)
    dataset_id = Column(Integer, ForeignKey("datasets.id", ondelete="CASCADE"), nullable=False, index=True)
    owner_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    question = Column(Text, nullable=False)
    agent_trace_json = Column(JSON, default=list, nullable=False)
    report_json = Column(JSON, default=dict, nullable=False)
    llm_mode = Column(String(64), default="local_analytical", nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class ReportRecord(Base):
    __tablename__ = "report_records"

    id = Column(Integer, primary_key=True, index=True)
    dataset_id = Column(Integer, ForeignKey("datasets.id", ondelete="CASCADE"), nullable=False, index=True)
    owner_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    report_type = Column(String(64), nullable=False)  # executive, forecast, customer_risk, scenario
    format = Column(String(16), nullable=False)  # pdf, xlsx
    file_path = Column(String(512), nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    action = Column(String(128), nullable=False)
    resource_type = Column(String(64), nullable=False)
    resource_id = Column(String(64), nullable=True)
    details_json = Column(JSON, default=dict, nullable=False)
    ip_address = Column(String(64), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
