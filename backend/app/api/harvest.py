from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.field import FarmField
from app.models.intelligence import HarvestEstimate
from app.schemas.intelligence import HarvestEstimateRequest
from app.services.harvest_service import (
    CROP_RESIDUE_PARAMETERS,
    estimate_field_harvest,
    sentinel2_credentials_configured,
)

router = APIRouter(prefix="/harvest", tags=["Harvest & Residue Estimation"])


@router.post("/estimate")
def create_harvest_estimate(
    payload: HarvestEstimateRequest,
    db: Session = Depends(get_db),
):
    field = db.get(FarmField, payload.field_id)
    if field is None:
        raise HTTPException(status_code=404, detail="Field not found")

    try:
        result = estimate_field_harvest(
            db=db,
            field=field,
            source_type=payload.source_type,
            confirmed_residue_kg=payload.confirmed_residue_kg,
            ndvi_pre_harvest=payload.ndvi_pre_harvest,
            ndvi_post_harvest=payload.ndvi_post_harvest,
            cloud_cover_pct=payload.cloud_cover_pct,
            residue_to_product_ratio=payload.residue_to_product_ratio,
            recoverable_fraction=payload.recoverable_fraction,
            yield_kg_per_hectare=payload.yield_kg_per_hectare,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None

    est = result["estimate"]
    return {
        "estimate": {
            "id": est.id,
            "field_id": est.field_id,
            "source_type": est.source_type,
            "crop_type": est.crop_type,
            "area_hectares": est.area_hectares,
            "ndvi_mean": est.ndvi_mean,
            "ndvi_delta": est.ndvi_delta,
            "cloud_cover_pct": est.cloud_cover_pct,
            "acquisition_timestamp": est.acquisition_timestamp,
            "estimated_residue_kg": est.estimated_residue_kg,
            "confirmed_residue_kg": est.confirmed_residue_kg,
            "confidence": est.confidence,
            "assumptions": est.assumptions,
            "verified": est.verified,
            "created_at": est.created_at,
        },
        "sentinel2_live_status": result["sentinel2_live_status"],
        "distinction": result["distinction"],
    }


@router.get("/estimates")
def list_harvest_estimates(
    field_id: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
):
    stmt = select(HarvestEstimate)
    if field_id:
        stmt = stmt.where(HarvestEstimate.field_id == field_id)
    rows = db.scalars(
        stmt.order_by(HarvestEstimate.created_at.desc()).limit(limit)
    ).all()
    return {
        "sentinel2_live_status": (
            "configured"
            if sentinel2_credentials_configured()
            else "unverified_missing_credentials"
        ),
        "crop_parameters": CROP_RESIDUE_PARAMETERS,
        "estimates": [
            {
                "id": r.id,
                "field_id": r.field_id,
                "source_type": r.source_type,
                "crop_type": r.crop_type,
                "area_hectares": r.area_hectares,
                "ndvi_mean": r.ndvi_mean,
                "ndvi_delta": r.ndvi_delta,
                "cloud_cover_pct": r.cloud_cover_pct,
                "estimated_residue_kg": r.estimated_residue_kg,
                "confirmed_residue_kg": r.confirmed_residue_kg,
                "confidence": r.confidence,
                "assumptions": r.assumptions,
                "verified": r.verified,
                "created_at": r.created_at,
            }
            for r in rows
        ],
    }
