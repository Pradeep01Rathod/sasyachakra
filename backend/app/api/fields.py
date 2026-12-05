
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

from app.schemas.field import (
    FieldCreate,
    FieldUpdate,
    FieldResponse
)


router = APIRouter(
    prefix="/fields",
    tags=["Agricultural Fields"]
)


# 1. Register a new agricultural field
@router.post(
    "",
    response_model=FieldResponse,
    status_code=status.HTTP_201_CREATED
)
def create_field(
    data: FieldCreate,
    db: Session = Depends(get_db)
):

    farmer = db.get(Farmer, data.farmer_id)

    if farmer is None:
        raise HTTPException(
            status_code=404,
            detail="Farmer not found"
        )

    field = FarmField(
        **data.model_dump(),
        status="pending"
    )

    try:

        db.add(field)
        db.commit()
        db.refresh(field)

    except IntegrityError:

        db.rollback()

        raise HTTPException(
            status_code=409,
            detail="Field could not be registered"
        )

    return field


# 2. Retrieve all agricultural fields
@router.get("", response_model=list[FieldResponse])
def get_fields(
    farmer_id: str | None = None,
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db)
):

    statement = select(FarmField)

    if farmer_id is not None:

        statement = statement.where(
            FarmField.farmer_id == farmer_id
        )

    statement = (
        statement
        .order_by(FarmField.deadline_hour, FarmField.id)
        .offset(offset)
        .limit(limit)
    )

    return db.scalars(statement).all()


# 3. Retrieve a specific agricultural field
@router.get("/{field_id}", response_model=FieldResponse)
def get_field(
    field_id: str,
    db: Session = Depends(get_db)
):

    field = db.get(FarmField, field_id)

    if field is None:

        raise HTTPException(
            status_code=404,
            detail="Field not found"
        )

    return field


# 4. Update agricultural field information
@router.put("/{field_id}", response_model=FieldResponse)
def update_field(
    field_id: str,
    data: FieldUpdate,
    db: Session = Depends(get_db)
):

    field = db.get(FarmField, field_id)

    if field is None:

        raise HTTPException(
            status_code=404,
            detail="Field not found"
        )

    if field.status != "pending":

        raise HTTPException(
            status_code=409,
            detail="Only pending fields can be updated"
        )

    farmer = db.get(Farmer, data.farmer_id)

    if farmer is None:

        raise HTTPException(
            status_code=404,
            detail="Farmer not found"
        )

    for key, value in data.model_dump().items():
        setattr(field, key, value)

    try:

        db.commit()
        db.refresh(field)

    except IntegrityError:

        db.rollback()

        raise HTTPException(
            status_code=409,
            detail="Field could not be updated"
        )

    return field


# 5. Delete an agricultural field
@router.delete(
    "/{field_id}",
    status_code=status.HTTP_204_NO_CONTENT
)
def delete_field(
    field_id: str,
    db: Session = Depends(get_db)
):

    field = db.get(FarmField, field_id)

    if field is None:

        raise HTTPException(
            status_code=404,
            detail="Field not found"
        )

    if field.status != "pending":

        raise HTTPException(
            status_code=409,
            detail="Only pending fields can be deleted"
        )

    try:

        db.delete(field)
        db.commit()

    except IntegrityError:

        db.rollback()

        raise HTTPException(
            status_code=409,
            detail="Field has dependent records"
        )

    return Response(
        status_code=status.HTTP_204_NO_CONTENT
    )
