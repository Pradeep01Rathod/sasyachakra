from sqlalchemy import select

from app.engine.constraints import validate_schedule
from app.models.buyer import Buyer
from app.models.field import FarmField
from app.models.operations import ResourceReservation
from app.models.resource import Resource
from tests.conftest import seed_standard_scenario


def test_milp_optimization_and_multiple_trips(client, db_session):
    seed_standard_scenario(db_session)

    resp = client.post(
        "/api/optimization/generate",
        json={"horizon_hours": 24, "slot_minutes": 30, "use_live_weather": False},
    )
    assert resp.status_code == 200
    plan = resp.json()

    assert plan["solver_status"] in ("optimal", "feasible")
    assert plan["validator_passed"] is True
    assert plan["cleared_fields_count"] == 3
    assert plan["unserved_fields_count"] == 1
    assert plan["scheduled_residue_kg"] == 18000

    # Maize Field D must be honestly identified as incompatible
    unserved_ids = {u["field_id"]: u for u in plan["unserved_explanations"]}
    assert "field-d" in unserved_ids
    assert any("maize" in r.lower() for r in unserved_ids["field-d"]["reasons"])

    # Field A (7500 kg) must require >= 2 trips (truck capacities are 4000 / 5000)
    task_a = next(t for t in plan["tasks"] if t["field_id"] == "field-a")
    assert len(task_a["trips"]) >= 2
    assert sum(tr["load_kg"] for tr in task_a["trips"]) == 7500

    # Activate plan and verify reservations
    act = client.post(
        f"/api/optimization/plans/{plan['id']}/activate",
        json={"expected_input_revision": plan["input_revision"]},
    )
    assert act.status_code == 200
    assert act.json()["status"] == "active"

    res_rows = db_session.scalars(
        select(ResourceReservation).where(
            ResourceReservation.plan_id == plan["id"],
            ResourceReservation.reservation_status == "active",
        )
    ).all()
    assert len(res_rows) > 0


def test_stale_plan_activation_rejected(client, db_session):
    seed_standard_scenario(db_session)

    resp = client.post("/api/optimization/generate", json={"horizon_hours": 24})
    plan = resp.json()

    # Mutate a resource after generating draft
    baler = db_session.get(Resource, "baler-a")
    baler.status = "unavailable"
    db_session.commit()

    act = client.post(f"/api/optimization/plans/{plan['id']}/activate", json={})
    assert act.status_code == 409


def test_automatic_rescue_after_baler_breakdown(client, db_session):
    seed_standard_scenario(db_session)

    plan = client.post("/api/optimization/generate", json={"horizon_hours": 24}).json()
    client.post(f"/api/optimization/plans/{plan['id']}/activate", json={})

    # Find which baler is assigned to Field B (deadline 10)
    task_b = next(t for t in plan["tasks"] if t["field_id"] == "field-b")
    assigned_baler_id = task_b["baler_id"]

    # Report breakdown of that baler -> Rescue engine must reassign to the surviving baler!
    rescue_resp = client.post(
        "/api/rescue/disruptions",
        json={
            "plan_id": plan["id"],
            "event_type": "baler_breakdown",
            "target_entity_type": "resource",
            "target_entity_id": assigned_baler_id,
            "disruption_hour": 0.0,
            "reason": "Hydraulic failure on assigned baler",
            "is_simulation": False,
        },
    )
    assert rescue_resp.status_code == 200
    rescue = rescue_resp.json()
    assert rescue["status"] in ("rescued", "partial_rescue")
    assert rescue["revised_plan"]["validator_passed"] is True

    # Ensure surviving baler took over and broken baler is NOT scheduled
    revised_balers = {t["baler_id"] for t in rescue["revised_plan"]["tasks"]}
    assert assigned_baler_id not in revised_balers
    assert "field-b" in {t["field_id"] for t in rescue["revised_plan"]["tasks"]}


def test_automatic_rescue_via_resource_status_patch(client, db_session):
    seed_standard_scenario(db_session)

    plan = client.post("/api/optimization/generate", json={"horizon_hours": 24}).json()
    client.post(f"/api/optimization/plans/{plan['id']}/activate", json={})

    assigned_truck_id = plan["tasks"][0]["trips"][0]["truck_id"]
    patch_resp = client.patch(
        f"/api/resources/{assigned_truck_id}/status?new_status=unavailable"
    )
    assert patch_resp.status_code == 200
    body = patch_resp.json()
    assert body["status"] == "unavailable"
    assert body["active_plan_affected"] is True
    assert body["rescue_revision_id"] is not None


def test_infeasible_rescue_when_all_balers_down_or_buyer_cancelled(client, db_session):
    seed_standard_scenario(db_session)

    plan = client.post("/api/optimization/generate", json={"horizon_hours": 24}).json()
    client.post(f"/api/optimization/plans/{plan['id']}/activate", json={})

    # Take Baler B offline first, then break Baler A -> impossible rescue!
    b2 = db_session.get(Resource, "baler-b")
    b2.status = "maintenance"
    db_session.commit()

    rescue_resp = client.post(
        "/api/rescue/disruptions",
        json={
            "plan_id": plan["id"],
            "event_type": "baler_breakdown",
            "target_entity_type": "resource",
            "target_entity_id": "baler-a",
            "reason": "Both balers unavailable",
            "is_simulation": True,
        },
    )
    assert rescue_resp.status_code == 200
    rescue = rescue_resp.json()
    assert rescue["status"] == "infeasible"
    assert rescue["human_intervention_required"] is True
    assert len(rescue["unresolved_fields"]) >= 3


def test_buyer_cancellation_rescue(client, db_session):
    seed_standard_scenario(db_session)
    plan = client.post("/api/optimization/generate", json={"horizon_hours": 24}).json()
    client.post(f"/api/optimization/plans/{plan['id']}/activate", json={})

    primary_buyer = plan["tasks"][0]["buyer_id"]
    rescue_resp = client.post(
        "/api/rescue/disruptions",
        json={
            "plan_id": plan["id"],
            "event_type": "buyer_cancellation",
            "target_entity_type": "buyer",
            "target_entity_id": primary_buyer,
            "reason": "Plant intake shutdown",
            "is_simulation": True,
        },
    )
    assert rescue_resp.status_code == 200
    rescue = rescue_resp.json()
    assert rescue["revised_plan"]["validator_passed"] is True
    for task in rescue["revised_plan"]["tasks"]:
        assert task["buyer_id"] != primary_buyer


def test_impossible_deadline_and_capacity_exhaustion_fixtures(client, db_session):
    seed_standard_scenario(db_session)
    # Impossible deadline on field-b (1h window for 4500kg with 2500kg/hr baler)
    fb = db_session.get(FarmField, "field-b")
    fb.deadline_hour = 1
    # Exhaust buyer-1 demand to 5000kg and disable buyer-2
    b1 = db_session.get(Buyer, "buyer-1")
    b1.demand_kg = 5000
    b2 = db_session.get(Buyer, "buyer-2")
    b2.status = "inactive"
    db_session.commit()

    plan = client.post("/api/optimization/generate", json={"horizon_hours": 24}).json()
    assert plan["validator_passed"] is True
    unserved_ids = {u["field_id"] for u in plan["unserved_explanations"]}
    assert "field-b" in unserved_ids
    assert "field-d" in unserved_ids


def test_benchmark_and_analytics(client, db_session):
    seed_standard_scenario(db_session)
    plan = client.post("/api/optimization/generate", json={"horizon_hours": 24}).json()
    client.post(f"/api/optimization/plans/{plan['id']}/activate", json={})

    bench = client.post("/api/analytics/benchmark", json={"horizon_hours": 24})
    assert bench.status_code == 200
    comps = bench.json()["comparisons"]
    assert len(comps) == 3
    for row in comps:
        assert row["validator_passed"] is True

    impact = client.get("/api/analytics/impact")
    assert impact.status_code == 200
    assert impact.json()["metrics"]["total_registered_residue_kg"] == 21000
    assert impact.json()["conditional_emission_estimates"]["is_conditional_estimate"] is True
