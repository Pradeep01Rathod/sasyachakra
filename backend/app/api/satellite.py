
from datetime import datetime
from typing import Literal

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query
)

from sqlalchemy import select, func
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.hotspot import FireHotspot

from app.services.firms_service import (
    fetch_hotspots,
    FIRMSServiceError
)


SatelliteSource = Literal[
    "VIIRS_NOAA20_NRT",
    "VIIRS_NOAA21_NRT"
]


router = APIRouter(
    prefix="/satellite",
    tags=["Satellite Intelligence"]
)


# 1. Retrieve live NASA FIRMS observations
@router.get("/live")
def get_live_hotspots(

    days: int = Query(default=3, ge=1, le=5),

    source: SatelliteSource = "VIIRS_NOAA20_NRT"

):

    try:

        return fetch_hotspots(
            days=days,
            source=source
        )

    except FIRMSServiceError as error:

        raise HTTPException(
            status_code=502,
            detail=str(error)
        ) from None


# 2. Synchronize satellite observations to Supabase
@router.post("/sync")
def sync_hotspots(

    days: int = Query(default=3, ge=1, le=5),

    source: SatelliteSource = "VIIRS_NOAA20_NRT",

    db: Session = Depends(get_db)

):

    try:

        result = fetch_hotspots(
            days=days,
            source=source
        )

    except FIRMSServiceError as error:

        raise HTTPException(
            status_code=502,
            detail=str(error)
        ) from None

    inserted_count = 0

    try:

        for hotspot in result["hotspots"]:

            record = dict(hotspot)

            record["detected_at"] = (
                datetime.fromisoformat(
                    record["detected_at"]
                )
            )

            record["fetched_at"] = (
                datetime.fromisoformat(
                    result["fetched_at"]
                )
            )

            statement = (
                insert(FireHotspot)
                .values(**record)
                .on_conflict_do_nothing(
                    constraint="unique_satellite_detection"
                )
                .returning(FireHotspot.id)
            )

            inserted_id = db.execute(
                statement
            ).scalar_one_or_none()

            if inserted_id is not None:

                inserted_count += 1

        db.commit()

    except SQLAlchemyError:

        db.rollback()

        raise HTTPException(
            status_code=503,
            detail="Satellite database synchronization failed"
        ) from None

    return {
        "status": "success",
        "provider": "NASA FIRMS",
        "source": source,
        "fetched_at": result["fetched_at"],
        "bounding_box": result["bounding_box"],
        "received_hotspots": result["total_hotspots"],
        "new_hotspots": inserted_count,
        "duplicate_hotspots": (
            result["total_hotspots"] - inserted_count
        ),
        "message": "Satellite synchronization completed"
    }


# 3. Retrieve stored satellite observations
@router.get("/hotspots")
def get_stored_hotspots(

    source: SatelliteSource | None = None,

    offset: int = Query(default=0, ge=0),

    limit: int = Query(default=100, ge=1, le=1000),

    db: Session = Depends(get_db)

):

    statement = select(FireHotspot)

    if source is not None:

        statement = statement.where(
            FireHotspot.source == source
        )

    statement = (
        statement
        .order_by(
            FireHotspot.detected_at.desc(),
            FireHotspot.id
        )
        .offset(offset)
        .limit(limit)
    )

    hotspots = db.scalars(statement).all()

    return [

        {
            "id": item.id,
            "latitude": item.latitude,
            "longitude": item.longitude,
            "detected_at": item.detected_at,
            "satellite": item.satellite,
            "instrument": item.instrument,
            "confidence": item.confidence,
            "confidence_code": item.confidence_code,
            "frp_mw": item.frp_mw,
            "daynight": item.daynight,
            "source": item.source,
            "data_provider": item.data_provider,
            "fetched_at": item.fetched_at
        }

        for item in hotspots
    ]


# 4. Retrieve stored satellite statistics
@router.get("/summary")
def get_satellite_summary(

    db: Session = Depends(get_db)

):

    total = db.scalar(
        select(func.count()).select_from(FireHotspot)
    )

    high_confidence = db.scalar(

        select(func.count())
        .select_from(FireHotspot)
        .where(FireHotspot.confidence == "high")

    )

    nominal_confidence = db.scalar(

        select(func.count())
        .select_from(FireHotspot)
        .where(FireHotspot.confidence == "nominal")

    )

    low_confidence = db.scalar(

        select(func.count())
        .select_from(FireHotspot)
        .where(FireHotspot.confidence == "low")

    )

    latest_detection = db.scalar(

        select(func.max(FireHotspot.detected_at))

    )

    return {
        "provider": "NASA FIRMS",
        "data_scope": "all_stored_observations",
        "total_hotspots": total,
        "high_confidence": high_confidence,
        "nominal_confidence": nominal_confidence,
        "low_confidence": low_confidence,
        "unknown_confidence": (
            total
            - high_confidence
            - nominal_confidence
            - low_confidence
        ),
        "latest_detection": latest_detection,
        "disclaimer": (
            "Satellite thermal anomalies are observations, "
            "not predictions of crop residue burning."
        )
    }
