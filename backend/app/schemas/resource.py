
from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    model_validator
)


class ResourceBase(BaseModel):

    model_config = ConfigDict(
        str_strip_whitespace=True,
        extra="forbid",
        allow_inf_nan=False
    )

    name: str = Field(
        min_length=2,
        max_length=100
    )

    resource_type: Literal["baler", "truck"]

    operator_name: str = Field(
        min_length=2,
        max_length=100
    )

    latitude: float = Field(ge=-90, le=90)

    longitude: float = Field(ge=-180, le=180)

    processing_kg_per_hour: int | None = Field(
        default=None,
        gt=0,
        le=2147483647
    )

    load_capacity_kg: int | None = Field(
        default=None,
        gt=0,
        le=2147483647
    )

    travel_speed_kmph: float = Field(gt=0)

    cost_per_hour: float = Field(ge=0)

    available_from_hour: int = Field(
        default=0,
        ge=0,
        le=2147483647
    )

    available_until_hour: int = Field(
        gt=0,
        le=2147483647
    )

    status: Literal[
        "available",
        "unavailable",
        "maintenance"
    ] = "available"

    @model_validator(mode="after")
    def validate_resource(self):

        if self.available_until_hour <= self.available_from_hour:
            raise ValueError(
                "Availability end must be greater than start"
            )

        if self.resource_type == "baler":

            if self.processing_kg_per_hour is None:
                raise ValueError(
                    "Baler must have a processing capacity"
                )

            if self.load_capacity_kg is not None:
                raise ValueError(
                    "Baler cannot have a truck load capacity"
                )

        if self.resource_type == "truck":

            if self.load_capacity_kg is None:
                raise ValueError(
                    "Truck must have a load capacity"
                )

            if self.processing_kg_per_hour is not None:
                raise ValueError(
                    "Truck cannot have a baler processing capacity"
                )

        return self


class ResourceCreate(ResourceBase):
    pass


class ResourceUpdate(ResourceBase):
    pass


class ResourceResponse(ResourceBase):

    id: str

    model_config = ConfigDict(from_attributes=True)
