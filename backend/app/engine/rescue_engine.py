import copy
import math
from typing import Any
from uuid import uuid4

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.engine.helpers import get_remaining_residue_kg
from app.engine.scheduler import (
    activate_plan,
    generate_and_persist_plan,
    get_plan_detail,
    load_entities_from_db,
)
from app.models.buyer import Buyer
from app.models.field import FarmField
from app.models.operations import (
    CollectionPlan,
    CollectionTask,
    DisruptionEvent,
    RescueRevision,
    ResourceReservation,
    ResourceReservationSlot,
    TransportationTrip,
)
from app.models.resource import Resource


def trigger_rescue(
    db: Session,
    event_type: str,
    target_entity_type: str,
    target_entity_id: str | None = None,
    plan_id: str | None = None,
    disruption_hour: float = 0.0,
    new_capacity_kg: int | None = None,
    new_deadline_hour: int | None = None,
    delay_hours: float | None = None,
    restricted_hours: list[int] | None = None,
    reason: str = "",
    is_simulation: bool = False,
    auto_activate_revised: bool = True,
) -> dict[str, Any]:
    """Execute the event-driven Automatic Deadline Rescue Engine."""
    if plan_id:
        original_plan_orm = db.get(CollectionPlan, plan_id)
    else:
        original_plan_orm = db.scalars(
            select(CollectionPlan)
            .where(
                CollectionPlan.status == "active",
                CollectionPlan.is_simulation.is_(False),
            )
            .order_by(CollectionPlan.activated_at.desc(), CollectionPlan.created_at.desc())
            .limit(1)
        ).first()
        if original_plan_orm is None:
            original_plan_orm = db.scalars(
                select(CollectionPlan)
                .where(CollectionPlan.is_simulation.is_(False))
                .order_by(CollectionPlan.created_at.desc())
                .limit(1)
            ).first()

    if original_plan_orm is None:
        raise ValueError(
            "No existing collection plan found. Generate a collection plan before triggering rescue."
        )

    original_plan = get_plan_detail(db, original_plan_orm.id)

    event_details = {
        "new_capacity_kg": new_capacity_kg,
        "new_deadline_hour": new_deadline_hour,
        "delay_hours": delay_hours,
        "restricted_hours": restricted_hours or [],
        "reason": reason or f"{event_type} reported on {target_entity_type}",
    }
    event = DisruptionEvent(
        id=str(uuid4()),
        plan_id=original_plan_orm.id,
        event_type=event_type,
        target_entity_type=target_entity_type,
        target_entity_id=target_entity_id,
        disruption_hour=disruption_hour,
        severity="critical" if "breakdown" in event_type or "cancellation" in event_type else "high",
        details=event_details,
        is_simulation=is_simulation,
    )
    db.add(event)
    db.flush()

    fields, resources, buyers = load_entities_from_db(db)
    sim_fields = copy.deepcopy(fields)
    sim_resources = copy.deepcopy(resources)
    sim_buyers = copy.deepcopy(buyers)

    disrupted_resource_ids: set[str] = set()
    disrupted_buyer_ids: set[str] = set()
    disrupted_field_ids: set[str] = set()

    if event_type in ("baler_breakdown", "truck_breakdown", "resource_maintenance"):
        if not target_entity_id:
            raise ValueError("target_entity_id is required for resource disruption")
        new_res_status = "maintenance" if event_type == "resource_maintenance" else "unavailable"
        found = False
        for r in sim_resources:
            if r["id"] == target_entity_id:
                r["status"] = new_res_status
                disrupted_resource_ids.add(r["id"])
                found = True
        if not found:
            raise ValueError(f"Resource {target_entity_id} not found")
        if not is_simulation:
            res_orm = db.get(Resource, target_entity_id)
            if res_orm:
                res_orm.status = new_res_status

    elif event_type == "transport_delay":
        if not target_entity_id:
            raise ValueError("target_entity_id is required for transport delay")
        shift = float(delay_hours if delay_hours is not None else 3.0)
        found = False
        for r in sim_resources:
            if r["id"] == target_entity_id:
                r["available_from_hour"] = int(
                    math.ceil(max(float(r["available_from_hour"]), disruption_hour) + shift)
                )
                disrupted_resource_ids.add(r["id"])
                found = True
        if not found:
            raise ValueError(f"Resource {target_entity_id} not found")
        if not is_simulation:
            res_orm = db.get(Resource, target_entity_id)
            if res_orm:
                res_orm.available_from_hour = int(
                    math.ceil(max(float(res_orm.available_from_hour), disruption_hour) + shift)
                )

    elif event_type == "buyer_cancellation":
        if not target_entity_id:
            raise ValueError("target_entity_id is required for buyer cancellation")
        found = False
        for b in sim_buyers:
            if b["id"] == target_entity_id:
                b["status"] = "inactive"
                disrupted_buyer_ids.add(b["id"])
                found = True
        if not found:
            raise ValueError(f"Buyer {target_entity_id} not found")
        if not is_simulation:
            buyer_orm = db.get(Buyer, target_entity_id)
            if buyer_orm:
                buyer_orm.status = "inactive"

    elif event_type == "buyer_capacity_reduction":
        if not target_entity_id or new_capacity_kg is None:
            raise ValueError("target_entity_id and new_capacity_kg are required")
        found = False
        for b in sim_buyers:
            if b["id"] == target_entity_id:
                b["demand_kg"] = max(1, int(new_capacity_kg))
                disrupted_buyer_ids.add(b["id"])
                found = True
        if not found:
            raise ValueError(f"Buyer {target_entity_id} not found")
        if not is_simulation:
            buyer_orm = db.get(Buyer, target_entity_id)
            if buyer_orm and new_capacity_kg > 0:
                buyer_orm.demand_kg = int(new_capacity_kg)

    elif event_type == "deadline_change":
        if not target_entity_id or new_deadline_hour is None:
            raise ValueError("target_entity_id and new_deadline_hour are required")
        found = False
        for f in sim_fields:
            if f["id"] == target_entity_id:
                f["deadline_hour"] = int(new_deadline_hour)
                disrupted_field_ids.add(f["id"])
                found = True
        if not found:
            raise ValueError(f"Field {target_entity_id} not found")
        if not is_simulation:
            field_orm = db.get(FarmField, target_entity_id)
            if field_orm:
                field_orm.deadline_hour = int(new_deadline_hour)

    weather_hours = sorted(
        set(original_plan.get("weather_restricted_hours") or []) | set(restricted_hours or [])
    )

    db.flush()

    # Preserve ONLY genuinely recorded progress — never assume completion from timestamps
    completed_field_ids: set[str] = set()
    partial_field_remaining: dict[str, int] = {}
    locked_reservations: list[dict[str, Any]] = []
    buyer_committed_kg: dict[str, int] = {}
    previous_assignments: dict[str, dict[str, Any]] = {}
    orig_task_by_field: dict[str, dict[str, Any]] = {}
    affected_fields_info: list[dict[str, Any]] = []
    affected_task_ids: set[str] = set()

    for task in original_plan["tasks"]:
        fid = task["field_id"]
        orig_task_by_field[fid] = task
        delivered_kg = int(task.get("delivered_kg") or task.get("completed_kg") or 0)
        loaded_kg = int(task.get("loaded_kg") or 0)
        assigned_kg = int(task["assigned_kg"])

        is_completed = task["status"] == "completed" or delivered_kg >= assigned_kg
        if is_completed:
            completed_field_ids.add(fid)
            locked_reservations.append(
                {
                    "resource_id": task["baler_id"],
                    "field_id": fid,
                    "start_hour": task["baling_start_hour"],
                    "end_hour": task["baling_end_hour"],
                }
            )
            for tr in task.get("trips", []):
                locked_reservations.append(
                    {
                        "resource_id": tr["truck_id"],
                        "field_id": fid,
                        "start_hour": tr["pickup_start_hour"],
                        "end_hour": tr["unload_end_hour"],
                    }
                )
            buyer_committed_kg[task["buyer_id"]] = (
                buyer_committed_kg.get(task["buyer_id"], 0) + assigned_kg
            )
            continue

        # Lock any completed or picked-up trips on partially progressed tasks
        progressed_kg = max(delivered_kg, loaded_kg)
        for tr in task.get("trips", []):
            if tr.get("status") in ("completed", "in_transit", "picked_up") or int(tr.get("pickup_kg") or 0) > 0:
                locked_reservations.append(
                    {
                        "resource_id": tr["truck_id"],
                        "field_id": fid,
                        "start_hour": tr["pickup_start_hour"],
                        "end_hour": tr["unload_end_hour"],
                    }
                )
                buyer_committed_kg[tr["buyer_id"]] = (
                    buyer_committed_kg.get(tr["buyer_id"], 0)
                    + int(tr.get("pickup_kg") or tr["load_kg"])
                )
        if progressed_kg > 0:
            partial_field_remaining[fid] = max(0, assigned_kg - progressed_kg)

        trip_trucks = {tr["truck_id"] for tr in task.get("trips", [])}
        trip_buyers = {tr["buyer_id"] for tr in task.get("trips", [])} | {task["buyer_id"]}
        weather_hit = any(
            int(task["baling_start_hour"]) <= h <= int(task["clearance_hour"])
            for h in weather_hours
        )
        directly_affected = (
            task["baler_id"] in disrupted_resource_ids
            or bool(trip_trucks & disrupted_resource_ids)
            or bool(trip_buyers & disrupted_buyer_ids)
            or fid in disrupted_field_ids
            or weather_hit
        )

        previous_assignments[fid] = {
            "baler_id": task["baler_id"],
            "baler_name": task["baler_name"],
            "buyer_id": task["buyer_id"],
            "buyer_name": task["buyer_name"],
            "trucks": [tr["truck_name"] for tr in task.get("trips", [])],
            "clearance_hour": task["clearance_hour"],
            "deadline_slack_hours": task["deadline_slack_hours"],
            "operating_cost_inr": task["operating_cost_inr"],
        }

        if directly_affected:
            affected_task_ids.add(task["id"])
            affected_fields_info.append(
                {
                    "field_id": fid,
                    "field_name": task["field_name"],
                    "crop_type": task["crop_type"],
                    "assigned_kg": assigned_kg,
                    "original_baler": task["baler_name"],
                    "original_trucks": sorted({tr["truck_name"] for tr in task.get("trips", [])}),
                    "original_buyer": task["buyer_name"],
                    "original_clearance_hour": task["clearance_hour"],
                    "original_slack_hours": task["deadline_slack_hours"],
                }
            )

    opt_fields = []
    for f in sim_fields:
        fc = dict(f)
        if fc["id"] in completed_field_ids or get_remaining_residue_kg(fc) <= 0:
            fc["status"] = "completed"
            fc["remaining_residue_kg"] = 0
        else:
            if fc["id"] in partial_field_remaining:
                fc["remaining_residue_kg"] = min(
                    get_remaining_residue_kg(fc),
                    partial_field_remaining[fc["id"]],
                )
            if disruption_hour > 0:
                fc["ready_hour"] = max(int(fc["ready_hour"]), int(math.ceil(disruption_hour)))
        opt_fields.append(fc)

    opt_resources = []
    for r in sim_resources:
        rc = dict(r)
        if disruption_hour > 0:
            rc["available_from_hour"] = max(
                int(rc["available_from_hour"]),
                int(math.ceil(disruption_hour)),
            )
        opt_resources.append(rc)

    revised_plan = generate_and_persist_plan(
        db=db,
        horizon_hours=original_plan.get("horizon_hours", 24),
        slot_minutes=original_plan.get("slot_minutes", 30),
        weather_restricted_hours=weather_hours,
        use_osrm=bool(original_plan.get("use_osrm", False)),
        is_simulation=is_simulation,
        mode="rescue",
        parent_plan_id=original_plan_orm.id,
        locked_reservations=locked_reservations,
        previous_assignments=previous_assignments,
        buyer_committed_kg=buyer_committed_kg,
        custom_fields=opt_fields,
        custom_resources=opt_resources,
        custom_buyers=sim_buyers,
    )

    has_valid_revised = bool(revised_plan["validator_passed"] and revised_plan["tasks"])

    if not is_simulation:
        if has_valid_revised and auto_activate_revised:
            revised_plan = activate_plan(db, revised_plan["id"])
        else:
            # Operational rescue failed or was not activated: invalidate affected operations cleanly
            tasks_orm = db.scalars(
                select(CollectionTask).where(CollectionTask.plan_id == original_plan_orm.id)
            ).all()
            trips_orm = db.scalars(
                select(TransportationTrip).where(TransportationTrip.plan_id == original_plan_orm.id)
            ).all()
            for t in tasks_orm:
                if t.status != "completed" and (t.id in affected_task_ids or not has_valid_revised):
                    t.status = "disrupted"
            for tr in trips_orm:
                if tr.status not in ("completed", "in_transit") and (
                    tr.task_id in affected_task_ids or not has_valid_revised
                ):
                    tr.status = "disrupted"

            # Release reservations for non-completed work on the invalidated plan
            res_rows = db.scalars(
                select(ResourceReservation).where(
                    ResourceReservation.plan_id == original_plan_orm.id,
                    ResourceReservation.reservation_status == "active",
                )
            ).all()
            released_res_ids = []
            for rr in res_rows:
                rr.reservation_status = "released"
                released_res_ids.append(rr.id)
            if released_res_ids:
                db.execute(
                    delete(ResourceReservationSlot).where(
                        ResourceReservationSlot.reservation_id.in_(released_res_ids)
                    )
                )
            original_plan_orm.status = "intervention_required"
            db.flush()

    revised_task_by_field = {t["field_id"]: t for t in revised_plan["tasks"]}
    unserved_by_field = {u["field_id"]: u for u in revised_plan["unserved_explanations"]}

    rescued_fields: list[dict[str, Any]] = []
    unresolved_fields: list[dict[str, Any]] = []
    prev_assign_list: list[dict[str, Any]] = []
    repl_assign_list: list[dict[str, Any]] = []

    for fid, orig_t in orig_task_by_field.items():
        if fid in completed_field_ids:
            continue
        prev_entry = {
            "field_id": fid,
            "field_name": orig_t["field_name"],
            "baler_name": orig_t["baler_name"],
            "trucks": sorted({tr["truck_name"] for tr in orig_t.get("trips", [])}),
            "buyer_name": orig_t["buyer_name"],
            "clearance_hour": orig_t["clearance_hour"],
            "deadline_slack_hours": orig_t["deadline_slack_hours"],
            "operating_cost_inr": orig_t["operating_cost_inr"],
        }
        prev_assign_list.append(prev_entry)

        if fid in revised_task_by_field:
            new_t = revised_task_by_field[fid]
            repl_entry = {
                "field_id": fid,
                "field_name": new_t["field_name"],
                "baler_name": new_t["baler_name"],
                "trucks": sorted({tr["truck_name"] for tr in new_t.get("trips", [])}),
                "buyer_name": new_t["buyer_name"],
                "clearance_hour": new_t["clearance_hour"],
                "deadline_slack_hours": new_t["deadline_slack_hours"],
                "operating_cost_inr": new_t["operating_cost_inr"],
                "changed": (
                    new_t["baler_id"] != orig_t["baler_id"]
                    or new_t["buyer_id"] != orig_t["buyer_id"]
                    or prev_entry["trucks"] != sorted({tr["truck_name"] for tr in new_t.get("trips", [])})
                    or abs(new_t["clearance_hour"] - orig_t["clearance_hour"]) > 0.05
                ),
            }
            repl_assign_list.append(repl_entry)
            if any(af["field_id"] == fid for af in affected_fields_info) or repl_entry["changed"]:
                rescued_fields.append(
                    {
                        "field_id": fid,
                        "field_name": new_t["field_name"],
                        "previous_baler": orig_t["baler_name"],
                        "replacement_baler": new_t["baler_name"],
                        "previous_trucks": prev_entry["trucks"],
                        "replacement_trucks": repl_entry["trucks"],
                        "previous_buyer": orig_t["buyer_name"],
                        "replacement_buyer": new_t["buyer_name"],
                        "original_clearance_hour": orig_t["clearance_hour"],
                        "revised_clearance_hour": new_t["clearance_hour"],
                        "original_slack_hours": orig_t["deadline_slack_hours"],
                        "remaining_deadline_slack_hours": new_t["deadline_slack_hours"],
                        "additional_cost_inr": round(
                            new_t["operating_cost_inr"] - orig_t["operating_cost_inr"],
                            2,
                        ),
                    }
                )
        else:
            un_info = unserved_by_field.get(
                fid,
                {
                    "field_id": fid,
                    "field_name": orig_t["field_name"],
                    "reasons": ["No feasible alternative schedule before field deadline."],
                },
            )
            unresolved_fields.append(un_info)

    for fid, u in unserved_by_field.items():
        if not any(x["field_id"] == fid for x in unresolved_fields):
            unresolved_fields.append(u)

    affected_ids = {af["field_id"] for af in affected_fields_info}
    affected_unresolved = [u for u in unresolved_fields if u["field_id"] in affected_ids]

    if not has_valid_revised:
        rescue_status = "infeasible"
    elif affected_fields_info and not affected_unresolved:
        rescue_status = "rescued"
    elif affected_fields_info and rescued_fields and affected_unresolved:
        rescue_status = "partial_rescue"
    elif not affected_fields_info and not affected_unresolved:
        rescue_status = "rescued"
    else:
        rescue_status = "infeasible"

    additional_cost = round(
        revised_plan["total_cost_inr"] - original_plan["total_cost_inr"],
        2,
    )
    human_intervention = len(unresolved_fields) > 0 or not has_valid_revised

    explanation = {
        "disruption_type": event_type,
        "disruption_hour": disruption_hour,
        "preserved_completed_fields": list(completed_field_ids),
        "affected_fields_count": len(affected_fields_info),
        "rescued_fields_count": len(rescued_fields),
        "unresolved_fields_count": len(unresolved_fields),
        "original_plan_status_after_event": original_plan_orm.status,
        "validator_passed": revised_plan["validator_passed"],
        "summary": (
            f"Evaluated {len(affected_fields_info)} directly affected field(s): "
            f"{len(rescued_fields)} rescued/adjusted, {len(unresolved_fields)} unserved/escalated."
        ),
    }

    persisted_revised_id = revised_plan["id"] if has_valid_revised else None
    revision = RescueRevision(
        id=str(uuid4()),
        disruption_event_id=event.id,
        original_plan_id=original_plan_orm.id,
        revised_plan_id=persisted_revised_id,
        status=rescue_status,
        affected_fields=affected_fields_info,
        rescued_fields=rescued_fields,
        unresolved_fields=unresolved_fields,
        previous_assignments=prev_assign_list,
        replacement_assignments=repl_assign_list,
        additional_cost_inr=additional_cost,
        explanation=explanation,
        human_intervention_required=human_intervention,
        is_simulation=is_simulation,
    )
    db.add(revision)
    db.commit()
    db.refresh(revision)

    return {
        "id": revision.id,
        "disruption_event_id": event.id,
        "original_plan_id": original_plan_orm.id,
        "revised_plan_id": persisted_revised_id,
        "status": rescue_status,
        "disruption_reason": event_details["reason"],
        "affected_fields": affected_fields_info,
        "rescued_fields": rescued_fields,
        "unresolved_fields": unresolved_fields,
        "previous_assignments": prev_assign_list,
        "replacement_assignments": repl_assign_list,
        "additional_cost_inr": additional_cost,
        "explanation": explanation,
        "human_intervention_required": human_intervention,
        "is_simulation": is_simulation,
        "created_at": revision.created_at,
        "revised_plan": revised_plan if has_valid_revised else None,
    }
