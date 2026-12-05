
from datetime import datetime
from uuid import uuid4

from sqlalchemy import (
    String,
    Float,
    DateTime,
    CheckConstraint,
    UniqueConstraint,
    func
)

from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class FireHotspot(Base):

    __tablename__ = "fire_hotspots"

    __table_args__ = (

        CheckConstraint(
            "latitude BETWEEN -90 AND 90",
            name="hotspot_valid_latitude"
        ),

        CheckConstraint(
            "longitude BETWEEN -180 AND 180",
            name="hotspot_valid_longitude"
        ),

        UniqueConstraint(
            "source",
            "latitude",
            "longitude",
            "detected_at",
            name="unique_satellite_detection"
        )
    )

    id: Mapped[str] = mapped_column(
        String(50),
        primary_key=True,
        default=lambda: str(uuid4())
    )

    latitude: Mapped[float] = mapped_column(
        Float,
        nullable=False
    )

    longitude: Mapped[float] = mapped_column(
        Float,
        nullable=False
    )

    detected_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        index=True
    )

    satellite: Mapped[str] = mapped_column(
        String(30),
        nullable=False
    )

    instrument: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="VIIRS"
    )

    confidence: Mapped[str] = mapped_column(
        String(20),
        nullable=False
    )

    confidence_code: Mapped[str] = mapped_column(
        String(10),
        nullable=False
    )

    frp_mw: Mapped[float | None] = mapped_column(
        Float,
        nullable=True
    )

    daynight: Mapped[str | None] = mapped_column(
        String(10),
        nullable=True
    )

    source: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        index=True
    )

    data_provider: Mapped[str] = mapped_column(
        String(50),
        default="NASA FIRMS"
    )

    fetched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now()
    )
