from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.engine.helpers import get_remaining_residue_kg
from app.engine.risk_engine import assess_fields_risk
from app.models.buyer import Buyer
from app.models.farmer import Farmer
from app.models.field import FarmField
from app.models.hotspot import FireHotspot
from app.models.intelligence import SatelliteSyncRun, WeatherObservation
from app.models.operations import (
    CollectionPlan,
    CollectionTask,
    DisruptionEvent,
    RescueRevision,
)
from app.models.resource import Resource

router = APIRouter(prefix="/dashboard", tags=["Command Centre Dashboard"])


@router.get("/summary")
def get_dashboard_summary(db: Session = Depends(get_db)):
    farmers_count = db.scalar(select(func.count()).select_from(Farmer)) or 0
    fields = db.scalars(select(FarmField)).all()
    resources = db.scalars(select(Resource)).all()
    buyers = db.scalars(select(Buyer)).all()

    total_residue_kg = sum(f.residue_kg for f in fields)
    remaining_residue_kg = sum(get_remaining_residue_kg(f) for f in fields)
    avail_balers = sum(
        1 for r in resources if r.resource_type == "baler" and r.status == "available"
    )
    avail_trucks = sum(
        1 for r in resources if r.resource_type == "truck" and r.status == "available"
    )
    active_buyers = sum(1 for b in buyers if b.status == "active")

    risk_report = assess_fields_risk(db)
    critical_risk_fields = (
        risk_report["risk_summary"]["critical"]
        + risk_report["risk_summary"]["infeasible"]
    )
    approaching_deadlines = sum(
        1
        for item in risk_report["fields"]
        if item["deadline_slack_hours"] is not None
        and item["deadline_slack_hours"] <= 6.0
        and item["remaining_residue_kg"] > 0
    )

    active_plan = db.scalars(
        select(CollectionPlan)
        .where(
            CollectionPlan.status == "active",
            CollectionPlan.is_simulation.is_(False),
        )
        .order_by(CollectionPlan.activated_at.desc())
        .limit(1)
    ).first()

    latest_draft = db.scalars(
        select(CollectionPlan)
        .where(
            CollectionPlan.status == "draft",
            CollectionPlan.is_simulation.is_(False),
        )
        .order_by(CollectionPlan.created_at.desc())
        .limit(1)
    ).first()

    intervention_plan = db.scalars(
        select(CollectionPlan)
        .where(
            CollectionPlan.status == "intervention_required",
            CollectionPlan.is_simulation.is_(False),
        )
        .order_by(CollectionPlan.created_at.desc())
        .limit(1)
    ).first()

    scheduled_kg = active_plan.scheduled_residue_kg if active_plan else 0
    actual_completed_kg = sum(
        max(0, f.residue_kg - get_remaining_residue_kg(f)) for f in fields
    )
    if active_plan:
        active_tasks = db.scalars(
            select(CollectionTask).where(CollectionTask.plan_id == active_plan.id)
        ).all()
        actual_completed_kg = max(
            actual_completed_kg,
            sum(t.delivered_kg for t in active_tasks),
        )

    pending_ops = sum(
        1
        for f in fields
        if f.status in ("pending", "scheduled") and get_remaining_residue_kg(f) > 0
    )

    historical_disruptions = (
        db.scalar(
            select(func.count())
            .select_from(DisruptionEvent)
            .where(DisruptionEvent.is_simulation.is_(False))
        )
        or 0
    )

    revisions = db.scalars(
        select(RescueRevision)
        .where(RescueRevision.is_simulation.is_(False))
        .order_by(RescueRevision.created_at.desc())
    ).all()

    # Count distinct rescued fields instead of summing duplicates across revisions
    rescued_field_ids = {
        rf.get("field_id")
        for rev in revisions
        for rf in (rev.rescued_fields or [])
        if rf.get("field_id")
    }

    # Count only unresolved disruptions (intervention_required plan or latest revision unresolved while no newer active plan exists)
    latest_revision = revisions[0] if revisions else None
    unresolved_disruptions = 0
    if intervention_plan is not None and active_plan is None:
        unresolved_disruptions += 1
    elif (
        latest_revision is not None
        and latest_revision.human_intervention_required
        and (
            active_plan is None
            or (
                active_plan.activated_at is not None
                and latest_revision.created_at > active_plan.activated_at
            )
        )
    ):
        unresolved_disruptions += 1

    hotspots_count = db.scalar(select(func.count()).select_from(FireHotspot)) or 0
    latest_sync = db.scalars(
        select(SatelliteSyncRun).order_by(SatelliteSyncRun.synced_at.desc()).limit(1)
    ).first()
    latest_weather = db.scalars(
        select(WeatherObservation).order_by(WeatherObservation.fetched_at.desc()).limit(1)
    ).first()

    return {
        "counts": {
            "registered_farmers": farmers_count,
            "agricultural_fields": len(fields),
            "total_residue_kg": total_residue_kg,
            "remaining_residue_kg": remaining_residue_kg,
            "available_balers": avail_balers,
            "total_balers": sum(1 for r in resources if r.resource_type == "baler"),
            "available_trucks": avail_trucks,
            "total_trucks": sum(1 for r in resources if r.resource_type == "truck"),
            "active_buyers": active_buyers,
            "total_buyers": len(buyers),
            "fields_approaching_deadlines": approaching_deadlines,
            "critical_risk_fields": critical_risk_fields,
            "scheduled_collection_kg": scheduled_kg,
            "completed_collection_kg": actual_completed_kg,
            "pending_operations": pending_ops,
            "active_disruptions": unresolved_disruptions,
            "unresolved_disruptions": unresolved_disruptions,
            "historical_disruptions": historical_disruptions,
            "rescued_fields": len(rescued_field_ids),
            "stored_satellite_hotspots": hotspots_count,
        },
        "active_plan": (
            {
                "id": active_plan.id,
                "status": active_plan.status,
                "version": active_plan.version,
                "cleared_fields_count": active_plan.cleared_fields_count,
                "unserved_fields_count": active_plan.unserved_fields_count,
                "validator_passed": active_plan.validator_passed,
            }
            if active_plan
            else None
        ),
        "latest_draft_plan": (
            {
                "id": latest_draft.id,
                "status": latest_draft.status,
                "version": latest_draft.version,
                "cleared_fields_count": latest_draft.cleared_fields_count,
                "unserved_fields_count": latest_draft.unserved_fields_count,
                "validator_passed": latest_draft.validator_passed,
            }
            if latest_draft
            else None
        ),
        "intervention_required_plan": (
            {
                "id": intervention_plan.id,
                "status": intervention_plan.status,
                "version": intervention_plan.version,
            }
            if intervention_plan
            else None
        ),
        "latest_rescue": (
            {
                "id": latest_revision.id,
                "status": latest_revision.status,
                "human_intervention_required": latest_revision.human_intervention_required,
                "rescued_count": len(latest_revision.rescued_fields or []),
                "unresolved_count": len(latest_revision.unresolved_fields or []),
                "summary": (latest_revision.explanation or {}).get("summary"),
                "created_at": latest_revision.created_at,
            }
            if latest_revision
            else None
        ),
        "external_freshness": {
            "satellite": (
                {
                    "status": latest_sync.status,
                    "source": latest_sync.source,
                    "synced_at": latest_sync.synced_at,
                }
                if latest_sync
                else None
            ),
            "weather": (
                {
                    "source_status": latest_weather.source_status,
                    "fetched_at": latest_weather.fetched_at,
                    "has_disruption": (latest_weather.disruption_flags or {}).get(
                        "has_disruption", False
                    ),
                }
                if latest_weather
                else None
            ),
        },
    }
