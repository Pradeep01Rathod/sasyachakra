import os

import pytest
from fastapi.testclient import TestClient

# Point tests to an isolated in-memory SQLite database before importing app modules
os.environ["DATABASE_URL"] = "sqlite://"
os.environ["NASA_API_KEY"] = "test-nasa-key"

from app.core.database import Base, engine, SessionLocal  # noqa: E402
from app.main import app  # noqa: E402
from app.models.buyer import Buyer  # noqa: E402
from app.models.farmer import Farmer  # noqa: E402
from app.models.field import FarmField  # noqa: E402
from app.models.resource import Resource  # noqa: E402


@pytest.fixture(autouse=True)
def reset_test_db():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)


@pytest.fixture()
def client():
    with TestClient(app) as tc:
        yield tc


@pytest.fixture()
def db_session():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def seed_standard_scenario(db):
    """Create the deterministic 4-field, 2-baler, 2-truck, 2-buyer benchmark scenario."""
    f1 = Farmer(id="farmer-1", name="Demo Farmer A", village="Village A", district="Sangrur", state="Punjab")
    f2 = Farmer(id="farmer-2", name="Demo Farmer B", village="Village B", district="Sangrur", state="Punjab")
    f3 = Farmer(id="farmer-3", name="Demo Farmer C", village="Village C", district="Sangrur", state="Punjab")
    db.add_all([f1, f2, f3])

    fields = [
        FarmField(
            id="field-a",
            farmer_id="farmer-1",
            name="Demo Paddy Field A",
            latitude=30.260,
            longitude=75.850,
            area_hectares=2.5,
            crop_type="paddy",
            residue_kg=7500,
            remaining_residue_kg=7500,
            ready_hour=0,
            deadline_hour=24,
            status="pending",
        ),
        FarmField(
            id="field-b",
            farmer_id="farmer-2",
            name="Demo Paddy Field B",
            latitude=30.270,
            longitude=75.850,
            area_hectares=1.5,
            crop_type="paddy",
            residue_kg=4500,
            remaining_residue_kg=4500,
            ready_hour=0,
            deadline_hour=10,
            status="pending",
        ),
        FarmField(
            id="field-c",
            farmer_id="farmer-3",
            name="Demo Wheat Field C",
            latitude=30.285,
            longitude=75.865,
            area_hectares=2.0,
            crop_type="wheat",
            residue_kg=6000,
            remaining_residue_kg=6000,
            ready_hour=0,
            deadline_hour=16,
            status="pending",
        ),
        FarmField(
            id="field-d",
            farmer_id="farmer-2",
            name="Demo Maize Field D",
            latitude=30.290,
            longitude=75.880,
            area_hectares=1.0,
            crop_type="maize",
            residue_kg=3000,
            remaining_residue_kg=3000,
            ready_hour=0,
            deadline_hour=12,
            status="pending",
        ),
    ]
    db.add_all(fields)

    resources = [
        Resource(
            id="baler-a",
            name="Baler A",
            resource_type="baler",
            operator_name="Demo Op A",
            latitude=30.250,
            longitude=75.840,
            processing_kg_per_hour=2500,
            travel_speed_kmph=20,
            cost_per_hour=800,
            available_from_hour=0,
            available_until_hour=24,
            status="available",
        ),
        Resource(
            id="baler-b",
            name="Baler B",
            resource_type="baler",
            operator_name="Demo Op B",
            latitude=30.280,
            longitude=75.860,
            processing_kg_per_hour=2000,
            travel_speed_kmph=20,
            cost_per_hour=700,
            available_from_hour=0,
            available_until_hour=24,
            status="available",
        ),
        Resource(
            id="truck-a",
            name="Truck A",
            resource_type="truck",
            operator_name="Driver A",
            latitude=30.260,
            longitude=75.850,
            load_capacity_kg=4000,
            travel_speed_kmph=40,
            cost_per_hour=600,
            available_from_hour=0,
            available_until_hour=24,
            status="available",
        ),
        Resource(
            id="truck-b",
            name="Truck B",
            resource_type="truck",
            operator_name="Driver B",
            latitude=30.290,
            longitude=75.870,
            load_capacity_kg=5000,
            travel_speed_kmph=45,
            cost_per_hour=750,
            available_from_hour=0,
            available_until_hour=24,
            status="available",
        ),
    ]
    db.add_all(resources)

    buyers = [
        Buyer(
            id="buyer-1",
            name="Demo Biomass Plant",
            buyer_type="bioenergy",
            latitude=30.350,
            longitude=75.920,
            accepted_crops=["paddy", "wheat"],
            demand_kg=20000,
            intake_kg_per_hour=5000,
            price_per_kg=2.8,
            available_from_hour=0,
            available_until_hour=24,
            status="active",
        ),
        Buyer(
            id="buyer-2",
            name="Demo Pellet Plant",
            buyer_type="pellet",
            latitude=30.320,
            longitude=75.900,
            accepted_crops=["paddy", "wheat"],
            demand_kg=10000,
            intake_kg_per_hour=3000,
            price_per_kg=3.0,
            available_from_hour=0,
            available_until_hour=20,
            status="active",
        ),
    ]
    db.add_all(buyers)
    db.commit()
