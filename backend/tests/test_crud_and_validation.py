from tests.conftest import seed_standard_scenario


def test_health_and_root(client):
    root = client.get("/")
    assert root.status_code == 200
    assert root.json()["project"] == "Sasyachakra"

    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["status"] == "healthy"


def test_stakeholder_crud_and_validation(client):
    # Register farmer
    r = client.post(
        "/api/farmers",
        json={
            "name": "Harpreet Singh",
            "phone": "+919876500000",
            "village": "Longowal",
            "district": "Sangrur",
            "state": "Punjab",
        },
    )
    assert r.status_code == 201
    farmer_id = r.json()["id"]

    # Search farmer
    search = client.get("/api/farmers?search=Longowal")
    assert search.status_code == 200
    assert len(search.json()) == 1

    # Invalid field deadline (<= ready_hour) must return 422
    bad_field = client.post(
        "/api/fields",
        json={
            "farmer_id": farmer_id,
            "name": "Invalid Deadline Field",
            "latitude": 30.25,
            "longitude": 75.85,
            "area_hectares": 1.0,
            "crop_type": "paddy",
            "residue_kg": 3000,
            "ready_hour": 10,
            "deadline_hour": 8,
        },
    )
    assert bad_field.status_code == 422

    # Valid field
    field_res = client.post(
        "/api/fields",
        json={
            "farmer_id": farmer_id,
            "name": "Longowal Paddy Plot",
            "latitude": 30.25,
            "longitude": 75.85,
            "area_hectares": 2.0,
            "crop_type": "Paddy",
            "residue_kg": 5000,
            "ready_hour": 0,
            "deadline_hour": 18,
        },
    )
    assert field_res.status_code == 201
    field_id = field_res.json()["id"]
    assert field_res.json()["crop_type"] == "paddy"

    # Farmer with registered field cannot be deleted
    del_conflict = client.delete(f"/api/farmers/{farmer_id}")
    assert del_conflict.status_code == 409

    # Register baler & invalid baler with truck capacity
    bad_res = client.post(
        "/api/resources",
        json={
            "name": "Broken Spec Baler",
            "resource_type": "baler",
            "operator_name": "Op",
            "latitude": 30.25,
            "longitude": 75.85,
            "processing_kg_per_hour": 2000,
            "load_capacity_kg": 4000,
            "travel_speed_kmph": 20,
            "cost_per_hour": 700,
            "available_until_hour": 24,
        },
    )
    assert bad_res.status_code == 422

    baler = client.post(
        "/api/resources",
        json={
            "name": "Test Baler 1",
            "resource_type": "baler",
            "operator_name": "Gurjit",
            "latitude": 30.26,
            "longitude": 75.86,
            "processing_kg_per_hour": 2200,
            "travel_speed_kmph": 20,
            "cost_per_hour": 750,
            "available_until_hour": 24,
        },
    )
    assert baler.status_code == 201

    buyer = client.post(
        "/api/buyers",
        json={
            "name": "Sangrur Bioenergy",
            "buyer_type": "bioenergy",
            "latitude": 30.30,
            "longitude": 75.90,
            "accepted_crops": ["Paddy"],
            "demand_kg": 15000,
            "intake_kg_per_hour": 4000,
            "price_per_kg": 2.9,
            "available_until_hour": 24,
        },
    )
    assert buyer.status_code == 201
    assert buyer.json()["accepted_crops"] == ["paddy"]

    # Delete field then farmer cleanly
    assert client.delete(f"/api/fields/{field_id}").status_code == 204
    assert client.delete(f"/api/farmers/{farmer_id}").status_code == 204


def test_dashboard_and_risk_endpoints(client, db_session):
    seed_standard_scenario(db_session)

    dash = client.get("/api/dashboard/summary")
    assert dash.status_code == 200
    counts = dash.json()["counts"]
    assert counts["agricultural_fields"] == 4
    assert counts["total_residue_kg"] == 21000
    assert counts["available_balers"] == 2
    assert counts["available_trucks"] == 2

    risk = client.get("/api/risk/fields")
    assert risk.status_code == 200
    by_id = {f["field_id"]: f for f in risk.json()["fields"]}
    assert by_id["field-d"]["risk_level"] == "infeasible"
    assert by_id["field-a"]["deadline_slack_hours"] is not None
