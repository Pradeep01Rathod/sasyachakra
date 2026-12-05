
from uuid import uuid4

from sqlalchemy import (
    String,
    Float,
    Integer,
    ForeignKey,
    CheckConstraint
)

from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class FarmField(Base):

    __tablename__ = "fields"

    __table_args__ = (

        CheckConstraint(
            "area_hectares > 0",
            name="positive_area"
        ),

        CheckConstraint(
            "residue_kg > 0",
            name="positive_residue"
        ),

        CheckConstraint(
            "latitude BETWEEN -90 AND 90",
            name="valid_latitude"
        ),

        CheckConstraint(
            "longitude BETWEEN -180 AND 180",
            name="valid_longitude"
        ),

        CheckConstraint(
            "ready_hour >= 0 AND deadline_hour > ready_hour",
            name="valid_deadline"
        ),
    )

    id: Mapped[str] = mapped_column(
        String(50),
        primary_key=True,
        default=lambda: str(uuid4())
    )

    farmer_id: Mapped[str] = mapped_column(
        ForeignKey("farmers.id"),
        nullable=False,
        index=True
    )

    name: Mapped[str] = mapped_column(
        String(100),
        nullable=False
    )

    latitude: Mapped[float] = mapped_column(
        Float,
        nullable=False
    )

    longitude: Mapped[float] = mapped_column(
        Float,
        nullable=False
    )

    area_hectares: Mapped[float] = mapped_column(
        Float,
        nullable=False
    )

    crop_type: Mapped[str] = mapped_column(
        String(50),
        default="paddy"
    )

    residue_kg: Mapped[int] = mapped_column(
        Integer,
        nullable=False
    )

    ready_hour: Mapped[int] = mapped_column(
        Integer,
        default=0
    )

    deadline_hour: Mapped[int] = mapped_column(
        Integer,
        nullable=False
    )

    status: Mapped[str] = mapped_column(
        String(30),
        default="pending"
    )
