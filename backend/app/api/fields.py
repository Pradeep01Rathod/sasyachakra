from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
    Response,
    status,
)
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.farmer import Farmer
from app.models.field import FarmField
from app.models.operations import CollectionTask
from app.schemas.field import FieldCreate, FieldResponse, FieldUpdate

router = APIRouter(prefix="/fields", tags=["Agricultural Fields"])


@router.post("", response_model=FieldResponse, status_code=status.HTTP_201_CREATED)
def create_field(data: FieldCreate, db: Session = Depends(get_db)):
    farmer = db.get(Farmer, data.farmer_id)
    if farmer is None:
        raise HTTPException(status_code=404, detail="Farmer not found")

    payload = data.model_dump()
    if payload.get("remaining_residue_kg") is None:
        payload["remaining_residue_kg"] = payload["residue_kg"]

    field = FarmField(**payload, status="pending")
    try:
        db.add(field)
        db.commit()
        db.refresh(field)
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Field could not be registered",
        ) from None
    return field


@router.get("", response_model=list[FieldResponse])
def get_fields(
    farmer_id: str | None = None,
    crop_type: str | None = None,
    field_status: str | None = None,
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
):
    statement = select(FarmField)
    if farmer_id is not None:
        statement = statement.where(FarmField.farmer_id == farmer_id)
    if crop_type is not None:
        statement = statement.where(
            FarmField.crop_type == crop_type.strip().lower()
        )
    if field_status is not None:
        statement = statement.where(FarmField.status == field_status.strip().lower())

    statement = (
        statement.order_by(FarmField.deadline_hour, FarmField.id)
        .offset(offset)
        .limit(limit)
    )
    return db.scalars(statement).all()


@router.get("/{field_id}", response_model=FieldResponse)
def get_field(field_id: str, db: Session = Depends(get_db)):
    field = db.get(FarmField, field_id)
    if field is None:
        raise HTTPException(status_code=404, detail="Field not found")
    return field


@router.put("/{field_id}", response_model=FieldResponse)
def update_field(
    field_id: str,
    data: FieldUpdate,
    db: Session = Depends(get_db),
):
    field = db.get(FarmField, field_id)
    if field is None:
        raise HTTPException(status_code=404, detail="Field not found")
    if field.status not in ("pending", "scheduled"):
        raise HTTPException(
            status_code=409,
            detail="Only pending or scheduled fields can be updated",
        )

    farmer = db.get(Farmer, data.farmer_id)
    if farmer is None:
        raise HTTPException(status_code=404, detail="Farmer not found")

    for key, value in data.model_dump().items():
        setattr(field, key, value)

    if field.remaining_residue_kg is None:
        field.remaining_residue_kg = field.residue_kg

    try:
        db.commit()
        db.refresh(field)
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Field could not be updated",
        ) from None
    return field


@router.delete("/{field_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_field(field_id: str, db: Session = Depends(get_db)):
    field = db.get(FarmField, field_id)
    if field is None:
        raise HTTPException(status_code=404, detail="Field not found")
    if field.status != "pending":
        raise HTTPException(
            status_code=409,
            detail="Only pending fields can be deleted",
        )

    has_tasks = db.scalar(
        select(CollectionTask.id).where(CollectionTask.field_id == field_id).limit(1)
    )
    if has_tasks is not None:
        raise HTTPException(
            status_code=409,
            detail="Field is referenced by a collection plan",
        )

    try:
        db.delete(field)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Field has dependent records",
        ) from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)
