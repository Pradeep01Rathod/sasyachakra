import logging
import math
from typing import Any

import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)

EARTH_RADIUS_KM = 6371.0088
RURAL_ROAD_TORTUOSITY_FACTOR = 1.25


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance in kilometers between two WGS84 points."""
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lon2 - lon1)

    a = (
        math.sin(d_phi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2.0) ** 2
    )
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))
    return EARTH_RADIUS_KM * c


def estimate_travel_hours(distance_km: float, speed_kmph: float) -> float:
    if speed_kmph <= 0:
        raise ValueError("Travel speed must be positive")
    return round(distance_km / speed_kmph, 4)


def compute_route_matrix(
    origins: list[dict[str, Any]],
    destinations: list[dict[str, Any]],
    speed_kmph: float = 35.0,
    use_osrm: bool = True,
) -> dict[str, Any]:
    """Compute origin-destination distance and travel time matrix.

    Tries OSRM batched table endpoint when use_osrm=True; falls back to
    Haversine with a clearly labeled 1.25x rural road factor on any failure.
    """
    if not origins or not destinations:
        raise ValueError("Both origins and destinations must be non-empty")

    if use_osrm:
        osrm_result = _try_osrm_table(origins, destinations, speed_kmph)
        if osrm_result is not None:
            return osrm_result

    matrix: list[list[dict[str, Any]]] = []
    for orig in origins:
        row: list[dict[str, Any]] = []
        for dest in destinations:
            straight_km = haversine_km(
                orig["latitude"],
                orig["longitude"],
                dest["latitude"],
                dest["longitude"],
            )
            approx_road_km = round(straight_km * RURAL_ROAD_TORTUOSITY_FACTOR, 3)
            duration_hours = estimate_travel_hours(approx_road_km, speed_kmph)
            row.append(
                {
                    "origin_id": orig["id"],
                    "destination_id": dest["id"],
                    "straight_line_km": round(straight_km, 3),
                    "distance_km": approx_road_km,
                    "duration_hours": duration_hours,
                    "distance_source": "haversine_road_factor",
                }
            )
        matrix.append(row)

    return {
        "provider": "Sasyachakra Approximate Geospatial Fallback",
        "distance_source": "haversine_road_factor",
        "road_factor": RURAL_ROAD_TORTUOSITY_FACTOR,
        "assumed_speed_kmph": speed_kmph,
        "fallback_used": use_osrm,
        "limitations": (
            "Approximate road distances estimated as 1.25x straight-line "
            "Haversine distance; actual village road geometry and traffic "
            "may differ."
        ),
        "matrix": matrix,
    }


def _try_osrm_table(
    origins: list[dict[str, Any]],
    destinations: list[dict[str, Any]],
    speed_kmph: float,
) -> dict[str, Any] | None:
    all_nodes = origins + destinations
    coords = ";".join(f"{n['longitude']},{n['latitude']}" for n in all_nodes)
    src_indices = ";".join(str(i) for i in range(len(origins)))
    dst_indices = ";".join(str(len(origins) + j) for j in range(len(destinations)))
    url = (
        f"{settings.OSRM_BASE_URL}/table/v1/driving/{coords}"
        f"?sources={src_indices}&destinations={dst_indices}"
        "&annotations=duration,distance"
    )
    try:
        with httpx.Client(timeout=8.0, follow_redirects=False) as client:
            resp = client.get(url)
            if resp.status_code != 200:
                logger.warning("OSRM returned HTTP %s", resp.status_code)
                return None
            payload = resp.json()
            if payload.get("code") != "Ok":
                logger.warning("OSRM error code: %s", payload.get("code"))
                return None
            distances = payload.get("distances")
            durations = payload.get("durations")
            if not distances or not durations:
                return None

            matrix: list[list[dict[str, Any]]] = []
            for i, orig in enumerate(origins):
                row: list[dict[str, Any]] = []
                for j, dest in enumerate(destinations):
                    d_m = distances[i][j]
                    t_s = durations[i][j]
                    if d_m is None or t_s is None:
                        straight_km = haversine_km(
                            orig["latitude"],
                            orig["longitude"],
                            dest["latitude"],
                            dest["longitude"],
                        )
                        dist_km = round(straight_km * RURAL_ROAD_TORTUOSITY_FACTOR, 3)
                        dur_h = estimate_travel_hours(dist_km, speed_kmph)
                        src_label = "haversine_road_factor"
                    else:
                        dist_km = round(float(d_m) / 1000.0, 3)
                        # Respect vehicle speed cap when machinery moves slower than cars
                        osrm_hours = float(t_s) / 3600.0
                        speed_hours = dist_km / speed_kmph if speed_kmph > 0 else osrm_hours
                        dur_h = round(max(osrm_hours, speed_hours), 4)
                        src_label = "osrm_driving_matrix"

                    row.append(
                        {
                            "origin_id": orig["id"],
                            "destination_id": dest["id"],
                            "straight_line_km": round(
                                haversine_km(
                                    orig["latitude"],
                                    orig["longitude"],
                                    dest["latitude"],
                                    dest["longitude"],
                                ),
                                3,
                            ),
                            "distance_km": dist_km,
                            "duration_hours": dur_h,
                            "distance_source": src_label,
                        }
                    )
                matrix.append(row)

            return {
                "provider": "OSRM Driving Router",
                "distance_source": "osrm_driving_matrix",
                "road_factor": None,
                "assumed_speed_kmph": speed_kmph,
                "fallback_used": False,
                "limitations": (
                    "Road distances from OpenStreetMap via OSRM; duration takes "
                    "the conservative maximum of OSRM car time and vehicle speed."
                ),
                "matrix": matrix,
            }
    except (httpx.RequestError, httpx.TimeoutException, ValueError, KeyError, IndexError) as exc:
        logger.warning("OSRM routing unavailable, using Haversine fallback: %s", exc)
        return None
