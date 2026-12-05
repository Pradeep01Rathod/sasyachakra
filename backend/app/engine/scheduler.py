import hashlib
import json
import math
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.engine.constraints import validate_schedule
from app.engine.helpers import get_remaining_residue_kg
from app.engine.optimizer import run_milp_optimization
from app.models.buyer import Buyer
from app.models.field import FarmField
from app.models.operations import (
    CollectionPlan,
    CollectionTask,
    OptimizationRun,
    ResourceReservation,
    ResourceReservationSlot,
    TransportationTrip,
)
from app.models.resource import Resource

# Canonical 15-minute lock resolution for database slot uniqueness regardless of optimizer slot_minutes
CANONICAL_LOCK_SLOTS_PER_HOUR = 4


class PlanConflictError(RuntimeError):
    pass


class PlanValidationError(ValueError):
    pass


def compute_input_revision(
    fields: list[dict[str, Any]],
    resources: list[dict[str, Any]],
    buyers: list[dict[str, Any]],
) -> str:
    payload = {
        "fields": sorted(
            [
                {
                    "id": f["id"],
                    "crop_type": f["crop_type"],
                    "residue_kg": f["residue_kg"],
                    "remaining_residue_kg": get_remaining_residue_kg(f),
                    "ready_hour": f["ready_hour"],
                    "deadline_hour": f["deadline_hour"],
                    "status": f["status"],
                }
                for f in fields
            ],
            key=lambda x: x["id"],
        ),
        "resources": sorted(
            [
                {
                    "id": r["id"],
                    "status": r["status"],
                    "processing_kg_per_hour": r["processing_kg_per_hour"],
                    "load_capacity_kg": r["load_capacity_kg"],
                    "available_from_hour": r["available_from_hour"],
                    "available_until_hour": r["available_until_hour"],
                }
                for r in resources
            ],
            key=lambda x: x["id"],
        ),
        "buyers": sorted(
            [
                {
                    "id": b["id"],
                    "status": b["status"],
                    "accepted_crops": sorted(b["accepted_crops"]),
                    "demand_kg": b["demand_kg"],
                    "intake_kg_per_hour": b["intake_kg_per_hour"],
                    "available_from_hour": b["available_from_hour"],
                    "available_until_hour": b["available_until_hour"],
                }
                for b in buyers
            ],
            key=lambda x: x["id"],
        ),
    }
    raw = json.dumps(payload, sort_keys=True)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]


def load_entities_from_db(
    db: Session,
    field_ids: list[str] | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    field_stmt = select(FarmField).order_by(FarmField.deadline_hour, FarmField.id)
    if field_ids:
        field_stmt = field_stmt.where(FarmField.id.in_(field_ids))
    fields_orm = db.scalars(field_stmt).all()
    resources_orm = db.scalars(select(Resource).order_by(Resource.name)).all()
    buyers_orm = db.scalars(select(Buyer).order_by(Buyer.name)).all()

    fields = [
        {
            "id": f.id,
            "farmer_id": f.farmer_id,
            "name": f.name,
            "latitude": f.latitude,
            "longitude": f.longitude,
            "area_hectares": f.area_hectares,
            "crop_type": f.crop_type,
            "residue_kg": f.residue_kg,
            "remaining_residue_kg": get_remaining_residue_kg(f),
            "ready_hour": f.ready_hour,
            "deadline_hour": f.deadline_hour,
            "priority": getattr(f, "priority", 1) or 1,
            "status": f.status,
        }
        for f in fields_orm
    ]
    resources = [
        {
            "id": r.id,
            "name": r.name,
            "resource_type": r.resource_type,
            "operator_name": r.operator_name,
            "latitude": r.latitude,
            "longitude": r.longitude,
            "processing_kg_per_hour": r.processing_kg_per_hour,
            "load_capacity_kg": r.load_capacity_kg,
            "travel_speed_kmph": r.travel_speed_kmph,
            "cost_per_hour": r.cost_per_hour,
            "available_from_hour": r.available_from_hour,
            "available_until_hour": r.available_until_hour,
            "status": r.status,
        }
        for r in resources_orm
    ]
    buyers = [
        {
            "id": b.id,
            "name": b.name,
            "buyer_type": b.buyer_type,
            "latitude": b.latitude,
            "longitude": b.longitude,
            "accepted_crops": list(b.accepted_crops or []),
            "demand_kg": b.demand_kg,
            "intake_kg_per_hour": b.intake_kg_per_hour,
            "price_per_kg": b.price_per_kg,
            "available_from_hour": b.available_from_hour,
            "available_until_hour": b.available_until_hour,
            "status": b.status,
        }
        for b in buyers_orm
    ]
    return fields, resources, buyers


def generate_and_persist_plan(
    db: Session,
    horizon_hours: int = 24,
    slot_minutes: int = 30,
    weather_restricted_hours: list[int] | None = None,
    use_osrm: bool = False,
    field_ids: list[str] | None = None,
    is_simulation: bool = False,
    mode: str = "initial",
    parent_plan_id: str | None = None,
    locked_reservations: list[dict[str, Any]] | None = None,
    previous_assignments: dict[str, dict[str, Any]] | None = None,
    buyer_committed_kg: dict[str, int] | None = None,
    custom_fields: list[dict[str, Any]] | None = None,
    custom_resources: list[dict[str, Any]] | None = None,
    custom_buyers: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    if custom_fields is not None and custom_resources is not None and custom_buyers is not None:
        fields, resources, buyers = custom_fields, custom_resources, custom_buyers
    else:
        fields, resources, buyers = load_entities_from_db(db, field_ids=field_ids)

    weather_hours = sorted(set(int(h) for h in (weather_restricted_hours or [])))
    input_rev = compute_input_revision(fields, resources, buyers)
    result = run_milp_optimization(
        fields=fields,
        resources=resources,
        buyers=buyers,
        horizon_hours=horizon_hours,
        slot_minutes=slot_minutes,
        weather_restricted_hours=weather_hours,
        use_osrm=use_osrm,
        locked_reservations=locked_reservations,
        previous_assignments=previous_assignments,
        buyer_committed_kg=buyer_committed_kg,
        mode=mode,
    )

    now = datetime.now(timezone.utc)
    run = OptimizationRun(
        id=str(uuid4()),
        mode=mode,
        status=result["solver_status"],
        solver_name="scipy_milp",
        horizon_hours=horizon_hours,
        slot_minutes=slot_minutes,
        time_origin=now,
        runtime_ms=result["runtime_ms"],
        objective_summary=result["objective_summary"],
        weather_restricted_hours=weather_hours,
        use_osrm=use_osrm,
        input_snapshot_hash=input_rev,
        is_simulation=is_simulation,
    )
    db.add(run)
    db.flush()

    version = 1
    if parent_plan_id:
        parent = db.get(CollectionPlan, parent_plan_id)
        if parent:
            version = parent.version + 1

    total_residue = sum(int(f["residue_kg"]) for f in fields)
    plan = CollectionPlan(
        id=str(uuid4()),
        run_id=run.id,
        version=version,
        parent_plan_id=parent_plan_id,
        status="draft",
        is_simulation=is_simulation,
        input_revision=input_rev,
        total_residue_kg=total_residue,
        scheduled_residue_kg=result["objective_summary"]["scheduled_kg"],
        completed_residue_kg=0,
        total_cost_inr=result["objective_summary"]["total_cost_inr"],
        expected_revenue_inr=result["objective_summary"]["expected_revenue_inr"],
        cleared_fields_count=result["objective_summary"]["cleared_fields"],
        unserved_fields_count=len(result["unserved_fields"]),
        validator_passed=result["validator_passed"],
        validator_notes={"errors": result["validator_errors"]},
        unserved_explanations=result["unserved_fields"],
    )
    db.add(plan)
    db.flush()

    for task_d in result["tasks"]:
        db.add(
            CollectionTask(
                id=task_d["id"],
                plan_id=plan.id,
                field_id=task_d["field_id"],
                baler_id=task_d["baler_id"],
                buyer_id=task_d["buyer_id"],
                assigned_kg=task_d["assigned_kg"],
                baling_start_hour=task_d["baling_start_hour"],
                baling_end_hour=task_d["baling_end_hour"],
                clearance_hour=task_d["clearance_hour"],
                delivery_hour=task_d["delivery_hour"],
                deadline_slack_hours=task_d["deadline_slack_hours"],
                operating_cost_inr=task_d["operating_cost_inr"],
                expected_revenue_inr=task_d["expected_revenue_inr"],
                status=task_d["status"],
                baled_kg=0,
                loaded_kg=0,
                delivered_kg=0,
                completed_kg=task_d["completed_kg"],
                notes=task_d["notes"],
            )
        )

    for trip_d in result["trips"]:
        db.add(
            TransportationTrip(
                id=trip_d["id"],
                plan_id=plan.id,
                task_id=trip_d["task_id"],
                field_id=trip_d["field_id"],
                truck_id=trip_d["truck_id"],
                buyer_id=trip_d["buyer_id"],
                trip_number=trip_d["trip_number"],
                load_kg=trip_d["load_kg"],
                pickup_start_hour=trip_d["pickup_start_hour"],
                arrival_buyer_hour=trip_d["arrival_buyer_hour"],
                unload_end_hour=trip_d["unload_end_hour"],
                distance_km=trip_d["distance_km"],
                distance_source=trip_d["distance_source"],
                trip_cost_inr=trip_d["trip_cost_inr"],
                pickup_kg=0,
                delivered_kg=0,
                status=trip_d["status"],
            )
        )

    db.commit()
    return get_plan_detail(db, plan.id)


def activate_plan(
    db: Session,
    plan_id: str,
    expected_input_revision: str | None = None,
) -> dict[str, Any]:
    plan = db.get(CollectionPlan, plan_id)
    if plan is None:
        raise ValueError("Collection plan not found")
    if plan.is_simulation:
        raise PlanValidationError("Simulation plans cannot be activated as operational plans")
    if not plan.validator_passed:
        raise PlanValidationError("Cannot activate a plan that failed independent validation")
    if plan.status == "active":
        return get_plan_detail(db, plan.id)
    if plan.status in ("superseded", "intervention_required", "suspended"):
        raise PlanConflictError(
            f"Plan with status '{plan.status}' cannot be activated; generate a fresh plan"
        )

    run = db.get(OptimizationRun, plan.run_id)
    horizon_hours = run.horizon_hours if run else 24
    weather_hours = list(run.weather_restricted_hours or []) if run else []

    fields, resources, buyers = load_entities_from_db(db)
    current_rev = compute_input_revision(fields, resources, buyers)
    if expected_input_revision and expected_input_revision != current_rev:
        raise PlanConflictError(
            "Operational data changed since client loaded this plan; recompute before activating"
        )
    if plan.input_revision != current_rev:
        raise PlanConflictError(
            "Stakeholder or resource state changed after this draft plan was generated; please regenerate"
        )

    tasks_orm = db.scalars(
        select(CollectionTask).where(CollectionTask.plan_id == plan.id)
    ).all()
    trips_orm = db.scalars(
        select(TransportationTrip).where(TransportationTrip.plan_id == plan.id)
    ).all()

    if not tasks_orm:
        raise PlanValidationError("Cannot activate an empty plan with zero scheduled tasks")

    tasks_dicts = [
        {
            "id": t.id,
            "field_id": t.field_id,
            "baler_id": t.baler_id,
            "buyer_id": t.buyer_id,
            "assigned_kg": t.assigned_kg,
            "baling_start_hour": t.baling_start_hour,
            "baling_end_hour": t.baling_end_hour,
            "clearance_hour": t.clearance_hour,
            "delivery_hour": t.delivery_hour,
        }
        for t in tasks_orm
    ]
    trips_dicts = [
        {
            "id": tr.id,
            "task_id": tr.task_id,
            "field_id": tr.field_id,
            "truck_id": tr.truck_id,
            "buyer_id": tr.buyer_id,
            "load_kg": tr.load_kg,
            "pickup_start_hour": tr.pickup_start_hour,
            "arrival_buyer_hour": tr.arrival_buyer_hour,
            "unload_end_hour": tr.unload_end_hour,
        }
        for tr in trips_orm
    ]
    valid, errors = validate_schedule(
        fields=fields,
        resources=resources,
        buyers=buyers,
        tasks=tasks_dicts,
        trips=trips_dicts,
        weather_restricted_hours=weather_hours,
        horizon_hours=horizon_hours,
    )
    if not valid:
        raise PlanValidationError(f"Schedule failed activation validation: {'; '.join(errors)}")

    try:
        # Scope locking & release strictly to previously active operational plans being superseded
        plan_query = select(CollectionPlan).where(
            CollectionPlan.status == "active",
            CollectionPlan.is_simulation.is_(False),
            CollectionPlan.id != plan.id,
        )
        if db.bind is not None and db.bind.dialect.name == "postgresql":
            plan_query = plan_query.with_for_update()

        old_active_plans = db.scalars(plan_query).all()
        superseded_ids = [p.id for p in old_active_plans]
        for old_plan in old_active_plans:
            old_plan.status = "superseded"

        if superseded_ids:
            old_res = db.scalars(
                select(ResourceReservation).where(
                    ResourceReservation.plan_id.in_(superseded_ids),
                    ResourceReservation.reservation_status == "active",
                )
            ).all()
            for r_row in old_res:
                r_row.reservation_status = "released"
            db.execute(
                delete(ResourceReservationSlot).where(
                    ResourceReservationSlot.plan_id.in_(superseded_ids)
                )
            )
            db.flush()

        # Check for any remaining active continuous-time reservations (e.g. completed locked tasks)
        remaining_active_res = db.scalars(
            select(ResourceReservation).where(
                ResourceReservation.reservation_status == "active"
            )
        ).all()

        def _check_overlap(resource_id: str, start_h: float, end_h: float):
            for ex in remaining_active_res:
                if ex.resource_id == resource_id and start_h < ex.end_hour - 1e-4 and end_h > ex.start_hour + 1e-4:
                    raise PlanConflictError(
                        f"Resource {resource_id} has conflicting active reservation [{ex.start_hour:.2f}-{ex.end_hour:.2f}]"
                    )

        # Reserve every baling and trucking interval using canonical 15-minute slots
        for t in tasks_orm:
            _check_overlap(t.baler_id, t.baling_start_hour, t.baling_end_hour)
            s_slot = int(math.floor(t.baling_start_hour * CANONICAL_LOCK_SLOTS_PER_HOUR))
            e_slot = max(s_slot + 1, int(math.ceil(t.baling_end_hour * CANONICAL_LOCK_SLOTS_PER_HOUR)))
            res_row = ResourceReservation(
                id=str(uuid4()),
                plan_id=plan.id,
                resource_id=t.baler_id,
                field_id=t.field_id,
                task_id=t.id,
                start_hour=t.baling_start_hour,
                end_hour=t.baling_end_hour,
                start_slot=s_slot,
                end_slot=e_slot,
                reservation_status="active",
            )
            db.add(res_row)
            db.flush()
            for sl in range(s_slot, e_slot):
                db.add(
                    ResourceReservationSlot(
                        id=str(uuid4()),
                        reservation_id=res_row.id,
                        plan_id=plan.id,
                        resource_id=t.baler_id,
                        slot_index=sl,
                        is_active=True,
                    )
                )

        for tr in trips_orm:
            _check_overlap(tr.truck_id, tr.pickup_start_hour, tr.unload_end_hour)
            s_slot = int(math.floor(tr.pickup_start_hour * CANONICAL_LOCK_SLOTS_PER_HOUR))
            e_slot = max(s_slot + 1, int(math.ceil(tr.unload_end_hour * CANONICAL_LOCK_SLOTS_PER_HOUR)))
            res_row = ResourceReservation(
                id=str(uuid4()),
                plan_id=plan.id,
                resource_id=tr.truck_id,
                field_id=tr.field_id,
                task_id=tr.task_id,
                start_hour=tr.pickup_start_hour,
                end_hour=tr.unload_end_hour,
                start_slot=s_slot,
                end_slot=e_slot,
                reservation_status="active",
            )
            db.add(res_row)
            db.flush()
            for sl in range(s_slot, e_slot):
                db.add(
                    ResourceReservationSlot(
                        id=str(uuid4()),
                        reservation_id=res_row.id,
                        plan_id=plan.id,
                        resource_id=tr.truck_id,
                        slot_index=sl,
                        is_active=True,
                    )
                )

        plan.status = "active"
        plan.activated_at = datetime.now(timezone.utc)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise PlanConflictError(
            "Concurrent reservation conflict detected while activating plan"
        ) from None

    return get_plan_detail(db, plan.id)


def get_plan_detail(db: Session, plan_id: str) -> dict[str, Any]:
    plan = db.get(CollectionPlan, plan_id)
    if plan is None:
        raise ValueError("Collection plan not found")
    run = db.get(OptimizationRun, plan.run_id)
    tasks_orm = db.scalars(
        select(CollectionTask)
        .where(CollectionTask.plan_id == plan.id)
        .order_by(CollectionTask.baling_start_hour)
    ).all()
    trips_orm = db.scalars(
        select(TransportationTrip)
        .where(TransportationTrip.plan_id == plan.id)
        .order_by(TransportationTrip.pickup_start_hour)
    ).all()

    field_names = {f.id: (f.name, f.crop_type) for f in db.scalars(select(FarmField)).all()}
    res_names = {r.id: r.name for r in db.scalars(select(Resource)).all()}
    buyer_names = {b.id: b.name for b in db.scalars(select(Buyer)).all()}

    trips_by_task: dict[str, list[dict[str, Any]]] = {}
    all_trips_out: list[dict[str, Any]] = []
    for tr in trips_orm:
        item = {
            "id": tr.id,
            "task_id": tr.task_id,
            "field_id": tr.field_id,
            "truck_id": tr.truck_id,
            "truck_name": res_names.get(tr.truck_id, tr.truck_id),
            "buyer_id": tr.buyer_id,
            "buyer_name": buyer_names.get(tr.buyer_id, tr.buyer_id),
            "trip_number": tr.trip_number,
            "load_kg": tr.load_kg,
            "pickup_start_hour": tr.pickup_start_hour,
            "arrival_buyer_hour": tr.arrival_buyer_hour,
            "unload_end_hour": tr.unload_end_hour,
            "distance_km": tr.distance_km,
            "distance_source": tr.distance_source,
            "trip_cost_inr": tr.trip_cost_inr,
            "pickup_kg": getattr(tr, "pickup_kg", 0),
            "delivered_kg": getattr(tr, "delivered_kg", 0),
            "status": tr.status,
        }
        trips_by_task.setdefault(tr.task_id, []).append(item)
        all_trips_out.append(item)

    tasks_out = []
    for t in tasks_orm:
        fname, crop = field_names.get(t.field_id, (t.field_id, "unknown"))
        tasks_out.append(
            {
                "id": t.id,
                "field_id": t.field_id,
                "field_name": fname,
                "crop_type": crop,
                "baler_id": t.baler_id,
                "baler_name": res_names.get(t.baler_id, t.baler_id),
                "buyer_id": t.buyer_id,
                "buyer_name": buyer_names.get(t.buyer_id, t.buyer_id),
                "assigned_kg": t.assigned_kg,
                "baling_start_hour": t.baling_start_hour,
                "baling_end_hour": t.baling_end_hour,
                "clearance_hour": t.clearance_hour,
                "delivery_hour": t.delivery_hour,
                "deadline_slack_hours": t.deadline_slack_hours,
                "operating_cost_inr": t.operating_cost_inr,
                "expected_revenue_inr": t.expected_revenue_inr,
                "status": t.status,
                "baled_kg": getattr(t, "baled_kg", 0),
                "loaded_kg": getattr(t, "loaded_kg", 0),
                "delivered_kg": getattr(t, "delivered_kg", 0),
                "completed_kg": t.completed_kg,
                "notes": t.notes,
                "trips": trips_by_task.get(t.id, []),
            }
        )

    return {
        "id": plan.id,
        "run_id": plan.run_id,
        "version": plan.version,
        "parent_plan_id": plan.parent_plan_id,
        "status": plan.status,
        "is_simulation": plan.is_simulation,
        "input_revision": plan.input_revision,
        "total_residue_kg": plan.total_residue_kg,
        "scheduled_residue_kg": plan.scheduled_residue_kg,
        "completed_residue_kg": plan.completed_residue_kg,
        "total_cost_inr": plan.total_cost_inr,
        "expected_revenue_inr": plan.expected_revenue_inr,
        "cleared_fields_count": plan.cleared_fields_count,
        "unserved_fields_count": plan.unserved_fields_count,
        "validator_passed": plan.validator_passed,
        "validator_notes": plan.validator_notes,
        "unserved_explanations": plan.unserved_explanations,
        "created_at": plan.created_at,
        "activated_at": plan.activated_at,
        "solver_status": run.status if run else "unknown",
        "runtime_ms": run.runtime_ms if run else 0.0,
        "horizon_hours": run.horizon_hours if run else 24,
        "slot_minutes": run.slot_minutes if run else 30,
        "weather_restricted_hours": list(run.weather_restricted_hours or []) if run else [],
        "use_osrm": bool(run.use_osrm) if run else False,
        "objective_summary": run.objective_summary if run else {},
        "tasks": tasks_out,
        "trips": all_trips_out,
    }
