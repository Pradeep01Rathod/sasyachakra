from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class OptimizationGenerateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    horizon_hours: int = Field(default=24, ge=6, le=168)
    slot_minutes: int = Field(default=30, ge=15, le=60)
    weather_restricted_hours: list[int] = Field(default_factory=list)
    use_live_weather: bool = False
    use_osrm: bool = False
    field_ids: list[str] | None = None
    is_simulation: bool = False


class TransportationTripSchema(BaseModel):
    id: str
    task_id: str
    field_id: str
    truck_id: str
    truck_name: str | None = None
    buyer_id: str
    buyer_name: str | None = None
    trip_number: int
    load_kg: int
    pickup_start_hour: float
    arrival_buyer_hour: float
    unload_end_hour: float
    distance_km: float
    distance_source: str
    trip_cost_inr: float
    pickup_kg: int = 0
    delivered_kg: int = 0
    status: str

    model_config = ConfigDict(from_attributes=True)


class CollectionTaskSchema(BaseModel):
    id: str
    field_id: str
    field_name: str | None = None
    crop_type: str | None = None
    baler_id: str
    baler_name: str | None = None
    buyer_id: str
    buyer_name: str | None = None
    assigned_kg: int
    baling_start_hour: float
    baling_end_hour: float
    clearance_hour: float
    delivery_hour: float
    deadline_slack_hours: float
    operating_cost_inr: float
    expected_revenue_inr: float
    status: str
    baled_kg: int = 0
    loaded_kg: int = 0
    delivered_kg: int = 0
    completed_kg: int = 0
    notes: str | None = None
    trips: list[TransportationTripSchema] = Field(default_factory=list)

    model_config = ConfigDict(from_attributes=True)


class PlanSummarySchema(BaseModel):
    id: str
    run_id: str
    version: int
    parent_plan_id: str | None = None
    status: str
    is_simulation: bool
    input_revision: str
    total_residue_kg: int
    scheduled_residue_kg: int
    completed_residue_kg: int
    total_cost_inr: float
    expected_revenue_inr: float
    cleared_fields_count: int
    unserved_fields_count: int
    validator_passed: bool
    validator_notes: dict
    unserved_explanations: list[dict]
    created_at: datetime
    activated_at: datetime | None = None

    model_config = ConfigDict(from_attributes=True)


class PlanDetailSchema(PlanSummarySchema):
    solver_status: str
    runtime_ms: float
    horizon_hours: int
    slot_minutes: int
    weather_restricted_hours: list[int] = Field(default_factory=list)
    use_osrm: bool = False
    objective_summary: dict
    tasks: list[CollectionTaskSchema] = Field(default_factory=list)
    trips: list[TransportationTripSchema] = Field(default_factory=list)


class PlanActivateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_input_revision: str | None = None


class ProgressActionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    quantity_kg: int | None = Field(default=None, gt=0, le=2147483647)
    notes: str | None = Field(default=None, max_length=300)
    idempotency_key: str | None = Field(default=None, max_length=120)


class DisruptionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    plan_id: str | None = None
    event_type: Literal[
        "baler_breakdown",
        "truck_breakdown",
        "resource_maintenance",
        "buyer_cancellation",
        "buyer_capacity_reduction",
        "weather_disruption",
        "transport_delay",
        "deadline_change",
    ]
    target_entity_type: Literal["resource", "buyer", "field", "weather"]
    target_entity_id: str | None = None
    disruption_hour: float = Field(default=0.0, ge=0.0, le=168.0)
    new_capacity_kg: int | None = Field(default=None, ge=0)
    new_deadline_hour: int | None = Field(default=None, ge=1)
    delay_hours: float | None = Field(default=None, ge=0.0, le=48.0)
    restricted_hours: list[int] = Field(default_factory=list)
    reason: str = Field(default="", max_length=300)
    is_simulation: bool = False
    auto_activate_revised: bool = True


class RescueRevisionResponse(BaseModel):
    id: str
    disruption_event_id: str
    original_plan_id: str
    revised_plan_id: str | None = None
    status: str
    disruption_reason: str
    affected_fields: list[dict]
    rescued_fields: list[dict]
    unresolved_fields: list[dict]
    previous_assignments: list[dict]
    replacement_assignments: list[dict]
    additional_cost_inr: float
    explanation: dict
    human_intervention_required: bool
    is_simulation: bool
    created_at: datetime
    revised_plan: PlanDetailSchema | None = None
