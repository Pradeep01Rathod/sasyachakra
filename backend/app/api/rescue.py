from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.engine.rescue_engine import trigger_rescue
from app.engine.scheduler import PlanConflictError, get_plan_detail
from app.models.operations import DisruptionEvent, RescueRevision
from app.schemas.operations import DisruptionRequest, RescueRevisionResponse

router = APIRouter(prefix="/rescue", tags=["Automatic Deadline Rescue"])


@router.post("/disruptions", response_model=RescueRevisionResponse)
def report_disruption_and_rescue(
    payload: DisruptionRequest,
    db: Session = Depends(get_db),
):
    try:
        return trigger_rescue(
            db=db,
            event_type=payload.event_type,
            target_entity_type=payload.target_entity_type,
            target_entity_id=payload.target_entity_id,
            plan_id=payload.plan_id,
            disruption_hour=payload.disruption_hour,
            new_capacity_kg=payload.new_capacity_kg,
            new_deadline_hour=payload.new_deadline_hour,
            delay_hours=payload.delay_hours,
            restricted_hours=payload.restricted_hours,
            reason=payload.reason,
            is_simulation=payload.is_simulation,
            auto_activate_revised=payload.auto_activate_revised,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    except PlanConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None


@router.get("/events")
def list_rescue_events(
    include_simulations: bool = Query(default=True),
    limit: int = Query(default=25, ge=1, le=100),
    db: Session = Depends(get_db),
):
    stmt = select(RescueRevision)
    if not include_simulations:
        stmt = stmt.where(RescueRevision.is_simulation.is_(False))
    revisions = db.scalars(
        stmt.order_by(RescueRevision.created_at.desc()).limit(limit)
    ).all()

    events_map = {
        e.id: e for e in db.scalars(select(DisruptionEvent)).all()
    }
    results = []
    for rev in revisions:
        ev = events_map.get(rev.disruption_event_id)
        results.append(
            {
                "id": rev.id,
                "disruption_event_id": rev.disruption_event_id,
                "event_type": ev.event_type if ev else "unknown",
                "target_entity_type": ev.target_entity_type if ev else "unknown",
                "target_entity_id": ev.target_entity_id if ev else None,
                "disruption_hour": ev.disruption_hour if ev else 0.0,
                "disruption_reason": (ev.details or {}).get("reason", "") if ev else "",
                "original_plan_id": rev.original_plan_id,
                "revised_plan_id": rev.revised_plan_id,
                "status": rev.status,
                "affected_fields": rev.affected_fields,
                "rescued_fields": rev.rescued_fields,
                "unresolved_fields": rev.unresolved_fields,
                "previous_assignments": rev.previous_assignments,
                "replacement_assignments": rev.replacement_assignments,
                "additional_cost_inr": rev.additional_cost_inr,
                "explanation": rev.explanation,
                "human_intervention_required": rev.human_intervention_required,
                "is_simulation": rev.is_simulation,
                "created_at": rev.created_at,
            }
        )
    return results


@router.get("/events/{revision_id}")
def get_rescue_event(revision_id: str, db: Session = Depends(get_db)):
    rev = db.get(RescueRevision, revision_id)
    if rev is None:
        # Also allow lookup by disruption_event_id
        rev = db.scalars(
            select(RescueRevision).where(
                RescueRevision.disruption_event_id == revision_id
            )
        ).first()
    if rev is None:
        raise HTTPException(status_code=404, detail="Rescue revision not found")

    ev = db.get(DisruptionEvent, rev.disruption_event_id)
    revised_plan = (
        get_plan_detail(db, rev.revised_plan_id) if rev.revised_plan_id else None
    )
    return {
        "id": rev.id,
        "disruption_event_id": rev.disruption_event_id,
        "event_type": ev.event_type if ev else "unknown",
        "disruption_reason": (ev.details or {}).get("reason", "") if ev else "",
        "original_plan_id": rev.original_plan_id,
        "revised_plan_id": rev.revised_plan_id,
        "status": rev.status,
        "affected_fields": rev.affected_fields,
        "rescued_fields": rev.rescued_fields,
        "unresolved_fields": rev.unresolved_fields,
        "previous_assignments": rev.previous_assignments,
        "replacement_assignments": rev.replacement_assignments,
        "additional_cost_inr": rev.additional_cost_inr,
        "explanation": rev.explanation,
        "human_intervention_required": rev.human_intervention_required,
        "is_simulation": rev.is_simulation,
        "created_at": rev.created_at,
        "revised_plan": revised_plan,
    }
