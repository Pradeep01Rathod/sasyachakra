
from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator
)


class BuyerBase(BaseModel):

    model_config = ConfigDict(
        str_strip_whitespace=True,
        extra="forbid",
        allow_inf_nan=False
    )

    name: str = Field(
        min_length=2,
        max_length=150
    )

    buyer_type: str = Field(
        min_length=2,
        max_length=50
    )

    contact_person: str | None = Field(
        default=None,
        max_length=100
    )

    phone: str | None = Field(
        default=None,
        max_length=20
    )

    latitude: float = Field(ge=-90, le=90)

    longitude: float = Field(ge=-180, le=180)

    accepted_crops: list[str] = Field(
        min_length=1,
        max_length=50
    )

    demand_kg: int = Field(
        gt=0,
        le=2147483647
    )

    intake_kg_per_hour: int = Field(
        gt=0,
        le=2147483647
    )

    price_per_kg: float = Field(ge=0)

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
        "active",
        "inactive"
    ] = "active"

    @field_validator("accepted_crops")
    @classmethod
    def validate_crops(cls, crops):

        cleaned_crops = []

        for crop in crops:

            crop = crop.strip().lower()

            if not crop:
                raise ValueError(
                    "Crop name cannot be empty"
                )

            if len(crop) > 50:
                raise ValueError(
                    "Crop name is too long"
                )

            if crop not in cleaned_crops:
                cleaned_crops.append(crop)

        return cleaned_crops

    @model_validator(mode="after")
    def validate_availability(self):

        if self.available_until_hour <= self.available_from_hour:
            raise ValueError(
                "Availability end must be greater than start"
            )

        return self


class BuyerCreate(BuyerBase):
    pass


class BuyerUpdate(BuyerBase):
    pass


class BuyerResponse(BuyerBase):

    id: str

    model_config = ConfigDict(from_attributes=True)

from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator
)


class BuyerBase(BaseModel):

    model_config = ConfigDict(
        str_strip_whitespace=True,
        extra="forbid",
        allow_inf_nan=False
    )

    name: str = Field(min_length=2, max_length=150)

    buyer_type: str = Field(
        min_length=2,
        max_length=50
    )

    contact_person: str | None = Field(
        default=None,
        max_length=100
    )

    phone: str | None = Field(
        default=None,
        max_length=20
    )

    latitude: float = Field(ge=-90, le=90)

    longitude: float = Field(ge=-180, le=180)

    accepted_crops: list[str] = Field(
        min_length=1,
        max_length=50
    )

    demand_kg: int = Field(
        gt=0,
        le=2147483647
    )

    intake_kg_per_hour: int = Field(
        gt=0,
        le=2147483647
    )

    price_per_kg: float = Field(ge=0)

    available_from_hour: int = Field(
        default=0,
        ge=0,
        le=2147483647
    )

    available_until_hour: int = Field(
        gt=0,
        le=2147483647
    )

    status: Literal["active", "inactive"] = "active"

    @field_validator("accepted_crops")
    @classmethod
    def validate_crops(cls, crops):

        cleaned_crops = []

        for crop in crops:

            crop = crop.strip().lower()

            if not crop:
                raise ValueError(
                    "Crop name cannot be empty"
                )

            if len(crop) > 50:
                raise ValueError(
                    "Crop name is too long"
                )

            if crop not in cleaned_crops:
                cleaned_crops.append(crop)

        return cleaned_crops

    @model_validator(mode="after")
    def validate_availability(self):

        if self.available_until_hour <= self.available_from_hour:
            raise ValueError(
                "Availability end must be greater than start"
            )

        return self


class BuyerCreate(BuyerBase):
    pass


class BuyerUpdate(BuyerBase):
    pass


class BuyerResponse(BuyerBase):

    id: str

    model_config = ConfigDict(from_attributes=True)
