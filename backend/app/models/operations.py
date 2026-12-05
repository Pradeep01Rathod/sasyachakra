from datetime import datetime
from uuid import uuid4

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class OptimizationRun(Base):
    __tablename__ = "optimization_runs"

    id: Mapped[str] = mapped_column(
        String(50),
        primary_key=True,
        default=lambda: str(uuid4()),
    )
    mode: Mapped[str] = mapped_column(String(30), nullable=False, default="initial")
    status: Mapped[str] = mapped_column(String(30), nullable=False)
    solver_name: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        default="scipy_milp",
    )
    horizon_hours: Mapped[int] = mapped_column(Integer, nullable=False, default=24)
    slot_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=30)
    time_origin: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
    runtime_ms: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    objective_summary: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    weather_restricted_hours: Mapped[list] = mapped_column(
        JSON,
        nullable=False,
        default=list,
    )
    use_osrm: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    input_snapshot_hash: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        index=True,
    )
    is_simulation: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )


class CollectionPlan(Base):
    __tablename__ = "collection_plans"

    id: Mapped[str] = mapped_column(
        String(50),
        primary_key=True,
        default=lambda: str(uuid4()),
    )
    run_id: Mapped[str] = mapped_column(
        ForeignKey("optimization_runs.id"),
        nullable=False,
        index=True,
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    parent_plan_id: Mapped[str | None] = mapped_column(
        ForeignKey("collection_plans.id"),
        nullable=True,
        index=True,
    )
    status: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="draft",
        index=True,
    )
    is_simulation: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    input_revision: Mapped[str] = mapped_column(String(64), nullable=False)
    total_residue_kg: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    scheduled_residue_kg: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    completed_residue_kg: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_cost_inr: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    expected_revenue_inr: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    cleared_fields_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    unserved_fields_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    validator_passed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    validator_notes: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    unserved_explanations: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    activated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )


class CollectionTask(Base):
    __tablename__ = "collection_tasks"

    id: Mapped[str] = mapped_column(
        String(50),
        primary_key=True,
        default=lambda: str(uuid4()),
    )
    plan_id: Mapped[str] = mapped_column(
        ForeignKey("collection_plans.id"),
        nullable=False,
        index=True,
    )
    field_id: Mapped[str] = mapped_column(
        ForeignKey("fields.id"),
        nullable=False,
        index=True,
    )
    baler_id: Mapped[str] = mapped_column(
        ForeignKey("resources.id"),
        nullable=False,
        index=True,
    )
    buyer_id: Mapped[str] = mapped_column(
        ForeignKey("buyers.id"),
        nullable=False,
        index=True,
    )
    assigned_kg: Mapped[int] = mapped_column(Integer, nullable=False)
    baling_start_hour: Mapped[float] = mapped_column(Float, nullable=False)
    baling_end_hour: Mapped[float] = mapped_column(Float, nullable=False)
    clearance_hour: Mapped[float] = mapped_column(Float, nullable=False)
    delivery_hour: Mapped[float] = mapped_column(Float, nullable=False)
    deadline_slack_hours: Mapped[float] = mapped_column(Float, nullable=False)
    operating_cost_inr: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    expected_revenue_inr: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="pending")
    baled_kg: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    loaded_kg: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    delivered_kg: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    completed_kg: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class TransportationTrip(Base):
    __tablename__ = "transportation_trips"

    id: Mapped[str] = mapped_column(
        String(50),
        primary_key=True,
        default=lambda: str(uuid4()),
    )
    plan_id: Mapped[str] = mapped_column(
        ForeignKey("collection_plans.id"),
        nullable=False,
        index=True,
    )
    task_id: Mapped[str] = mapped_column(
        ForeignKey("collection_tasks.id"),
        nullable=False,
        index=True,
    )
    field_id: Mapped[str] = mapped_column(
        ForeignKey("fields.id"),
        nullable=False,
        index=True,
    )
    truck_id: Mapped[str] = mapped_column(
        ForeignKey("resources.id"),
        nullable=False,
        index=True,
    )
    buyer_id: Mapped[str] = mapped_column(
        ForeignKey("buyers.id"),
        nullable=False,
        index=True,
    )
    trip_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    load_kg: Mapped[int] = mapped_column(Integer, nullable=False)
    pickup_start_hour: Mapped[float] = mapped_column(Float, nullable=False)
    arrival_buyer_hour: Mapped[float] = mapped_column(Float, nullable=False)
    unload_end_hour: Mapped[float] = mapped_column(Float, nullable=False)
    distance_km: Mapped[float] = mapped_column(Float, nullable=False)
    distance_source: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        default="haversine_road_factor",
    )
    trip_cost_inr: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    pickup_kg: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    delivered_kg: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="pending")


class ResourceReservation(Base):
    __tablename__ = "resource_reservations"

    id: Mapped[str] = mapped_column(
        String(50),
        primary_key=True,
        default=lambda: str(uuid4()),
    )
    plan_id: Mapped[str] = mapped_column(
        ForeignKey("collection_plans.id"),
        nullable=False,
        index=True,
    )
    resource_id: Mapped[str] = mapped_column(
        ForeignKey("resources.id"),
        nullable=False,
        index=True,
    )
    field_id: Mapped[str] = mapped_column(
        ForeignKey("fields.id"),
        nullable=False,
    )
    task_id: Mapped[str | None] = mapped_column(String(50), nullable=True)
    start_hour: Mapped[float] = mapped_column(Float, nullable=False)
    end_hour: Mapped[float] = mapped_column(Float, nullable=False)
    start_slot: Mapped[int] = mapped_column(Integer, nullable=False)
    end_slot: Mapped[int] = mapped_column(Integer, nullable=False)
    reservation_status: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="active",
        index=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )


class ResourceReservationSlot(Base):
    """Granular slot lock table preventing overlapping active reservations in DB."""

    __tablename__ = "resource_reservation_slots"

    __table_args__ = (
        Index(
            "uq_active_resource_slot",
            "resource_id",
            "slot_index",
            unique=True,
            postgresql_where=text("is_active = true"),
            sqlite_where=text("is_active = 1"),
        ),
    )

    id: Mapped[str] = mapped_column(
        String(50),
        primary_key=True,
        default=lambda: str(uuid4()),
    )
    reservation_id: Mapped[str] = mapped_column(
        ForeignKey("resource_reservations.id"),
        nullable=False,
        index=True,
    )
    plan_id: Mapped[str] = mapped_column(
        ForeignKey("collection_plans.id"),
        nullable=False,
        index=True,
    )
    resource_id: Mapped[str] = mapped_column(
        ForeignKey("resources.id"),
        nullable=False,
    )
    slot_index: Mapped[int] = mapped_column(Integer, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class DisruptionEvent(Base):
    __tablename__ = "disruption_events"

    id: Mapped[str] = mapped_column(
        String(50),
        primary_key=True,
        default=lambda: str(uuid4()),
    )
    plan_id: Mapped[str | None] = mapped_column(
        ForeignKey("collection_plans.id"),
        nullable=True,
        index=True,
    )
    event_type: Mapped[str] = mapped_column(String(50), nullable=False)
    target_entity_type: Mapped[str] = mapped_column(String(30), nullable=False)
    target_entity_id: Mapped[str | None] = mapped_column(String(50), nullable=True)
    disruption_hour: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    severity: Mapped[str] = mapped_column(String(20), nullable=False, default="high")
    details: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    is_simulation: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    reported_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )


class RescueRevision(Base):
    __tablename__ = "rescue_revisions"

    id: Mapped[str] = mapped_column(
        String(50),
        primary_key=True,
        default=lambda: str(uuid4()),
    )
    disruption_event_id: Mapped[str] = mapped_column(
        ForeignKey("disruption_events.id"),
        nullable=False,
        index=True,
    )
    original_plan_id: Mapped[str] = mapped_column(
        ForeignKey("collection_plans.id"),
        nullable=False,
        index=True,
    )
    revised_plan_id: Mapped[str | None] = mapped_column(
        ForeignKey("collection_plans.id"),
        nullable=True,
        index=True,
    )
    status: Mapped[str] = mapped_column(String(30), nullable=False)
    affected_fields: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    rescued_fields: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    unresolved_fields: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    previous_assignments: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    replacement_assignments: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    additional_cost_inr: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    explanation: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    human_intervention_required: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
    )
    is_simulation: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )


class CollectionProgressEvent(Base):
    """Idempotent operational progress events for baling, pickup, and delivery."""

    __tablename__ = "collection_progress_events"

    id: Mapped[str] = mapped_column(
        String(50),
        primary_key=True,
        default=lambda: str(uuid4()),
    )
    idempotency_key: Mapped[str | None] = mapped_column(
        String(120),
        unique=True,
        nullable=True,
        index=True,
    )
    plan_id: Mapped[str] = mapped_column(
        ForeignKey("collection_plans.id"),
        nullable=False,
        index=True,
    )
    task_id: Mapped[str] = mapped_column(
        ForeignKey("collection_tasks.id"),
        nullable=False,
        index=True,
    )
    trip_id: Mapped[str | None] = mapped_column(
        ForeignKey("transportation_trips.id"),
        nullable=True,
        index=True,
    )
    field_id: Mapped[str] = mapped_column(
        ForeignKey("fields.id"),
        nullable=False,
        index=True,
    )
    event_type: Mapped[str] = mapped_column(String(40), nullable=False)
    quantity_kg: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    resulting_status: Mapped[str] = mapped_column(String(30), nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
