import math
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.engine.constraints import (
    LOADING_HOURS,
    UNLOADING_HOURS,
    compute_distance_and_travel_time,
)
from app.engine.helpers import get_remaining_residue_kg
from app.models.buyer import Buyer
from app.models.field import FarmField
from app.models.hotspot import FireHotspot
from app.models.intelligence import WeatherObservation
from app.models.resource import Resource
from app.services.routing_service import haversine_km


def assess_fields_risk(db: Session) -> dict[str, Any]:
    """Compute explainable operational deadline risk for all registered fields."""
    fields = db.scalars(select(FarmField).order_by(FarmField.deadline_hour)).all()
    resources = db.scalars(select(Resource)).all()
    buyers = db.scalars(select(Buyer)).all()
    hotspots = db.scalars(select(FireHotspot)).all()
    latest_weather = db.scalars(
        select(WeatherObservation).order_by(WeatherObservation.fetched_at.desc()).limit(1)
    ).first()

    avail_balers = [
        r for r in resources if r.resource_type == "baler" and r.status == "available"
    ]
    avail_trucks = [
        r for r in resources if r.resource_type == "truck" and r.status == "available"
    ]
    active_buyers = [b for b in buyers if b.status == "active"]
    restricted_hours = set(
        latest_weather.disruption_flags.get("restricted_hours", [])
        if latest_weather and latest_weather.disruption_flags
        else []
    )

    assessments: list[dict[str, Any]] = []
    counts = {"low": 0, "moderate": 0, "high": 0, "critical": 0, "infeasible": 0}

    for f in fields:
        crop = f.crop_type.strip().lower()
        rem_kg = get_remaining_residue_kg(f)
        avail_window_h = float(f.deadline_hour - f.ready_hour)

        compat_buyers = [
            b
            for b in active_buyers
            if crop in [c.strip().lower() for c in (b.accepted_crops or [])]
        ]

        reasons: list[str] = []
        if f.status == "completed" or rem_kg <= 0:
            assessments.append(
                {
                    "field_id": f.id,
                    "field_name": f.name,
                    "crop_type": f.crop_type,
                    "residue_kg": f.residue_kg,
                    "remaining_residue_kg": 0,
                    "ready_hour": f.ready_hour,
                    "deadline_hour": f.deadline_hour,
                    "available_window_hours": avail_window_h,
                    "estimated_required_hours": 0.0,
                    "deadline_slack_hours": avail_window_h,
                    "risk_level": "low",
                    "risk_score": 0,
                    "compatible_buyers_count": len(compat_buyers),
                    "nearby_regional_hotspots_15km": 0,
                    "reasons": ["Field residue collection completed."],
                }
            )
            counts["low"] += 1
            continue

        if not compat_buyers:
            reasons.append(f"No active biomass buyer accepts '{crop}'.")
        if not avail_balers:
            reasons.append("No baler currently available.")
        if not avail_trucks:
            reasons.append("No truck currently available.")

        # Estimate minimum feasible operation time using fastest available equipment
        if avail_balers:
            best_baler_time = min(
                compute_distance_and_travel_time(
                    b.latitude, b.longitude, f.latitude, f.longitude, b.travel_speed_kmph
                )[1]
                + (rem_kg / float(b.processing_kg_per_hour))
                for b in avail_balers
            )
        else:
            best_baler_time = float("inf")

        if avail_trucks and compat_buyers:
            min_trip_time = float("inf")
            for u in avail_trucks:
                trips_needed = math.ceil(rem_kg / float(u.load_capacity_kg))
                _, depot_h, _ = compute_distance_and_travel_time(
                    u.latitude, u.longitude, f.latitude, f.longitude, u.travel_speed_kmph
                )
                for k in compat_buyers:
                    _, fb_h, _ = compute_distance_and_travel_time(
                        f.latitude, f.longitude, k.latitude, k.longitude, u.travel_speed_kmph
                    )
                    # Total truck turnaround across trips
                    t_time = depot_h + trips_needed * (LOADING_HOURS + fb_h + UNLOADING_HOURS)
                    min_trip_time = min(min_trip_time, t_time)
        else:
            min_trip_time = float("inf")

        # Baling and loading can pipeline partially once first truckload is baled
        if math.isfinite(best_baler_time) and math.isfinite(min_trip_time):
            est_required_h = round(max(best_baler_time, min_trip_time * 0.65) + LOADING_HOURS, 2)
        else:
            est_required_h = None

        slack_h = (
            round(avail_window_h - est_required_h, 2)
            if est_required_h is not None
            else None
        )

        # Weather overlap check
        weather_overlap = [
            h for h in restricted_hours if f.ready_hour <= h < f.deadline_hour
        ]
        if weather_overlap:
            reasons.append(
                f"Weather disruption affects {len(weather_overlap)} hour(s) before deadline."
            )

        # Regional NASA FIRMS context (never used as accusation or burning prediction)
        nearby_hotspots = sum(
            1
            for hs in hotspots
            if haversine_km(f.latitude, f.longitude, hs.latitude, hs.longitude) <= 15.0
        )

        # Classification with explicit thresholds
        if not compat_buyers or not avail_balers or not avail_trucks:
            risk_level = "infeasible"
            risk_score = 100
        elif slack_h is not None and slack_h < 0:
            risk_level = "infeasible"
            risk_score = 98
            reasons.append(
                f"Negative deadline slack ({slack_h:.2f}h): minimum required time ({est_required_h:.2f}h) exceeds window ({avail_window_h:.2f}h)."
            )
        elif slack_h is not None and slack_h <= 3.0:
            risk_level = "critical"
            risk_score = 85
            reasons.append(
                f"Tight deadline slack ({slack_h:.2f}h <= 3.0h critical threshold)."
            )
        elif slack_h is not None and (slack_h <= 6.0 or len(weather_overlap) >= 2):
            risk_level = "high"
            risk_score = 65
            reasons.append(
                f"Elevated schedule pressure (slack {slack_h:.2f}h <= 6.0h)."
            )
        elif slack_h is not None and slack_h <= 12.0:
            risk_level = "moderate"
            risk_score = 40
            reasons.append(f"Moderate operational buffer ({slack_h:.2f}h slack).")
        else:
            risk_level = "low"
            risk_score = 15
            reasons.append(f"Healthy operational slack ({slack_h:.2f}h).")

        counts[risk_level] += 1
        assessments.append(
            {
                "field_id": f.id,
                "field_name": f.name,
                "crop_type": f.crop_type,
                "residue_kg": f.residue_kg,
                "remaining_residue_kg": rem_kg,
                "ready_hour": f.ready_hour,
                "deadline_hour": f.deadline_hour,
                "available_window_hours": avail_window_h,
                "estimated_required_hours": est_required_h,
                "deadline_slack_hours": slack_h,
                "risk_level": risk_level,
                "risk_score": risk_score,
                "compatible_buyers_count": len(compat_buyers),
                "weather_restricted_overlap_hours": len(weather_overlap),
                "nearby_regional_hotspots_15km": nearby_hotspots,
                "reasons": reasons,
            }
        )

    return {
        "total_fields": len(assessments),
        "risk_summary": counts,
        "thresholds": {
            "infeasible": "Missing compatible buyer/resource or negative deadline slack (< 0h)",
            "critical": "Deadline slack <= 3.0h",
            "high": "Deadline slack <= 6.0h or >= 2 weather-restricted hours",
            "moderate": "Deadline slack <= 12.0h",
            "low": "Deadline slack > 12.0h",
        },
        "disclaimer": (
            "Operational deadline risk reflects scheduling feasibility and time slack, "
            "not a probability of crop burning. Regional NASA FIRMS observations are "
            "contextual only."
        ),
        "fields": assessments,
    }
