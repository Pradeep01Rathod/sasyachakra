
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class FarmerBase(BaseModel):

    model_config = ConfigDict(
        str_strip_whitespace=True,
        extra="forbid"
    )

    name: str = Field(min_length=2, max_length=100)

    phone: str | None = Field(
        default=None,
        max_length=20
    )

    village: str = Field(min_length=1, max_length=100)

    district: str = Field(min_length=1, max_length=100)

    state: str = Field(min_length=1, max_length=100)


class FarmerCreate(FarmerBase):
    pass


class FarmerUpdate(FarmerBase):
    pass


class FarmerResponse(FarmerBase):

    id: str

    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
