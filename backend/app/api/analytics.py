from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.engine.benchmarks import run_benchmark_comparison
from app.engine.helpers import get_remaining_residue_kg
from app.engine.scheduler import load_entities_from_db
from app.models.field import FarmField
from app.models.operations import (
    CollectionPlan,
    CollectionTask,
    RescueRevision,
    TransportationTrip,
)
from app.models.resource import Resource

router = APIRouter(prefix="/analytics", tags=["Analytics & Benchmarks"])

# Documented conditional emission factors for open agricultural residue burning
# Source: IPCC 2019 Refinement / IARI crop residue open-burning emission studies
CO2E_KG_PER_KG_RESIDUE_BURNED = 1.46
PM25_G_PER_KG_RESIDUE_BURNED = 8.5


class BenchmarkRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    horizon_hours: int = Field(default=24, ge=6, le=168)


@router.get("/impact")
def get_impact_analytics(
    plan_id: str | None = Query(default=None),
    db: Session = Depends(get_db),
):
    fields = db.scalars(select(FarmField)).all()
    resources = db.scalars(select(Resource)).all()

    total_registered_kg = sum(f.residue_kg for f in fields)
    remaining_residue_kg = sum(get_remaining_residue_kg(f) for f in fields)
    cleared_from_fields_kg = sum(
        max(0, f.residue_kg - get_remaining_residue_kg(f)) for f in fields
    )

    plan = None
    if plan_id:
        plan = db.get(CollectionPlan, plan_id)
    if plan is None:
        plan = db.scalars(
            select(CollectionPlan)
            .where(
                CollectionPlan.status == "active",
                CollectionPlan.is_simulation.is_(False),
            )
            .order_by(CollectionPlan.activated_at.desc())
            .limit(1)
        ).first()
    if plan is None:
        plan = db.scalars(
            select(CollectionPlan)
            .where(CollectionPlan.is_simulation.is_(False))
            .order_by(CollectionPlan.created_at.desc())
            .limit(1)
        ).first()

    tasks = (
        db.scalars(
            select(CollectionTask).where(CollectionTask.plan_id == plan.id)
        ).all()
        if plan
        else []
    )
    trips = (
        db.scalars(
            select(TransportationTrip).where(TransportationTrip.plan_id == plan.id)
        ).all()
        if plan
        else []
    )

    scheduled_kg = plan.scheduled_residue_kg if plan else 0
    actual_delivered_kg = max(
        cleared_from_fields_kg,
        sum(t.delivered_kg for t in tasks) if tasks else 0,
    )
    completed_fields_count = sum(
        1 for f in fields if f.status in ("completed", "cleared") or get_remaining_residue_kg(f) == 0
    )
    planned_timely_clearance_pct = (
        round((plan.cleared_fields_count / len(fields)) * 100.0, 1)
        if plan and fields
        else 0.0
    )
    actual_timely_clearance_pct = (
        round((completed_fields_count / len(fields)) * 100.0, 1) if fields else 0.0
    )

    potential_revenue_inr = round(plan.expected_revenue_inr, 2) if plan else 0.0
    operating_cost_inr = round(plan.total_cost_inr, 2) if plan else 0.0
    net_value_inr = round(potential_revenue_inr - operating_cost_inr, 2)

    balers = [
        r for r in resources if r.resource_type == "baler" and r.status == "available"
    ]
    trucks = [
        r for r in resources if r.resource_type == "truck" and r.status == "available"
    ]
    total_baler_hours = sum(
        r.available_until_hour - r.available_from_hour for r in balers
    )
    used_baler_hours = sum(
        t.baling_end_hour - t.baling_start_hour for t in tasks
    )
    baler_util_pct = (
        round((used_baler_hours / total_baler_hours) * 100.0, 1)
        if total_baler_hours > 0
        else 0.0
    )

    total_truck_hours = sum(
        r.available_until_hour - r.available_from_hour for r in trucks
    )
    used_truck_hours = sum(
        tr.unload_end_hour - tr.pickup_start_hour for tr in trips
    )
    truck_util_pct = (
        round((used_truck_hours / total_truck_hours) * 100.0, 1)
        if total_truck_hours > 0
        else 0.0
    )

    revisions = db.scalars(
        select(RescueRevision).where(RescueRevision.is_simulation.is_(False))
    ).all()
    rescued_field_ids = {
        rf.get("field_id")
        for rev in revisions
        for rf in (rev.rescued_fields or [])
        if rf.get("field_id")
    }

    conditional_co2e_avoided_kg = round(
        scheduled_kg * CO2E_KG_PER_KG_RESIDUE_BURNED,
        1,
    )
    conditional_pm25_avoided_kg = round(
        (scheduled_kg * PM25_G_PER_KG_RESIDUE_BURNED) / 1000.0,
        2,
    )

    by_crop: dict[str, dict[str, int]] = {}
    scheduled_field_ids = {t.field_id for t in tasks}
    for f in fields:
        crop = f.crop_type.lower()
        bucket = by_crop.setdefault(
            crop,
            {"crop": crop, "registered_kg": 0, "scheduled_kg": 0, "remaining_kg": 0},
        )
        bucket["registered_kg"] += f.residue_kg
        bucket["remaining_kg"] += get_remaining_residue_kg(f)
        if f.id in scheduled_field_ids:
            bucket["scheduled_kg"] += f.residue_kg

    return {
        "plan_id": plan.id if plan else None,
        "plan_status": plan.status if plan else "none",
        "metrics": {
            "total_registered_residue_kg": total_registered_kg,
            "remaining_residue_kg": remaining_residue_kg,
            "total_scheduled_residue_kg": scheduled_kg,
            "actual_collected_residue_kg": actual_delivered_kg,
            "pending_residue_kg": remaining_residue_kg,
            "timely_clearance_pct": planned_timely_clearance_pct,
            "actual_timely_clearance_pct": actual_timely_clearance_pct,
            "potential_buyer_revenue_inr": potential_revenue_inr,
            "estimated_operating_cost_inr": operating_cost_inr,
            "estimated_net_economic_value_inr": net_value_inr,
            "machinery_utilization_pct": baler_util_pct,
            "transportation_utilization_pct": truck_util_pct,
            "rescued_field_count": len(rescued_field_ids),
            "residue_redirected_kg": scheduled_kg,
        },
        "conditional_emission_estimates": {
            "estimated_avoided_co2e_kg": conditional_co2e_avoided_kg,
            "estimated_avoided_pm25_kg": conditional_pm25_avoided_kg,
            "is_conditional_estimate": True,
            "factors": {
                "co2e_kg_per_kg_residue": CO2E_KG_PER_KG_RESIDUE_BURNED,
                "pm25_g_per_kg_residue": PM25_G_PER_KG_RESIDUE_BURNED,
            },
            "sources": [
                "IPCC 2019 Refinement to the 2006 Guidelines (Open Crop Residue Burning)",
                "IARI / National Policy for Management of Crop Residues emission studies",
            ],
            "disclaimer": (
                "Conditional estimate assuming scheduled residue would otherwise be "
                "open-burned. Does not assert that every scheduled kilogram would "
                "definitively have been burned or represent confirmed field reductions."
            ),
        },
        "by_crop": list(by_crop.values()),
    }


@router.post("/benchmark")
def run_benchmark(
    payload: BenchmarkRequest | None = None,
    db: Session = Depends(get_db),
):
    horizon = payload.horizon_hours if payload else 24
    fields, resources, buyers = load_entities_from_db(db)
    return run_benchmark_comparison(
        fields=fields,
        resources=resources,
        buyers=buyers,
        horizon_hours=horizon,
    )
