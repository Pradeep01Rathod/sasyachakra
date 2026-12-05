from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
    Response,
    status,
)
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.farmer import Farmer
from app.models.field import FarmField
from app.schemas.farmer import FarmerCreate, FarmerResponse, FarmerUpdate
from app.schemas.field import FieldResponse

router = APIRouter(prefix="/farmers", tags=["Farmers"])


@router.post("", response_model=FarmerResponse, status_code=status.HTTP_201_CREATED)
def create_farmer(data: FarmerCreate, db: Session = Depends(get_db)):
    farmer = Farmer(**data.model_dump())
    try:
        db.add(farmer)
        db.commit()
        db.refresh(farmer)
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Farmer could not be registered",
        ) from None
    return farmer


@router.get("", response_model=list[FarmerResponse])
def get_farmers(
    search: str | None = Query(default=None, max_length=100),
    district: str | None = Query(default=None, max_length=100),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
):
    statement = select(Farmer)
    if search:
        term = f"%{search.strip()}%"
        statement = statement.where(
            or_(
                Farmer.name.ilike(term),
                Farmer.village.ilike(term),
                Farmer.district.ilike(term),
                Farmer.state.ilike(term),
            )
        )
    if district:
        statement = statement.where(Farmer.district.ilike(district.strip()))

    statement = (
        statement.order_by(Farmer.created_at.desc(), Farmer.id)
        .offset(offset)
        .limit(limit)
    )
    return db.scalars(statement).all()


@router.get("/{farmer_id}", response_model=FarmerResponse)
def get_farmer(farmer_id: str, db: Session = Depends(get_db)):
    farmer = db.get(Farmer, farmer_id)
    if farmer is None:
        raise HTTPException(status_code=404, detail="Farmer not found")
    return farmer


@router.get("/{farmer_id}/fields", response_model=list[FieldResponse])
def get_farmer_fields(farmer_id: str, db: Session = Depends(get_db)):
    farmer = db.get(Farmer, farmer_id)
    if farmer is None:
        raise HTTPException(status_code=404, detail="Farmer not found")
    stmt = (
        select(FarmField)
        .where(FarmField.farmer_id == farmer_id)
        .order_by(FarmField.deadline_hour, FarmField.id)
    )
    return db.scalars(stmt).all()


@router.put("/{farmer_id}", response_model=FarmerResponse)
def update_farmer(
    farmer_id: str,
    data: FarmerUpdate,
    db: Session = Depends(get_db),
):
    farmer = db.get(Farmer, farmer_id)
    if farmer is None:
        raise HTTPException(status_code=404, detail="Farmer not found")

    for key, value in data.model_dump().items():
        setattr(farmer, key, value)

    try:
        db.commit()
        db.refresh(farmer)
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Farmer could not be updated",
        ) from None
    return farmer


@router.delete("/{farmer_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_farmer(farmer_id: str, db: Session = Depends(get_db)):
    farmer = db.get(Farmer, farmer_id)
    if farmer is None:
        raise HTTPException(status_code=404, detail="Farmer not found")

    existing_field = db.scalar(
        select(FarmField.id).where(FarmField.farmer_id == farmer_id).limit(1)
    )
    if existing_field is not None:
        raise HTTPException(
            status_code=409,
            detail="Farmer has registered fields and cannot be deleted",
        )

    try:
        db.delete(farmer)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Farmer has dependent records",
        ) from None

    return Response(status_code=status.HTTP_204_NO_CONTENT)
