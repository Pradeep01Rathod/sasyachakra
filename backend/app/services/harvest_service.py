from datetime import datetime, timezone
from typing import Any

from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.field import FarmField
from app.models.intelligence import HarvestEstimate

# Documented Indian crop residue parameters (ICAR / MNRE reference ranges)
CROP_RESIDUE_PARAMETERS: dict[str, dict[str, Any]] = {
    "paddy": {
        "yield_kg_per_ha": 5500.0,
        "residue_to_product_ratio": 1.35,
        "recoverable_fraction": 0.70,
        "source": "ICAR / MNRE biomass assessment baseline (paddy straw)",
    },
    "wheat": {
        "yield_kg_per_ha": 4800.0,
        "residue_to_product_ratio": 1.25,
        "recoverable_fraction": 0.55,
        "source": "ICAR / MNRE biomass assessment baseline (wheat straw)",
    },
    "maize": {
        "yield_kg_per_ha": 4200.0,
        "residue_to_product_ratio": 1.50,
        "recoverable_fraction": 0.55,
        "source": "ICAR / MNRE biomass assessment baseline (maize stover)",
    },
    "sugarcane": {
        "yield_kg_per_ha": 75000.0,
        "residue_to_product_ratio": 0.25,
        "recoverable_fraction": 0.65,
        "source": "ICAR / MNRE biomass assessment baseline (sugarcane trash)",
    },
}

DEFAULT_CROP_PARAM = {
    "yield_kg_per_ha": 4000.0,
    "residue_to_product_ratio": 1.20,
    "recoverable_fraction": 0.60,
    "source": "Conservative generic crop residue baseline",
}

MAX_USABLE_CLOUD_COVER_PCT = 20.0
HARVEST_NDVI_DROP_THRESHOLD = -0.20


def sentinel2_credentials_configured() -> bool:
    return bool(
        settings.SENTINEL_CLIENT_ID.strip()
        and settings.SENTINEL_CLIENT_SECRET.strip()
    )


def estimate_field_harvest(
    db: Session,
    field: FarmField,
    source_type: str = "manual_confirmed",
    confirmed_residue_kg: int | None = None,
    ndvi_pre_harvest: float | None = None,
    ndvi_post_harvest: float | None = None,
    cloud_cover_pct: float | None = None,
    residue_to_product_ratio: float | None = None,
    recoverable_fraction: float | None = None,
    yield_kg_per_hectare: float | None = None,
    update_field_record: bool = True,
) -> dict[str, Any]:
    """Estimate or confirm field harvest residue without fabricating Sentinel-2 data."""
    crop = field.crop_type.strip().lower()
    defaults = CROP_RESIDUE_PARAMETERS.get(crop, DEFAULT_CROP_PARAM)

    yield_ha = yield_kg_per_hectare or defaults["yield_kg_per_ha"]
    rpr = residue_to_product_ratio or defaults["residue_to_product_ratio"]
    rec_frac = recoverable_fraction or defaults["recoverable_fraction"]

    baseline_estimated_kg = max(
        1,
        int(round(field.area_hectares * yield_ha * rpr * rec_frac)),
    )

    ndvi_delta = None
    ndvi_mean = None
    candidate_harvest_detected = False
    confidence = "preliminary"
    verified = False
    provider_status = "manual_or_agronomic"

    if source_type == "sentinel2_l2a":
        if not sentinel2_credentials_configured():
            provider_status = "unverified_missing_credentials"
            if ndvi_pre_harvest is None or ndvi_post_harvest is None:
                raise ValueError(
                    "Sentinel-2 provider credentials are not configured; "
                    "cannot fetch live Sentinel-2 imagery without fabricating NDVI. "
                    "Use 'manual_confirmed' or 'synthetic_fixture' instead."
                )
        else:
            provider_status = "credentials_configured_input_validated"

    if ndvi_pre_harvest is not None and ndvi_post_harvest is not None:
        if cloud_cover_pct is not None and cloud_cover_pct > MAX_USABLE_CLOUD_COVER_PCT:
            confidence = "low_cloud_contaminated"
        else:
            ndvi_delta = round(ndvi_post_harvest - ndvi_pre_harvest, 4)
            ndvi_mean = round((ndvi_pre_harvest + ndvi_post_harvest) / 2.0, 4)
            candidate_harvest_detected = ndvi_delta <= HARVEST_NDVI_DROP_THRESHOLD
            confidence = "candidate_harvest" if candidate_harvest_detected else "no_harvest_signal"

    if source_type == "manual_confirmed":
        final_confirmed = confirmed_residue_kg or field.residue_kg
        confidence = "farmer_confirmed"
        verified = True
        provider_status = "farmer_confirmed"
        effective_estimate = final_confirmed
    elif source_type == "synthetic_fixture":
        final_confirmed = None
        provider_status = "synthetic_test_fixture"
        effective_estimate = baseline_estimated_kg
    else:
        final_confirmed = confirmed_residue_kg
        effective_estimate = baseline_estimated_kg

    assumptions = {
        "crop_type": crop,
        "area_hectares": field.area_hectares,
        "yield_kg_per_hectare": yield_ha,
        "residue_to_product_ratio": rpr,
        "recoverable_fraction": rec_frac,
        "parameter_source": defaults["source"],
        "ndvi_pre_harvest": ndvi_pre_harvest,
        "ndvi_post_harvest": ndvi_post_harvest,
        "candidate_harvest_detected": candidate_harvest_detected,
        "provider_status": provider_status,
        "sentinel2_live_verified": False,
    }

    record = HarvestEstimate(
        field_id=field.id,
        source_type=source_type,
        crop_type=crop,
        area_hectares=field.area_hectares,
        ndvi_mean=ndvi_mean,
        ndvi_delta=ndvi_delta,
        cloud_cover_pct=cloud_cover_pct,
        acquisition_timestamp=datetime.now(timezone.utc) if ndvi_mean is not None else None,
        estimated_residue_kg=effective_estimate,
        confirmed_residue_kg=final_confirmed,
        confidence=confidence,
        assumptions=assumptions,
        verified=verified,
    )
    db.add(record)

    if update_field_record and source_type == "manual_confirmed" and final_confirmed is not None:
        field.residue_source = "farmer_confirmed"
        field.confirmed_residue_kg = final_confirmed
        field.residue_kg = final_confirmed
        if field.status == "pending":
            field.remaining_residue_kg = final_confirmed

    db.commit()
    db.refresh(record)

    return {
        "estimate": record,
        "sentinel2_live_status": (
            "configured" if sentinel2_credentials_configured() else "unverified_missing_credentials"
        ),
        "distinction": (
            "Confirmed by farmer"
            if verified
            else "Preliminary agronomic / fixture estimate — awaiting farmer confirmation"
        ),
    }
