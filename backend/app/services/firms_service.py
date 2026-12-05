import csv
import io
import math
from datetime import datetime, timezone
from urllib.parse import quote

import httpx

from app.core.config import settings

FIRMS_BASE_URL = "https://firms.modaps.eosdis.nasa.gov/api/area/csv"

SUPPORTED_SOURCES = (
    "VIIRS_NOAA20_NRT",
    "VIIRS_NOAA21_NRT",
)

DEFAULT_BBOX = (75.5, 29.9, 76.2, 30.7)


class FIRMSServiceError(RuntimeError):
    pass


def parse_firms_csv(csv_text: str, source: str) -> list[dict]:
    reader = csv.DictReader(io.StringIO(csv_text.lstrip("\ufeff")))

    required_columns = {
        "latitude",
        "longitude",
        "acq_date",
        "acq_time",
        "confidence",
        "satellite",
        "frp",
    }

    if not required_columns.issubset(set(reader.fieldnames or [])):
        raise FIRMSServiceError(
            "NASA returned an invalid CSV response. "
            "Check MAP_KEY and API availability."
        )

    confidence_labels = {
        "l": "low",
        "n": "nominal",
        "h": "high",
    }

    hotspots = []
    for row in reader:
        try:
            latitude = float(row["latitude"])
            longitude = float(row["longitude"])
            if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
                raise ValueError("Invalid coordinates")

            acquisition_time = str(row["acq_time"]).strip().zfill(4)
            detected_at = datetime.strptime(
                f"{row['acq_date']} {acquisition_time}",
                "%Y-%m-%d %H%M",
            ).replace(tzinfo=timezone.utc)

            confidence_code = row["confidence"].strip().lower()
            confidence = confidence_labels.get(confidence_code, "unknown")

            raw_frp = (row["frp"] or "").strip()
            frp = float(raw_frp) if raw_frp else None
            if frp is not None and not math.isfinite(frp):
                frp = None

            hotspots.append(
                {
                    "latitude": latitude,
                    "longitude": longitude,
                    "detected_at": detected_at.isoformat(),
                    "satellite": row["satellite"],
                    "instrument": row.get("instrument") or "VIIRS",
                    "confidence": confidence,
                    "confidence_code": confidence_code,
                    "frp_mw": frp,
                    "daynight": row.get("daynight"),
                    "source": source,
                    "data_provider": "NASA FIRMS",
                }
            )
        except (ValueError, TypeError, AttributeError, KeyError):
            raise FIRMSServiceError(
                "NASA response contains an invalid detection record"
            ) from None

    return hotspots


def fetch_hotspots(
    bbox: tuple[float, float, float, float] = DEFAULT_BBOX,
    days: int = 3,
    source: str = "VIIRS_NOAA20_NRT",
    confidence_filter: str | None = None,
) -> dict:
    if not settings.NASA_API_KEY.strip():
        raise FIRMSServiceError("NASA FIRMS MAP_KEY is missing")

    if source not in SUPPORTED_SOURCES:
        raise ValueError("Unsupported satellite source")

    if not isinstance(days, int) or not 1 <= days <= 5:
        raise ValueError("Days must be between 1 and 5")

    west, south, east, north = bbox
    if not (-180 <= west < east <= 180 and -90 <= south < north <= 90):
        raise ValueError("Invalid bounding box")

    area = ",".join(str(value) for value in bbox)
    api_key = quote(settings.NASA_API_KEY.strip(), safe="")
    url = f"{FIRMS_BASE_URL}/{api_key}/{source}/{area}/{days}"

    try:
        with httpx.Client(timeout=45.0, follow_redirects=False) as client:
            response = client.get(url)
            if response.status_code == 429:
                raise FIRMSServiceError("NASA FIRMS rate limit exceeded (HTTP 429)")
            if response.status_code != 200:
                raise FIRMSServiceError(
                    f"NASA FIRMS returned HTTP {response.status_code}"
                )
    except httpx.TimeoutException:
        raise FIRMSServiceError("NASA FIRMS request timed out") from None
    except httpx.RequestError:
        raise FIRMSServiceError("Could not connect to NASA FIRMS") from None

    hotspots = parse_firms_csv(response.text, source)
    if confidence_filter:
        cf = confidence_filter.strip().lower()
        hotspots = [h for h in hotspots if h["confidence"] == cf]

    hotspots.sort(key=lambda item: item["detected_at"], reverse=True)

    return {
        "provider": "NASA FIRMS",
        "source": source,
        "data_type": "observed_thermal_anomalies",
        "bounding_box": list(bbox),
        "day_range": days,
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "total_hotspots": len(hotspots),
        "hotspots": hotspots,
        "disclaimer": (
            "Thermal anomalies are satellite observations, not proof of field-level "
            "burning or AI predictions of future crop burning."
        ),
    }
