
from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
    Response,
    status
)

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.farmer import Farmer
from app.models.field import FarmField

from app.schemas.farmer import (
    FarmerCreate,
    FarmerUpdate,
    FarmerResponse
)


router = APIRouter(
    prefix="/farmers",
    tags=["Farmers"]
)


# 1. Register a new farmer
@router.post(
    "",
    response_model=FarmerResponse,
    status_code=status.HTTP_201_CREATED
)
def create_farmer(
    data: FarmerCreate,
    db: Session = Depends(get_db)
):

    farmer = Farmer(**data.model_dump())

    db.add(farmer)
    db.commit()
    db.refresh(farmer)

    return farmer


# 2. Retrieve all farmers
@router.get("", response_model=list[FarmerResponse])
def get_farmers(
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db)
):

    statement = (
        select(Farmer)
        .order_by(Farmer.created_at.desc(), Farmer.id)
        .offset(offset)
        .limit(limit)
    )

    return db.scalars(statement).all()


# 3. Retrieve a specific farmer
@router.get("/{farmer_id}", response_model=FarmerResponse)
def get_farmer(
    farmer_id: str,
    db: Session = Depends(get_db)
):

    farmer = db.get(Farmer, farmer_id)

    if farmer is None:
        raise HTTPException(
            status_code=404,
            detail="Farmer not found"
        )

    return farmer


# 4. Update farmer information
@router.put("/{farmer_id}", response_model=FarmerResponse)
def update_farmer(
    farmer_id: str,
    data: FarmerUpdate,
    db: Session = Depends(get_db)
):

    farmer = db.get(Farmer, farmer_id)

    if farmer is None:
        raise HTTPException(
            status_code=404,
            detail="Farmer not found"
        )

    for key, value in data.model_dump().items():
        setattr(farmer, key, value)

    db.commit()
    db.refresh(farmer)

    return farmer


# 5. Delete a farmer
@router.delete(
    "/{farmer_id}",
    status_code=status.HTTP_204_NO_CONTENT
)
def delete_farmer(
    farmer_id: str,
    db: Session = Depends(get_db)
):

    farmer = db.get(Farmer, farmer_id)

    if farmer is None:
        raise HTTPException(
            status_code=404,
            detail="Farmer not found"
        )

    existing_field = db.scalar(
        select(FarmField.id)
        .where(FarmField.farmer_id == farmer_id)
        .limit(1)
    )

    if existing_field is not None:
        raise HTTPException(
            status_code=409,
            detail="Farmer has registered fields"
        )

    try:

        db.delete(farmer)
        db.commit()

    except IntegrityError:

        db.rollback()

        raise HTTPException(
            status_code=409,
            detail="Farmer has dependent records"
        )

    return Response(
        status_code=status.HTTP_204_NO_CONTENT
    )
