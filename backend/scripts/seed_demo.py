
from sqlalchemy import select

from app.core.database import SessionLocal

from app.models.farmer import Farmer
from app.models.field import FarmField
from app.models.resource import Resource
from app.models.buyer import Buyer

from app.schemas.farmer import FarmerCreate
from app.schemas.field import FieldCreate
from app.schemas.resource import ResourceCreate
from app.schemas.buyer import BuyerCreate


BASE_FIELD_ID = "0c612088-8a15-4321-a6d8-0bc12627378d"

results = []


# Create a record only if it does not already exist
def seed(db, model, schema, payload, **extra):

    validated = schema(**payload)
    data = validated.model_dump()

    existing = db.scalars(
        select(model).where(model.name == data["name"])
    ).all()

    if len(existing) > 1:
        raise ValueError(
            f"Duplicate records found: {data['name']}"
        )

    if existing:

        record = existing[0]

        current = schema.model_validate(
            record,
            from_attributes=True
        ).model_dump()

        if current != data or any(
            getattr(record, key) != value
            for key, value in extra.items()
        ):
            raise ValueError(
                f"Existing record differs: {data['name']}"
            )

        results.append(f"EXISTS: {record.name}")

        return record

    record = model(**data, **extra)

    db.add(record)
    db.flush()

    results.append(f"CREATED: {record.name}")

    return record


def seed_demo():

    results.clear()

    # All database changes occur in one transaction
    with SessionLocal.begin() as db:

        base_field = db.get(FarmField, BASE_FIELD_ID)

        if base_field is None:
            raise ValueError(
                "Original demo field not found"
            )

        if (
            base_field.status != "pending"
            or base_field.crop_type.lower() != "paddy"
            or base_field.residue_kg != 7500
            or base_field.ready_hour != 0
            or base_field.deadline_hour != 24
        ):
            raise ValueError(
                "Original demo field has changed"
            )

        results.append(
            f"EXISTS: {base_field.name}"
        )

        # ---------------------------------
        # FARMERS
        # ---------------------------------

        farmer_b = seed(
            db, Farmer, FarmerCreate,
            {
                "name": "Demo Rescue Farmer B",
                "phone": None,
                "village": "Demo Village B",
                "district": "Sangrur",
                "state": "Punjab"
            }
        )

        farmer_c = seed(
            db, Farmer, FarmerCreate,
            {
                "name": "Demo Rescue Farmer C",
                "phone": None,
                "village": "Demo Village C",
                "district": "Sangrur",
                "state": "Punjab"
            }
        )

        # ---------------------------------
        # AGRICULTURAL FIELDS
        # ---------------------------------

        fields = [

            {
                "farmer_id": farmer_b.id,
                "name": "Demo Paddy Field B",
                "latitude": 30.270,
                "longitude": 75.850,
                "area_hectares": 1.5,
                "crop_type": "paddy",
                "residue_kg": 4500,
                "ready_hour": 0,
                "deadline_hour": 10
            },

            {
                "farmer_id": farmer_c.id,
                "name": "Demo Wheat Field C",
                "latitude": 30.285,
                "longitude": 75.865,
                "area_hectares": 2.0,
                "crop_type": "wheat",
                "residue_kg": 6000,
                "ready_hour": 0,
                "deadline_hour": 16
            },

            {
                "farmer_id": farmer_b.id,
                "name": "Demo Maize Field D",
                "latitude": 30.290,
                "longitude": 75.880,
                "area_hectares": 1.0,
                "crop_type": "maize",
                "residue_kg": 3000,
                "ready_hour": 0,
                "deadline_hour": 12
            }
        ]

        for field in fields:

            seed(
                db,
                FarmField,
                FieldCreate,
                field,
                status="pending"
            )

        # ---------------------------------
        # BALERS AND TRUCKS
        # ---------------------------------

        resources = [

            {
                "name": "Baler A",
                "resource_type": "baler",
                "operator_name": "Demo Operator",
                "latitude": 30.25,
                "longitude": 75.84,
                "processing_kg_per_hour": 2500,
                "travel_speed_kmph": 20,
                "cost_per_hour": 800,
                "available_until_hour": 24
            },

            {
                "name": "Baler B",
                "resource_type": "baler",
                "operator_name": "Demo Operator B",
                "latitude": 30.28,
                "longitude": 75.86,
                "processing_kg_per_hour": 2000,
                "travel_speed_kmph": 20,
                "cost_per_hour": 700,
                "available_until_hour": 24
            },

            {
                "name": "Truck A",
                "resource_type": "truck",
                "operator_name": "Demo Driver",
                "latitude": 30.26,
                "longitude": 75.85,
                "load_capacity_kg": 4000,
                "travel_speed_kmph": 40,
                "cost_per_hour": 600,
                "available_until_hour": 24
            },

            {
                "name": "Truck B",
                "resource_type": "truck",
                "operator_name": "Demo Driver B",
                "latitude": 30.29,
                "longitude": 75.87,
                "load_capacity_kg": 5000,
                "travel_speed_kmph": 45,
                "cost_per_hour": 750,
                "available_until_hour": 24
            }
        ]

        for resource in resources:

            seed(
                db,
                Resource,
                ResourceCreate,
                resource
            )

        # ---------------------------------
        # BIOMASS BUYERS
        # ---------------------------------

        buyers = [

            {
                "name": "Demo Biomass Plant",
                "buyer_type": "bioenergy",
                "latitude": 30.35,
                "longitude": 75.92,
                "accepted_crops": ["paddy", "wheat"],
                "demand_kg": 20000,
                "intake_kg_per_hour": 5000,
                "price_per_kg": 2.8,
                "available_until_hour": 24
            },

            {
                "name": "Demo Pellet Plant",
                "buyer_type": "pellet",
                "latitude": 30.32,
                "longitude": 75.90,
                "accepted_crops": ["paddy", "wheat"],
                "demand_kg": 10000,
                "intake_kg_per_hour": 3000,
                "price_per_kg": 3.0,
                "available_until_hour": 20
            }
        ]

        for buyer in buyers:

            seed(
                db,
                Buyer,
                BuyerCreate,
                buyer
            )

    # Transaction committed successfully
    for result in results:
        print(result)

    print()
    print("=" * 45)
    print("SASYACHAKRA DEMO DATASET READY")
    print("=" * 45)
    print("Scenario farmers: 3")
    print("Scenario fields: 4")
    print("Balers: 2")
    print("Trucks: 2")
    print("Biomass buyers: 2")
    print("Total crop residue: 21000 kg")
    print("Dataset seeded successfully")


if __name__ == "__main__":

    seed_demo()
