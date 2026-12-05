
from uuid import uuid4

from sqlalchemy import (
    String,
    Float,
    Integer,
    JSON,
    CheckConstraint
)

from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class Buyer(Base):

    __tablename__ = "buyers"

    __table_args__ = (

        CheckConstraint(
            "latitude BETWEEN -90 AND 90",
            name="buyer_valid_latitude"
        ),

        CheckConstraint(
            "longitude BETWEEN -180 AND 180",
            name="buyer_valid_longitude"
        ),

        CheckConstraint(
            "demand_kg > 0",
            name="positive_buyer_demand"
        ),

        CheckConstraint(
            "intake_kg_per_hour > 0",
            name="positive_buyer_intake"
        ),

        CheckConstraint(
            "price_per_kg >= 0",
            name="valid_buyer_price"
        ),

        CheckConstraint(
            "available_from_hour >= 0 AND "
            "available_until_hour > available_from_hour",
            name="valid_buyer_availability"
        ),

        CheckConstraint(
            "status IN ('active', 'inactive')",
            name="valid_buyer_status"
        )
    )

    id: Mapped[str] = mapped_column(
        String(50),
        primary_key=True,
        default=lambda: str(uuid4())
    )

    name: Mapped[str] = mapped_column(
        String(150),
        nullable=False
    )

    buyer_type: Mapped[str] = mapped_column(
        String(50),
        nullable=False
    )

    contact_person: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True
    )

    phone: Mapped[str | None] = mapped_column(
        String(20),
        nullable=True
    )

    latitude: Mapped[float] = mapped_column(
        Float,
        nullable=False
    )

    longitude: Mapped[float] = mapped_column(
        Float,
        nullable=False
    )

    accepted_crops: Mapped[list[str]] = mapped_column(
        JSON,
        nullable=False
    )

    demand_kg: Mapped[int] = mapped_column(
        Integer,
        nullable=False
    )

    intake_kg_per_hour: Mapped[int] = mapped_column(
        Integer,
        nullable=False
    )

    price_per_kg: Mapped[float] = mapped_column(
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
        String(20),
        default="active"
    )
