"""What-If Scenario Simulation API routes."""
from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy import desc
from sqlalchemy.orm import Session

from backend.app.api.deps import get_accessible_dataset, get_current_user
from backend.app.core.rate_limit import limiter
from backend.app.core.security import enforce_roles, record_audit
from backend.app.db.base import get_db
from backend.app.db.models import Dataset, ScenarioRun, User
from backend.app.simulator.service import run_what_if_simulation

router = APIRouter(prefix="/api/simulator", tags=["simulator"])


class ScenarioSimulateRequest(BaseModel):
    name: str = Field(default="Custom Scenario", min_length=2, max_length=200)
    price_change_pct: float = Field(default=0.0, ge=-50.0, le=100.0)
    marketing_change_pct: float = Field(default=0.0, ge=-80.0, le=200.0)
    churn_change_pts: float = Field(default=0.0, ge=-30.0, le=30.0)
    delivery_cost_change_pct: float = Field(default=0.0, ge=-50.0, le=150.0)
    price_elasticity: float = Field(default=-0.85, ge=-3.0, le=0.0)
    marketing_elasticity: float = Field(default=0.22, ge=0.0, le=1.0)
    monte_carlo_runs: int = Field(default=1000, ge=200, le=5000)


@router.post("/{dataset_id}/run")
@limiter.limit("60/minute")
def simulate_scenario(
    request: Request,
    payload: ScenarioSimulateRequest,
    ds: Dataset = Depends(get_accessible_dataset),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    enforce_roles(current_user, {"admin", "analyst", "viewer"})
    result = run_what_if_simulation(
        dataset=ds,
        name=payload.name,
        price_change_pct=payload.price_change_pct,
        marketing_change_pct=payload.marketing_change_pct,
        churn_change_pts=payload.churn_change_pts,
        delivery_cost_change_pct=payload.delivery_cost_change_pct,
        price_elasticity=payload.price_elasticity,
        marketing_elasticity=payload.marketing_elasticity,
        monte_carlo_runs=payload.monte_carlo_runs,
    )

    run_rec = ScenarioRun(
        dataset_id=ds.id,
        owner_id=current_user.id,
        name=result["name"],
        parameters_json=result["parameters"],
        baseline_json=result["baseline"],
        scenario_json=result["scenario"],
        monte_carlo_json=result["monte_carlo"],
        sensitivity_json=result["sensitivity"],
    )
    db.add(run_rec)
    db.commit()
    db.refresh(run_rec)

    record_audit(db, current_user.id, "run_scenario", "scenario", str(run_rec.id), {"name": run_rec.name})
    result["id"] = run_rec.id
    result["created_at"] = run_rec.created_at.isoformat() if run_rec.created_at else None
    return result


@router.get("/{dataset_id}/history")
def list_scenarios(
    ds: Dataset = Depends(get_accessible_dataset),
    db: Session = Depends(get_db),
):
    runs = (
        db.query(ScenarioRun)
        .filter(ScenarioRun.dataset_id == ds.id)
        .order_by(desc(ScenarioRun.created_at))
        .limit(25)
        .all()
    )
    return {
        "scenarios": [
            {
                "id": r.id,
                "name": r.name,
                "parameters": r.parameters_json,
                "baseline": r.baseline_json,
                "scenario": r.scenario_json,
                "monte_carlo": r.monte_carlo_json,
                "sensitivity": r.sensitivity_json,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in runs
        ]
    }
