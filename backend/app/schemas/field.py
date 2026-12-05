
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    model_validator
)


class FieldBase(BaseModel):

    model_config = ConfigDict(
        str_strip_whitespace=True,
        extra="forbid",
        allow_inf_nan=False
    )

    farmer_id: str = Field(
        min_length=1,
        max_length=50
    )

    name: str = Field(
        min_length=2,
        max_length=100
    )

    latitude: float = Field(ge=-90, le=90)

    longitude: float = Field(ge=-180, le=180)

    area_hectares: float = Field(gt=0)

    crop_type: str = Field(
        default="paddy",
        min_length=1,
        max_length=50
    )

    residue_kg: int = Field(
        gt=0,
        le=2147483647
    )

    ready_hour: int = Field(
        default=0,
        ge=0,
        le=2147483647
    )

    deadline_hour: int = Field(
        gt=0,
        le=2147483647
    )

    @model_validator(mode="after")
    def validate_deadline(self):

        if self.deadline_hour <= self.ready_hour:
            raise ValueError(
                "Deadline must be greater than ready hour"
            )

        return self


class FieldCreate(FieldBase):
    pass


class FieldUpdate(FieldBase):
    pass


class FieldResponse(FieldBase):

    id: str

    status: str

    model_config = ConfigDict(from_attributes=True)
