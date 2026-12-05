from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class RoutingNode(BaseModel):
    id: str
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    label: str | None = None


class RoutingMatrixRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    origins: list[RoutingNode] = Field(min_length=1, max_length=50)
    destinations: list[RoutingNode] = Field(min_length=1, max_length=50)
    speed_kmph: float = Field(default=35.0, gt=0, le=120)
    use_osrm: bool = True


class HarvestEstimateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    field_id: str
    source_type: Literal["manual_confirmed", "synthetic_fixture", "sentinel2_l2a"] = (
        "manual_confirmed"
    )
    confirmed_residue_kg: int | None = Field(default=None, gt=0)
    ndvi_pre_harvest: float | None = Field(default=None, ge=-1.0, le=1.0)
    ndvi_post_harvest: float | None = Field(default=None, ge=-1.0, le=1.0)
    cloud_cover_pct: float | None = Field(default=None, ge=0.0, le=100.0)
    residue_to_product_ratio: float | None = Field(default=None, gt=0.0, le=5.0)
    recoverable_fraction: float | None = Field(default=None, gt=0.0, le=1.0)
    yield_kg_per_hectare: float | None = Field(default=None, gt=0.0, le=30000.0)


class HarvestEstimateResponse(BaseModel):
    id: str
    field_id: str
    source_type: str
    crop_type: str
    area_hectares: float
    ndvi_mean: float | None = None
    ndvi_delta: float | None = None
    cloud_cover_pct: float | None = None
    acquisition_timestamp: datetime | None = None
    estimated_residue_kg: int
    confirmed_residue_kg: int | None = None
    confidence: str
    assumptions: dict
    verified: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
