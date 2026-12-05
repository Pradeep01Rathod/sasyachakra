
from uuid import uuid4

from sqlalchemy import (
    String,
    Float,
    Integer,
    CheckConstraint
)

from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class Resource(Base):

    __tablename__ = "resources"

    __table_args__ = (

        CheckConstraint(
            "resource_type IN ('baler', 'truck')",
            name="valid_resource_type"
        ),

        CheckConstraint(
            "latitude BETWEEN -90 AND 90",
            name="resource_valid_latitude"
        ),

        CheckConstraint(
            "longitude BETWEEN -180 AND 180",
            name="resource_valid_longitude"
        ),

        CheckConstraint(
            "travel_speed_kmph > 0",
            name="positive_travel_speed"
        ),

        CheckConstraint(
            "cost_per_hour >= 0",
            name="nonnegative_resource_cost"
        ),

        CheckConstraint(
            "available_from_hour >= 0 AND "
            "available_until_hour > available_from_hour",
            name="valid_resource_availability"
        ),

        CheckConstraint(
            "status IN ('available', "
            "'unavailable', 'maintenance')",
            name="valid_resource_status"
        ),

        CheckConstraint(
            "(resource_type = 'baler' AND "
            "processing_kg_per_hour IS NOT NULL AND "
            "processing_kg_per_hour > 0 AND "
            "load_capacity_kg IS NULL) OR "
            "(resource_type = 'truck' AND "
            "load_capacity_kg IS NOT NULL AND "
            "load_capacity_kg > 0 AND "
            "processing_kg_per_hour IS NULL)",
            name="valid_resource_capacity"
        )
    )

    id: Mapped[str] = mapped_column(
        String(50),
        primary_key=True,
        default=lambda: str(uuid4())
    )

    name: Mapped[str] = mapped_column(
        String(100),
        nullable=False
    )

    resource_type: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        index=True
    )

    operator_name: Mapped[str] = mapped_column(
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

    processing_kg_per_hour: Mapped[int | None] = (
        mapped_column(Integer, nullable=True)
    )

    load_capacity_kg: Mapped[int | None] = (
        mapped_column(Integer, nullable=True)
    )

    travel_speed_kmph: Mapped[float] = mapped_column(
        Float,
        nullable=False
    )

    cost_per_hour: Mapped[float] = mapped_column(
        Float,
        nullable=False
    )

    available_from_hour: Mapped[int] = mapped_column(
        Integer,
        default=0
    )

    available_until_hour: Mapped[int] = mapped_column(
        Integer,
        nullable=False
    )

    status: Mapped[str] = mapped_column(
        String(30),
        default="available"
    )
