from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.engine.scheduler import (
    PlanConflictError,
    PlanValidationError,
    activate_plan,
    generate_and_persist_plan,
    get_plan_detail,
)
from app.models.operations import CollectionPlan, OptimizationRun
from app.schemas.operations import (
    OptimizationGenerateRequest,
    PlanActivateRequest,
    PlanDetailSchema,
    PlanSummarySchema,
)
from app.services.weather_service import get_weather_forecast

router = APIRouter(prefix="/optimization", tags=["Collection Optimization"])


@router.post("/generate", response_model=PlanDetailSchema)
def generate_collection_plan(
    payload: OptimizationGenerateRequest,
    db: Session = Depends(get_db),
):
    restricted_hours = list(payload.weather_restricted_hours or [])
    if payload.use_live_weather:
        weather = get_weather_forecast(db=db, horizon_hours=payload.horizon_hours)
        weather_hours = weather.get("disruption_flags", {}).get("restricted_hours", [])
        restricted_hours = sorted(set(restricted_hours) | set(weather_hours))

    return generate_and_persist_plan(
        db=db,
        horizon_hours=payload.horizon_hours,
        slot_minutes=payload.slot_minutes,
        weather_restricted_hours=restricted_hours,
        use_osrm=payload.use_osrm,
        field_ids=payload.field_ids,
        is_simulation=payload.is_simulation,
        mode="simulation" if payload.is_simulation else "initial",
    )


@router.get("/plans", response_model=list[PlanSummarySchema])
def list_plans(
    include_simulations: bool = Query(default=True),
    limit: int = Query(default=25, ge=1, le=100),
    db: Session = Depends(get_db),
):
    stmt = select(CollectionPlan)
    if not include_simulations:
        stmt = stmt.where(CollectionPlan.is_simulation.is_(False))
    plans = db.scalars(
        stmt.order_by(CollectionPlan.created_at.desc()).limit(limit)
    ).all()
    return plans


@router.get("/plans/{plan_id}", response_model=PlanDetailSchema)
def get_plan(plan_id: str, db: Session = Depends(get_db)):
    try:
        return get_plan_detail(db, plan_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from None


@router.post("/plans/{plan_id}/activate", response_model=PlanDetailSchema)
def activate_collection_plan(
    plan_id: str,
    payload: PlanActivateRequest | None = None,
    db: Session = Depends(get_db),
):
    try:
        return activate_plan(
            db=db,
            plan_id=plan_id,
            expected_input_revision=(
                payload.expected_input_revision if payload else None
            ),
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from None
    except PlanValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    except PlanConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None
