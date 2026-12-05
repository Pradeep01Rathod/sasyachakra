from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.engine.helpers import get_remaining_residue_kg
from app.models.buyer import Buyer
from app.models.field import FarmField
from app.models.operations import (
    CollectionPlan,
    CollectionProgressEvent,
    CollectionTask,
    TransportationTrip,
)
from app.models.resource import Resource
from app.schemas.operations import ProgressActionRequest

router = APIRouter(prefix="/operations", tags=["Collection Progress Tracking"])


def _serialize_task(db: Session, task: CollectionTask) -> dict:
    field = db.get(FarmField, task.field_id)
    baler = db.get(Resource, task.baler_id)
    buyer = db.get(Buyer, task.buyer_id)
    trips = db.scalars(
        select(TransportationTrip)
        .where(TransportationTrip.task_id == task.id)
        .order_by(TransportationTrip.trip_number)
    ).all()
    trucks = {r.id: r.name for r in db.scalars(select(Resource)).all()}
    return {
        "id": task.id,
        "plan_id": task.plan_id,
        "field_id": task.field_id,
        "field_name": field.name if field else task.field_id,
        "field_status": field.status if field else "unknown",
        "field_remaining_residue_kg": get_remaining_residue_kg(field) if field else 0,
        "baler_id": task.baler_id,
        "baler_name": baler.name if baler else task.baler_id,
        "buyer_id": task.buyer_id,
        "buyer_name": buyer.name if buyer else task.buyer_id,
        "assigned_kg": task.assigned_kg,
        "baled_kg": task.baled_kg,
        "loaded_kg": task.loaded_kg,
        "delivered_kg": task.delivered_kg,
        "completed_kg": task.completed_kg,
        "status": task.status,
        "baling_start_hour": task.baling_start_hour,
        "baling_end_hour": task.baling_end_hour,
        "clearance_hour": task.clearance_hour,
        "delivery_hour": task.delivery_hour,
        "deadline_slack_hours": task.deadline_slack_hours,
        "trips": [
            {
                "id": tr.id,
                "trip_number": tr.trip_number,
                "truck_id": tr.truck_id,
                "truck_name": trucks.get(tr.truck_id, tr.truck_id),
                "load_kg": tr.load_kg,
                "pickup_kg": tr.pickup_kg,
                "delivered_kg": tr.delivered_kg,
                "status": tr.status,
                "pickup_start_hour": tr.pickup_start_hour,
                "arrival_buyer_hour": tr.arrival_buyer_hour,
                "unload_end_hour": tr.unload_end_hour,
            }
            for tr in trips
        ],
    }


def _check_idempotency(db: Session, key: str | None) -> CollectionProgressEvent | None:
    if not key:
        return None
    return db.scalars(
        select(CollectionProgressEvent).where(
            CollectionProgressEvent.idempotency_key == key
        )
    ).first()


@router.get("/tasks")
def list_operational_tasks(
    plan_id: str | None = None,
    task_status: str | None = None,
    db: Session = Depends(get_db),
):
    target_plan_id = plan_id
    if not target_plan_id:
        active_plan = db.scalars(
            select(CollectionPlan)
            .where(
                CollectionPlan.status == "active",
                CollectionPlan.is_simulation.is_(False),
            )
            .order_by(CollectionPlan.activated_at.desc())
            .limit(1)
        ).first()
        if active_plan:
            target_plan_id = active_plan.id

    stmt = select(CollectionTask)
    if target_plan_id:
        stmt = stmt.where(CollectionTask.plan_id == target_plan_id)
    if task_status:
        stmt = stmt.where(CollectionTask.status == task_status)
    tasks = db.scalars(stmt.order_by(CollectionTask.baling_start_hour)).all()
    return [_serialize_task(db, t) for t in tasks]


@router.get("/tasks/{task_id}")
def get_operational_task(task_id: str, db: Session = Depends(get_db)):
    task = db.get(CollectionTask, task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Collection task not found")
    return _serialize_task(db, task)


@router.post("/tasks/{task_id}/start")
def start_collection_task(
    task_id: str,
    payload: ProgressActionRequest | None = None,
    db: Session = Depends(get_db),
):
    task = db.get(CollectionTask, task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Collection task not found")

    if payload and payload.idempotency_key:
        existing = _check_idempotency(db, payload.idempotency_key)
        if existing:
            return {"event_id": existing.id, "idempotent_replay": True, "task": _serialize_task(db, task)}

    if task.status in ("disrupted", "cancelled", "completed"):
        raise HTTPException(
            status_code=409,
            detail=f"Cannot start task in status '{task.status}'",
        )

    plan = db.get(CollectionPlan, task.plan_id)
    if plan and plan.is_simulation:
        raise HTTPException(status_code=409, detail="Cannot record operational progress on simulation plans")

    if task.status == "pending":
        task.status = "in_progress"

    ev = CollectionProgressEvent(
        id=str(uuid4()),
        idempotency_key=payload.idempotency_key if payload else None,
        plan_id=task.plan_id,
        task_id=task.id,
        trip_id=None,
        field_id=task.field_id,
        event_type="task_started",
        quantity_kg=0,
        resulting_status=task.status,
        notes=payload.notes if payload else None,
    )
    db.add(ev)
    db.commit()
    return {"event_id": ev.id, "idempotent_replay": False, "task": _serialize_task(db, task)}


@router.post("/tasks/{task_id}/record-baling")
def record_baling_progress(
    task_id: str,
    payload: ProgressActionRequest,
    db: Session = Depends(get_db),
):
    task = db.get(CollectionTask, task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Collection task not found")

    existing = _check_idempotency(db, payload.idempotency_key)
    if existing:
        return {"event_id": existing.id, "idempotent_replay": True, "task": _serialize_task(db, task)}

    if task.status in ("disrupted", "cancelled", "completed"):
        raise HTTPException(status_code=409, detail=f"Cannot record baling in status '{task.status}'")
    if payload.quantity_kg is None:
        raise HTTPException(status_code=422, detail="quantity_kg is required")
    if task.baled_kg + payload.quantity_kg > task.assigned_kg:
        raise HTTPException(
            status_code=422,
            detail=f"Baled quantity would exceed assigned {task.assigned_kg} kg (already baled {task.baled_kg} kg)",
        )

    task.baled_kg += payload.quantity_kg
    if task.status == "pending":
        task.status = "in_progress"

    ev = CollectionProgressEvent(
        id=str(uuid4()),
        idempotency_key=payload.idempotency_key,
        plan_id=task.plan_id,
        task_id=task.id,
        trip_id=None,
        field_id=task.field_id,
        event_type="baling_recorded",
        quantity_kg=payload.quantity_kg,
        resulting_status=task.status,
        notes=payload.notes,
    )
    db.add(ev)
    db.commit()
    return {"event_id": ev.id, "idempotent_replay": False, "task": _serialize_task(db, task)}


@router.post("/trips/{trip_id}/pickup")
def record_trip_pickup(
    trip_id: str,
    payload: ProgressActionRequest | None = None,
    db: Session = Depends(get_db),
):
    trip = db.get(TransportationTrip, trip_id)
    if trip is None:
        raise HTTPException(status_code=404, detail="Transportation trip not found")
    task = db.get(CollectionTask, trip.task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Parent task not found")

    if payload and payload.idempotency_key:
        existing = _check_idempotency(db, payload.idempotency_key)
        if existing:
            return {"event_id": existing.id, "idempotent_replay": True, "task": _serialize_task(db, task)}

    if trip.status in ("disrupted", "cancelled", "completed", "in_transit"):
        raise HTTPException(
            status_code=409,
            detail=f"Trip cannot be picked up in status '{trip.status}'",
        )

    qty = payload.quantity_kg if payload and payload.quantity_kg is not None else trip.load_kg
    if trip.pickup_kg + qty > trip.load_kg:
        raise HTTPException(
            status_code=422,
            detail=f"Pickup quantity exceeds trip load {trip.load_kg} kg",
        )
    if task.loaded_kg + qty > task.baled_kg:
        raise HTTPException(
            status_code=422,
            detail=f"Cannot load {qty} kg: only {task.baled_kg - task.loaded_kg} kg of baled residue is available on field",
        )

    field = db.get(FarmField, trip.field_id)
    if field:
        rem = get_remaining_residue_kg(field)
        new_rem = max(0, rem - qty)
        field.remaining_residue_kg = new_rem
        if new_rem == 0 and field.status != "completed":
            field.status = "cleared"

    trip.pickup_kg += qty
    trip.status = "in_transit"
    task.loaded_kg += qty
    if task.status == "pending":
        task.status = "in_progress"

    ev = CollectionProgressEvent(
        id=str(uuid4()),
        idempotency_key=payload.idempotency_key if payload else None,
        plan_id=trip.plan_id,
        task_id=task.id,
        trip_id=trip.id,
        field_id=trip.field_id,
        event_type="trip_picked_up",
        quantity_kg=qty,
        resulting_status=trip.status,
        notes=payload.notes if payload else None,
    )
    db.add(ev)
    db.commit()
    return {"event_id": ev.id, "idempotent_replay": False, "task": _serialize_task(db, task)}


@router.post("/trips/{trip_id}/deliver")
def record_trip_delivery(
    trip_id: str,
    payload: ProgressActionRequest | None = None,
    db: Session = Depends(get_db),
):
    trip = db.get(TransportationTrip, trip_id)
    if trip is None:
        raise HTTPException(status_code=404, detail="Transportation trip not found")
    task = db.get(CollectionTask, trip.task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Parent task not found")

    if payload and payload.idempotency_key:
        existing = _check_idempotency(db, payload.idempotency_key)
        if existing:
            return {"event_id": existing.id, "idempotent_replay": True, "task": _serialize_task(db, task)}

    if trip.status != "in_transit":
        raise HTTPException(
            status_code=409,
            detail=f"Trip must be 'in_transit' before delivery (current: '{trip.status}')",
        )

    qty = payload.quantity_kg if payload and payload.quantity_kg is not None else (trip.pickup_kg - trip.delivered_kg)
    if qty <= 0 or trip.delivered_kg + qty > trip.pickup_kg:
        raise HTTPException(
            status_code=422,
            detail=f"Delivery quantity {qty} kg invalid for picked-up {trip.pickup_kg} kg",
        )

    trip.delivered_kg += qty
    if trip.delivered_kg >= trip.pickup_kg:
        trip.status = "completed"

    task.delivered_kg += qty
    task.completed_kg = task.delivered_kg

    plan = db.get(CollectionPlan, task.plan_id)
    if plan:
        plan.completed_residue_kg += qty

    field = db.get(FarmField, task.field_id)
    if task.delivered_kg >= task.assigned_kg:
        task.status = "completed"
        if field and get_remaining_residue_kg(field) == 0:
            field.status = "completed"

    if plan:
        all_tasks = db.scalars(
            select(CollectionTask).where(CollectionTask.plan_id == plan.id)
        ).all()
        if all_tasks and all(t.status == "completed" for t in all_tasks):
            plan.status = "completed"

    ev = CollectionProgressEvent(
        id=str(uuid4()),
        idempotency_key=payload.idempotency_key if payload else None,
        plan_id=trip.plan_id,
        task_id=task.id,
        trip_id=trip.id,
        field_id=trip.field_id,
        event_type="trip_delivered",
        quantity_kg=qty,
        resulting_status=trip.status,
        notes=payload.notes if payload else None,
    )
    db.add(ev)
    db.commit()
    return {"event_id": ev.id, "idempotent_replay": False, "task": _serialize_task(db, task)}


@router.get("/progress-events")
def list_progress_events(
    plan_id: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
):
    stmt = select(CollectionProgressEvent)
    if plan_id:
        stmt = stmt.where(CollectionProgressEvent.plan_id == plan_id)
    events = db.scalars(
        stmt.order_by(CollectionProgressEvent.recorded_at.desc()).limit(limit)
    ).all()
    return [
        {
            "id": e.id,
            "plan_id": e.plan_id,
            "task_id": e.task_id,
            "trip_id": e.trip_id,
            "field_id": e.field_id,
            "event_type": e.event_type,
            "quantity_kg": e.quantity_kg,
            "resulting_status": e.resulting_status,
            "notes": e.notes,
            "recorded_at": e.recorded_at,
        }
        for e in events
    ]
