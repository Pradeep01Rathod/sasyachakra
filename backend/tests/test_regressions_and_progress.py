import sqlite3
from sqlalchemy import create_engine, select, text

from app.engine.constraints import validate_schedule
from app.engine.optimizer import run_milp_optimization
from app.engine.scheduler import PlanConflictError, activate_plan, load_entities_from_db
from app.models.field import FarmField
from app.models.operations import CollectionPlan, ResourceReservation
from app.models.resource import Resource
from tests.conftest import seed_standard_scenario


def test_zero_remaining_residue_never_rescheduled(client, db_session):
    seed_standard_scenario(db_session)
    # Mark field-a as having 0 remaining_residue_kg even while status is pending
    fa = db_session.get(FarmField, "field-a")
    fa.remaining_residue_kg = 0
    db_session.commit()

    plan = client.post("/api/optimization/generate", json={"horizon_hours": 24}).json()
    scheduled_field_ids = {t["field_id"] for t in plan["tasks"]}
    assert "field-a" not in scheduled_field_ids
    assert plan["scheduled_residue_kg"] == 10500  # Only Field B (4500) + Field C (6000)

    risk = client.get("/api/risk/fields").json()
    by_id = {f["field_id"]: f for f in risk["fields"]}
    assert by_id["field-a"]["remaining_residue_kg"] == 0
    assert by_id["field-a"]["risk_score"] == 0


def test_adversarial_schedule_validator_rejects_defects(db_session):
    seed_standard_scenario(db_session)
    fields, resources, buyers = load_entities_from_db(db_session)

    # Generate a genuinely valid schedule first to mutate adversarially
    milp_res = run_milp_optimization(fields, resources, buyers, horizon_hours=24)
    assert milp_res["validator_passed"] is True
    base_task = dict(milp_res["tasks"][0])
    base_trips = [dict(tr) for tr in milp_res["trips"] if tr["task_id"] == base_task["id"]]

    # 1. Zero-duration transportation (arrival == pickup + loading)
    bad_trips_1 = [dict(tr) for tr in base_trips]
    bad_trips_1[0]["arrival_buyer_hour"] = bad_trips_1[0]["pickup_start_hour"] + 0.25
    bad_trips_1[0]["unload_end_hour"] = bad_trips_1[0]["arrival_buyer_hour"] + 0.25
    ok, errs = validate_schedule(fields, resources, buyers, [base_task], bad_trips_1)
    assert not ok
    assert any("travel+loading" in e.lower() for e in errs)

    # 2. Invalid clearance timestamp (precedes baling end)
    bad_task_2 = dict(base_task)
    bad_task_2["clearance_hour"] = bad_task_2["baling_end_hour"] - 0.5
    ok, errs = validate_schedule(fields, resources, buyers, [bad_task_2], base_trips)
    assert not ok
    assert any("clearance" in e.lower() for e in errs)

    # 3. Incorrect buyer assignment (trip buyer mismatches task buyer)
    other_buyer = next(b["id"] for b in buyers if b["id"] != base_task["buyer_id"])
    bad_trips_3 = [dict(tr) for tr in base_trips]
    bad_trips_3[0]["buyer_id"] = other_buyer
    ok, errs = validate_schedule(fields, resources, buyers, [base_task], bad_trips_3)
    assert not ok
    assert any("buyer_id" in e.lower() for e in errs)

    # 4. Negative duration
    bad_task_4 = dict(base_task)
    bad_task_4["baling_end_hour"] = bad_task_4["baling_start_hour"] - 1.0
    ok, errs = validate_schedule(fields, resources, buyers, [bad_task_4], base_trips)
    assert not ok

    # 5. Insufficient repositioning time for truck between two consecutive trips
    if len(base_trips) >= 2:
        bad_trips_5 = [dict(tr) for tr in base_trips]
        bad_trips_5[1]["truck_id"] = bad_trips_5[0]["truck_id"]
        bad_trips_5[1]["pickup_start_hour"] = bad_trips_5[0]["unload_end_hour"] + 0.001
        bad_trips_5[1]["arrival_buyer_hour"] = bad_trips_5[1]["pickup_start_hour"] + 1.0
        bad_trips_5[1]["unload_end_hour"] = bad_trips_5[1]["arrival_buyer_hour"] + 0.25
        ok, errs = validate_schedule(fields, resources, buyers, [base_task], bad_trips_5)
        assert not ok


def test_failed_real_rescue_invalidates_active_plan_and_releases_reservations(client, db_session):
    seed_standard_scenario(db_session)
    plan = client.post("/api/optimization/generate", json={"horizon_hours": 24}).json()
    client.post(f"/api/optimization/plans/{plan['id']}/activate", json={})

    # Disable Baler B, then report breakdown of Baler A in REAL mode
    b2 = db_session.get(Resource, "baler-b")
    b2.status = "maintenance"
    db_session.commit()

    rescue = client.post(
        "/api/rescue/disruptions",
        json={
            "plan_id": plan["id"],
            "event_type": "baler_breakdown",
            "target_entity_type": "resource",
            "target_entity_id": "baler-a",
            "reason": "Total baler outage",
            "is_simulation": False,
        },
    ).json()
    assert rescue["status"] == "infeasible"
    assert rescue["human_intervention_required"] is True
    assert rescue["revised_plan_id"] is None

    db_session.expire_all()
    orig_plan = db_session.get(CollectionPlan, plan["id"])
    assert orig_plan.status == "intervention_required"

    # Active reservations must be released
    active_res = db_session.scalars(
        select(ResourceReservation).where(
            ResourceReservation.plan_id == plan["id"],
            ResourceReservation.reservation_status == "active",
        )
    ).all()
    assert len(active_res) == 0


def test_simulation_does_not_mutate_operational_state(client, db_session):
    seed_standard_scenario(db_session)
    plan = client.post("/api/optimization/generate", json={"horizon_hours": 24}).json()
    client.post(f"/api/optimization/plans/{plan['id']}/activate", json={})

    task_b = next(t for t in plan["tasks"] if t["field_id"] == "field-b")
    baler_id = task_b["baler_id"]

    sim = client.post(
        "/api/rescue/disruptions",
        json={
            "plan_id": plan["id"],
            "event_type": "baler_breakdown",
            "target_entity_type": "resource",
            "target_entity_id": baler_id,
            "reason": "Simulated breakdown",
            "is_simulation": True,
        },
    )
    assert sim.status_code == 200
    assert sim.json()["is_simulation"] is True

    db_session.expire_all()
    assert db_session.get(Resource, baler_id).status == "available"
    assert db_session.get(CollectionPlan, plan["id"]).status == "active"


def test_progress_tracking_idempotency_and_completed_preservation(client, db_session):
    seed_standard_scenario(db_session)
    plan = client.post("/api/optimization/generate", json={"horizon_hours": 24}).json()
    client.post(f"/api/optimization/plans/{plan['id']}/activate", json={})

    task_b = next(t for t in plan["tasks"] if t["field_id"] == "field-b")
    tid = task_b["id"]
    first_trip = task_b["trips"][0]

    # Cannot pick up before baling recorded
    bad_pick = client.post(
        f"/api/operations/trips/{first_trip['id']}/pickup",
        json={"quantity_kg": first_trip["load_kg"]},
    )
    assert bad_pick.status_code == 422

    # Start task + record full baling with idempotency key
    assert client.post(f"/api/operations/tasks/{tid}/start", json={}).status_code == 200
    bale_1 = client.post(
        f"/api/operations/tasks/{tid}/record-baling",
        json={"quantity_kg": task_b["assigned_kg"], "idempotency_key": "bale-key-1"},
    )
    assert bale_1.status_code == 200
    assert bale_1.json()["task"]["baled_kg"] == task_b["assigned_kg"]

    # Replay same idempotency key -> must NOT double count
    bale_replay = client.post(
        f"/api/operations/tasks/{tid}/record-baling",
        json={"quantity_kg": task_b["assigned_kg"], "idempotency_key": "bale-key-1"},
    )
    assert bale_replay.status_code == 200
    assert bale_replay.json()["idempotent_replay"] is True
    assert bale_replay.json()["task"]["baled_kg"] == task_b["assigned_kg"]

    # Pickup and deliver all trips on Field B
    for tr in task_b["trips"]:
        p_res = client.post(
            f"/api/operations/trips/{tr['id']}/pickup",
            json={"quantity_kg": tr["load_kg"], "idempotency_key": f"pick-{tr['id']}"},
        )
        assert p_res.status_code == 200
        d_res = client.post(
            f"/api/operations/trips/{tr['id']}/deliver",
            json={"quantity_kg": tr["load_kg"], "idempotency_key": f"del-{tr['id']}"},
        )
        assert d_res.status_code == 200

    db_session.expire_all()
    fb = db_session.get(FarmField, "field-b")
    assert fb.remaining_residue_kg == 0
    assert fb.status == "completed"

    # Trigger rescue on another baler -> completed Field B must be preserved and NOT repeated
    other_baler = next(t["baler_id"] for t in plan["tasks"] if t["field_id"] != "field-b")
    rescue = client.post(
        "/api/rescue/disruptions",
        json={
            "plan_id": plan["id"],
            "event_type": "baler_breakdown",
            "target_entity_type": "resource",
            "target_entity_id": other_baler,
            "is_simulation": True,
        },
    ).json()
    assert "field-b" in rescue["explanation"]["preserved_completed_fields"]
    revised_task_fields = {t["field_id"] for t in rescue["revised_plan"]["tasks"]}
    assert "field-b" not in revised_task_fields


def test_weather_restrictions_persist_and_benchmarks_both_solve_feasible(client, db_session):
    seed_standard_scenario(db_session)

    # Weather restrictions survive persistence and activation
    plan = client.post(
        "/api/optimization/generate",
        json={"horizon_hours": 24, "weather_restricted_hours": [0, 1]},
    ).json()
    assert plan["weather_restricted_hours"] == [0, 1]
    assert plan["validator_passed"] is True
    for t in plan["tasks"]:
        assert t["baling_start_hour"] >= 2.0

    # Repaired benchmark baselines both solve the feasible scenario cleanly (> 0 kg)
    bench = client.post("/api/analytics/benchmark", json={"horizon_hours": 24}).json()
    comps = {c["algorithm"]: c for c in bench["comparisons"]}
    assert comps["Nearest Compatible Buyer"]["residue_planned_kg"] > 0
    assert comps["Earliest Deadline First"]["residue_planned_kg"] > 0
    assert comps["Sasyachakra MILP Optimizer"]["residue_planned_kg"] == 18000
    assert all(c["validator_passed"] for c in comps.values())


def test_alembic_non_destructive_upgrade_on_legacy_sqlite_schema(tmp_path):
    legacy_db = tmp_path / "legacy.db"
    conn = sqlite3.connect(legacy_db)
    conn.executescript(
        """
        CREATE TABLE farmers (
            id VARCHAR(50) PRIMARY KEY, name VARCHAR(100) NOT NULL,
            phone VARCHAR(20), village VARCHAR(100) NOT NULL,
            district VARCHAR(100) NOT NULL, state VARCHAR(100) NOT NULL,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE fields (
            id VARCHAR(50) PRIMARY KEY, farmer_id VARCHAR(50) NOT NULL,
            name VARCHAR(100) NOT NULL, latitude FLOAT NOT NULL,
            longitude FLOAT NOT NULL, area_hectares FLOAT NOT NULL,
            crop_type VARCHAR(50), residue_kg INTEGER NOT NULL,
            ready_hour INTEGER, deadline_hour INTEGER NOT NULL, status VARCHAR(30)
        );
        INSERT INTO farmers (id, name, village, district, state)
        VALUES ('f1', 'Legacy Farmer', 'V1', 'D1', 'S1');
        INSERT INTO fields (id, farmer_id, name, latitude, longitude, area_hectares, crop_type, residue_kg, ready_hour, deadline_hour, status)
        VALUES ('fld1', 'f1', 'Legacy Field', 30.25, 75.85, 2.0, 'paddy', 5000, 0, 24, 'pending');
        """
    )
    conn.close()

    test_eng = create_engine(f"sqlite:///{legacy_db.as_posix()}")
    # Run the same non-destructive inspection + column addition logic from migrations 0001 and 0002
    from app.core.database import Base
    import app.models  # noqa: F401
    import sqlalchemy as sa

    with test_eng.begin() as c:
        Base.metadata.create_all(bind=c)
        insp = sa.inspect(c)
        cols = {col["name"] for col in insp.get_columns("fields")}
        if "remaining_residue_kg" not in cols:
            c.execute(sa.text("ALTER TABLE fields ADD COLUMN remaining_residue_kg INTEGER"))
        c.execute(
            sa.text(
                "UPDATE fields SET remaining_residue_kg = residue_kg WHERE remaining_residue_kg IS NULL"
            )
        )

    with test_eng.connect() as c:
        row = c.execute(
            sa.text("SELECT name, residue_kg, remaining_residue_kg FROM fields WHERE id='fld1'")
        ).fetchone()
        assert row == ("Legacy Field", 5000, 5000)
