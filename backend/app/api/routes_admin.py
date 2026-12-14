"""Admin RBAC management, audit log inspection, and platform health routes."""
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import desc
from sqlalchemy.orm import Session

from backend.app.api.deps import get_current_user
from backend.app.core.config import settings
from backend.app.core.security import enforce_roles, record_audit
from backend.app.db.base import get_db
from backend.app.db.models import AuditLog, User

router = APIRouter(prefix="/api", tags=["admin"])


class RoleUpdateRequest(BaseModel):
    role: str = Field(pattern="^(admin|analyst|viewer)$")


@router.get("/health")
def health_check():
    return {
        "status": "ok",
        "app": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "llm_mode": "openai" if (settings.LLM_PROVIDER.lower() == "openai" and bool(settings.OPENAI_API_KEY.strip())) else "local_analytical",
    }


@router.get("/admin/users")
def list_users(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    enforce_roles(current_user, {"admin"})
    users = db.query(User).order_by(User.id).all()
    return {
        "users": [
            {
                "id": u.id,
                "email": u.email,
                "full_name": u.full_name,
                "role": u.role,
                "is_active": u.is_active,
                "created_at": u.created_at.isoformat() if u.created_at else None,
            }
            for u in users
        ]
    }


@router.put("/admin/users/{user_id}/role")
def update_user_role(
    user_id: int,
    payload: RoleUpdateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    enforce_roles(current_user, {"admin"})
    target = db.query(User).filter(User.id == user_id).first()
    if not target:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")
    old_role = target.role
    target.role = payload.role
    db.commit()
    record_audit(db, current_user.id, "update_user_role", "user", str(user_id), {"old_role": old_role, "new_role": payload.role})
    return {"id": target.id, "email": target.email, "role": target.role}


@router.get("/admin/audit-logs")
def get_audit_logs(
    limit: int = 50,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    enforce_roles(current_user, {"admin"})
    logs = db.query(AuditLog).order_by(desc(AuditLog.created_at)).limit(min(limit, 200)).all()
    return {
        "logs": [
            {
                "id": l.id,
                "user_id": l.user_id,
                "action": l.action,
                "resource_type": l.resource_type,
                "resource_id": l.resource_id,
                "details": l.details_json,
                "ip_address": l.ip_address,
                "created_at": l.created_at.isoformat() if l.created_at else None,
            }
            for l in logs
        ]
    }
