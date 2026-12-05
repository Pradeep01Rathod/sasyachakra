import logging
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.intelligence import WeatherObservation

logger = logging.getLogger(__name__)

RAIN_PROBABILITY_THRESHOLD_PCT = 70.0
PRECIPITATION_THRESHOLD_MM = 2.0
WIND_SPEED_THRESHOLD_KMPH = 35.0


def evaluate_weather_disruptions(forecast_hours: list[dict[str, Any]]) -> dict[str, Any]:
    """Identify hours where weather conditions restrict safe baling or transport."""
    restricted_hours: list[int] = []
    reasons: list[dict[str, Any]] = []

    for idx, entry in enumerate(forecast_hours):
        precip_mm = float(entry.get("precipitation_mm") or 0.0)
        rain_prob = float(entry.get("precipitation_probability") or 0.0)
        wind_kmph = float(entry.get("wind_speed_kmph") or 0.0)

        hour_reasons = []
        if precip_mm >= PRECIPITATION_THRESHOLD_MM:
            hour_reasons.append(f"Precipitation {precip_mm:.1f} mm/hr >= {PRECIPITATION_THRESHOLD_MM}")
        if rain_prob >= RAIN_PROBABILITY_THRESHOLD_PCT:
            hour_reasons.append(f"Rain probability {rain_prob:.0f}% >= {RAIN_PROBABILITY_THRESHOLD_PCT:.0f}%")
        if wind_kmph >= WIND_SPEED_THRESHOLD_KMPH:
            hour_reasons.append(f"Wind speed {wind_kmph:.1f} km/h >= {WIND_SPEED_THRESHOLD_KMPH:.0f}")

        if hour_reasons:
            restricted_hours.append(idx)
            reasons.append(
                {
                    "relative_hour": idx,
                    "timestamp": entry.get("timestamp"),
                    "reasons": hour_reasons,
                }
            )

    return {
        "has_disruption": len(restricted_hours) > 0,
        "restricted_hours": restricted_hours,
        "details": reasons,
        "thresholds": {
            "precipitation_mm_per_hr": PRECIPITATION_THRESHOLD_MM,
            "rain_probability_pct": RAIN_PROBABILITY_THRESHOLD_PCT,
            "wind_speed_kmph": WIND_SPEED_THRESHOLD_KMPH,
        },
    }


def get_weather_forecast(
    db: Session,
    latitude: float = 30.285,
    longitude: float = 75.870,
    horizon_hours: int = 24,
    force_refresh: bool = False,
) -> dict[str, Any]:
    """Retrieve Open-Meteo hourly forecast with DB caching and honest failure reporting."""
    now = datetime.now(timezone.utc)
    rounded_lat = round(latitude, 2)
    rounded_lon = round(longitude, 2)

    if not force_refresh:
        cached = db.scalars(
            select(WeatherObservation)
            .where(
                WeatherObservation.latitude == rounded_lat,
                WeatherObservation.longitude == rounded_lon,
                WeatherObservation.source_status.in_(["live", "cached"]),
                WeatherObservation.expires_at > now,
            )
            .order_by(WeatherObservation.fetched_at.desc())
            .limit(1)
        ).first()
        if cached is not None:
            return {
                "provider": cached.provider,
                "source_status": "cached",
                "latitude": rounded_lat,
                "longitude": rounded_lon,
                "fetched_at": cached.fetched_at.isoformat(),
                "expires_at": cached.expires_at.isoformat(),
                "hourly": cached.forecast_data.get("hourly", [])[:horizon_hours],
                "disruption_flags": cached.disruption_flags,
                "disclaimer": (
                    "Weather forecasts identify operational collection risks; "
                    "missing or unfavorable weather is never treated as favorable."
                ),
            }

    url = f"{settings.OPEN_METEO_BASE_URL}/forecast"
    params = {
        "latitude": rounded_lat,
        "longitude": rounded_lon,
        "hourly": (
            "temperature_2m,precipitation_probability,precipitation,"
            "wind_speed_10m,wind_direction_10m"
        ),
        "forecast_days": max(1, min(7, (horizon_hours + 23) // 24)),
        "timezone": "UTC",
    }

    try:
        with httpx.Client(timeout=10.0, follow_redirects=False) as client:
            resp = client.get(url, params=params)
            if resp.status_code != 200:
                raise RuntimeError(f"Open-Meteo returned HTTP {resp.status_code}")
            payload = resp.json()

        hourly_raw = payload.get("hourly", {})
        times = hourly_raw.get("time", [])
        temps = hourly_raw.get("temperature_2m", [])
        probs = hourly_raw.get("precipitation_probability", [])
        precips = hourly_raw.get("precipitation", [])
        winds = hourly_raw.get("wind_speed_10m", [])
        wind_dirs = hourly_raw.get("wind_direction_10m", [])

        if not times:
            raise ValueError("Open-Meteo returned empty hourly timeline")

        hourly_items = []
        for i in range(min(len(times), horizon_hours)):
            hourly_items.append(
                {
                    "relative_hour": i,
                    "timestamp": times[i],
                    "temperature_c": temps[i] if i < len(temps) else None,
                    "precipitation_probability": probs[i] if i < len(probs) else None,
                    "precipitation_mm": precips[i] if i < len(precips) else None,
                    "wind_speed_kmph": winds[i] if i < len(winds) else None,
                    "wind_direction_deg": wind_dirs[i] if i < len(wind_dirs) else None,
                }
            )

        disruptions = evaluate_weather_disruptions(hourly_items)
        expires_at = now + timedelta(minutes=settings.WEATHER_CACHE_TTL_MINUTES)

        obs = WeatherObservation(
            latitude=rounded_lat,
            longitude=rounded_lon,
            provider="Open-Meteo",
            source_status="live",
            fetched_at=now,
            expires_at=expires_at,
            forecast_data={"hourly": hourly_items},
            disruption_flags=disruptions,
        )
        db.add(obs)
        db.commit()

        return {
            "provider": "Open-Meteo",
            "source_status": "live",
            "latitude": rounded_lat,
            "longitude": rounded_lon,
            "fetched_at": now.isoformat(),
            "expires_at": expires_at.isoformat(),
            "hourly": hourly_items,
            "disruption_flags": disruptions,
            "disclaimer": (
                "Weather forecasts identify operational collection risks; "
                "weather alone does not predict crop residue burning."
            ),
        }

    except (httpx.RequestError, httpx.TimeoutException, RuntimeError, ValueError) as exc:
        logger.warning("Weather API unavailable: %s", exc)
        # Check if stale cache exists to expose alongside unavailable live status
        stale = db.scalars(
            select(WeatherObservation)
            .where(
                WeatherObservation.latitude == rounded_lat,
                WeatherObservation.longitude == rounded_lon,
            )
            .order_by(WeatherObservation.fetched_at.desc())
            .limit(1)
        ).first()

        return {
            "provider": "Open-Meteo",
            "source_status": "unavailable",
            "latitude": rounded_lat,
            "longitude": rounded_lon,
            "fetched_at": stale.fetched_at.isoformat() if stale else None,
            "expires_at": None,
            "hourly": stale.forecast_data.get("hourly", [])[:horizon_hours] if stale else [],
            "disruption_flags": {
                "has_disruption": False,
                "restricted_hours": [],
                "details": [],
                "weather_unknown": True,
            },
            "error": str(exc),
            "disclaimer": (
                "Live weather forecast is currently unavailable; unknown weather "
                "must not be treated as guaranteed favorable conditions."
            ),
        }
