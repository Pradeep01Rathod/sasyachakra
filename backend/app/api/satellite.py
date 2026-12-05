from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.hotspot import FireHotspot
from app.models.intelligence import SatelliteSyncRun
from app.services.firms_service import (
    DEFAULT_BBOX,
    FIRMSServiceError,
    fetch_hotspots,
)

SatelliteSource = Literal["VIIRS_NOAA20_NRT", "VIIRS_NOAA21_NRT"]
ConfidenceLevel = Literal["low", "nominal", "high"]

router = APIRouter(prefix="/satellite", tags=["Satellite Intelligence"])


def _parse_bbox(bbox: str | None) -> tuple[float, float, float, float]:
    if not bbox:
        return DEFAULT_BBOX
    parts = [p.strip() for p in bbox.split(",")]
    if len(parts) != 4:
        raise HTTPException(
            status_code=422,
            detail="bbox must have 4 comma-separated values: west,south,east,north",
        )
    try:
        vals = tuple(float(p) for p in parts)
        west, south, east, north = vals
        if not (-180 <= west < east <= 180 and -90 <= south < north <= 90):
            raise ValueError("Bounding box out of range")
        return vals  # type: ignore[return-value]
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=f"Invalid bbox: {exc}") from None


@router.get("/live")
def get_live_hotspots(
    days: int = Query(default=3, ge=1, le=5),
    source: SatelliteSource = "VIIRS_NOAA20_NRT",
    bbox: str | None = Query(
        default=None,
        description="Optional west,south,east,north bounding box",
    ),
    confidence: ConfidenceLevel | None = None,
):
    parsed_bbox = _parse_bbox(bbox)
    try:
        return fetch_hotspots(
            bbox=parsed_bbox,
            days=days,
            source=source,
            confidence_filter=confidence,
        )
    except FIRMSServiceError as error:
        raise HTTPException(status_code=502, detail=str(error)) from None


@router.post("/sync")
def sync_hotspots(
    days: int = Query(default=3, ge=1, le=5),
    source: SatelliteSource = "VIIRS_NOAA20_NRT",
    bbox: str | None = Query(default=None),
    db: Session = Depends(get_db),
):
    parsed_bbox = _parse_bbox(bbox)
    try:
        result = fetch_hotspots(bbox=parsed_bbox, days=days, source=source)
    except FIRMSServiceError as error:
        sync_log = SatelliteSyncRun(
            provider="NASA FIRMS",
            source=source,
            bounding_box=list(parsed_bbox),
            days=days,
            status="error",
            received_count=0,
            inserted_count=0,
            error_message=str(error),
        )
        db.add(sync_log)
        db.commit()
        raise HTTPException(status_code=502, detail=str(error)) from None

    inserted_count = 0
    dialect_name = db.bind.dialect.name if db.bind is not None else "postgresql"

    try:
        for hotspot in result["hotspots"]:
            record = dict(hotspot)
            record["detected_at"] = datetime.fromisoformat(record["detected_at"])
            record["fetched_at"] = datetime.fromisoformat(result["fetched_at"])

            if dialect_name == "postgresql":
                statement = (
                    pg_insert(FireHotspot)
                    .values(**record)
                    .on_conflict_do_nothing(constraint="unique_satellite_detection")
                    .returning(FireHotspot.id)
                )
                inserted_id = db.execute(statement).scalar_one_or_none()
                if inserted_id is not None:
                    inserted_count += 1
            else:
                exists = db.scalar(
                    select(FireHotspot.id).where(
                        FireHotspot.source == record["source"],
                        FireHotspot.latitude == record["latitude"],
                        FireHotspot.longitude == record["longitude"],
                        FireHotspot.detected_at == record["detected_at"],
                    )
                )
                if exists is None:
                    db.add(FireHotspot(**record))
                    db.flush()
                    inserted_count += 1

        sync_status = "empty" if result["total_hotspots"] == 0 else "success"
        sync_log = SatelliteSyncRun(
            provider="NASA FIRMS",
            source=source,
            bounding_box=result["bounding_box"],
            days=days,
            status=sync_status,
            received_count=result["total_hotspots"],
            inserted_count=inserted_count,
        )
        db.add(sync_log)
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(
            status_code=503,
            detail="Satellite database synchronization failed",
        ) from None

    return {
        "status": sync_status,
        "provider": "NASA FIRMS",
        "source": source,
        "fetched_at": result["fetched_at"],
        "bounding_box": result["bounding_box"],
        "received_hotspots": result["total_hotspots"],
        "new_hotspots": inserted_count,
        "duplicate_hotspots": result["total_hotspots"] - inserted_count,
        "message": (
            "Satellite synchronization succeeded with zero observations in bounding box"
            if sync_status == "empty"
            else "Satellite synchronization completed"
        ),
    }


@router.get("/hotspots")
def get_stored_hotspots(
    source: SatelliteSource | None = None,
    confidence: ConfidenceLevel | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=1000),
    db: Session = Depends(get_db),
):
    statement = select(FireHotspot)
    if source is not None:
        statement = statement.where(FireHotspot.source == source)
    if confidence is not None:
        statement = statement.where(FireHotspot.confidence == confidence)
    if date_from is not None:
        statement = statement.where(FireHotspot.detected_at >= date_from)
    if date_to is not None:
        statement = statement.where(FireHotspot.detected_at <= date_to)

    statement = (
        statement.order_by(FireHotspot.detected_at.desc(), FireHotspot.id)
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
            "fetched_at": item.fetched_at,
        }
        for item in hotspots
    ]


@router.get("/summary")
def get_satellite_summary(db: Session = Depends(get_db)):
    total = db.scalar(select(func.count()).select_from(FireHotspot)) or 0
    high_confidence = (
        db.scalar(
            select(func.count())
            .select_from(FireHotspot)
            .where(FireHotspot.confidence == "high")
        )
        or 0
    )
    nominal_confidence = (
        db.scalar(
            select(func.count())
            .select_from(FireHotspot)
            .where(FireHotspot.confidence == "nominal")
        )
        or 0
    )
    low_confidence = (
        db.scalar(
            select(func.count())
            .select_from(FireHotspot)
            .where(FireHotspot.confidence == "low")
        )
        or 0
    )
    latest_detection = db.scalar(select(func.max(FireHotspot.detected_at)))
    latest_sync = db.scalars(
        select(SatelliteSyncRun).order_by(SatelliteSyncRun.synced_at.desc()).limit(1)
    ).first()

    return {
        "provider": "NASA FIRMS",
        "data_scope": "all_stored_observations",
        "total_hotspots": total,
        "high_confidence": high_confidence,
        "nominal_confidence": nominal_confidence,
        "low_confidence": low_confidence,
        "unknown_confidence": (
            total - high_confidence - nominal_confidence - low_confidence
        ),
        "latest_detection": latest_detection,
        "latest_sync": (
            {
                "status": latest_sync.status,
                "source": latest_sync.source,
                "received_count": latest_sync.received_count,
                "inserted_count": latest_sync.inserted_count,
                "error_message": latest_sync.error_message,
                "synced_at": latest_sync.synced_at,
            }
            if latest_sync
            else None
        ),
        "disclaimer": (
            "Satellite thermal anomalies are observations, "
            "not predictions of crop residue burning."
        ),
    }


@router.get("/sync-runs")
def get_sync_runs(
    limit: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    runs = db.scalars(
        select(SatelliteSyncRun)
        .order_by(SatelliteSyncRun.synced_at.desc())
        .limit(limit)
    ).all()
    return [
        {
            "id": r.id,
            "provider": r.provider,
            "source": r.source,
            "bounding_box": r.bounding_box,
            "days": r.days,
            "status": r.status,
            "received_count": r.received_count,
            "inserted_count": r.inserted_count,
            "error_message": r.error_message,
            "synced_at": r.synced_at,
        }
        for r in runs
    ]
