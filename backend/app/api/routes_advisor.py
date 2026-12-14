"""AI Business Advisor (LangGraph 6-agent workflow) API routes."""
from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy import desc
from sqlalchemy.orm import Session

from backend.app.advisor.graph import run_advisor_workflow
from backend.app.api.deps import get_accessible_dataset, get_current_user
from backend.app.core.rate_limit import limiter
from backend.app.core.security import record_audit
from backend.app.db.base import get_db
from backend.app.db.models import AdvisorSession, Dataset, User

router = APIRouter(prefix="/api/advisor", tags=["advisor"])


class AdvisorQuestionRequest(BaseModel):
    question: str = Field(min_length=5, max_length=1000)


@router.post("/{dataset_id}/ask")
@limiter.limit("30/minute")
def ask_advisor(
    request: Request,
    payload: AdvisorQuestionRequest,
    ds: Dataset = Depends(get_accessible_dataset),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    output = run_advisor_workflow(db=db, dataset=ds, owner_id=current_user.id, question=payload.question.strip())

    session_rec = AdvisorSession(
        dataset_id=ds.id,
        owner_id=current_user.id,
        question=output["question"],
        agent_trace_json=output["agent_trace"],
        report_json=output["report"],
        llm_mode=output["llm_mode"],
    )
    db.add(session_rec)
    db.commit()
    db.refresh(session_rec)

    record_audit(db, current_user.id, "advisor_query", "advisor_session", str(session_rec.id), {"llm_mode": output["llm_mode"]})
    output["id"] = session_rec.id
    output["created_at"] = session_rec.created_at.isoformat() if session_rec.created_at else None
    return output


@router.get("/{dataset_id}/history")
def list_advisor_history(
    ds: Dataset = Depends(get_accessible_dataset),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(AdvisorSession)
        .filter(AdvisorSession.dataset_id == ds.id)
        .order_by(desc(AdvisorSession.created_at))
        .limit(20)
        .all()
    )
    return {
        "sessions": [
            {
                "id": r.id,
                "question": r.question,
                "llm_mode": r.llm_mode,
                "agent_trace": r.agent_trace_json,
                "report": r.report_json,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in rows
        ]
    }
