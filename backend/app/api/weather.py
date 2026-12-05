from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.services.weather_service import get_weather_forecast

router = APIRouter(prefix="/weather", tags=["Weather Intelligence"])


@router.get("/forecast")
def fetch_weather_forecast(
    latitude: float = Query(default=30.285, ge=-90, le=90),
    longitude: float = Query(default=75.870, ge=-180, le=180),
    horizon_hours: int = Query(default=24, ge=6, le=168),
    force_refresh: bool = Query(default=False),
    db: Session = Depends(get_db),
):
    return get_weather_forecast(
        db=db,
        latitude=latitude,
        longitude=longitude,
        horizon_hours=horizon_hours,
        force_refresh=force_refresh,
    )
