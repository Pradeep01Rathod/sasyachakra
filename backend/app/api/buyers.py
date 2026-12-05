
from typing import Literal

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
from app.models.buyer import Buyer

from app.schemas.buyer import (
    BuyerCreate,
    BuyerUpdate,
    BuyerResponse
)


router = APIRouter(
    prefix="/buyers",
    tags=["Biomass Buyers"]
)


# 1. Register a biomass buyer
@router.post(
    "",
    response_model=BuyerResponse,
    status_code=status.HTTP_201_CREATED
)
def create_buyer(
    data: BuyerCreate,
    db: Session = Depends(get_db)
):

    buyer = Buyer(**data.model_dump())

    try:

        db.add(buyer)
        db.commit()
        db.refresh(buyer)

    except IntegrityError:

        db.rollback()

        raise HTTPException(
            status_code=409,
            detail="Buyer could not be registered"
        )

    return buyer


# 2. Retrieve biomass buyers
@router.get(
    "",
    response_model=list[BuyerResponse]
)
def get_buyers(
    buyer_status: Literal["active", "inactive"] | None = None,
    buyer_type: str | None = None,
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db)
):

    statement = select(Buyer)

    if buyer_status is not None:

        statement = statement.where(
            Buyer.status == buyer_status
        )

    if buyer_type is not None:

        statement = statement.where(
            Buyer.buyer_type == buyer_type
        )

    statement = (
        statement
        .order_by(Buyer.name, Buyer.id)
        .offset(offset)
        .limit(limit)
    )

    return db.scalars(statement).all()


# 3. Retrieve a specific buyer
@router.get(
    "/{buyer_id}",
    response_model=BuyerResponse
)
def get_buyer(
    buyer_id: str,
    db: Session = Depends(get_db)
):

    buyer = db.get(Buyer, buyer_id)

    if buyer is None:

        raise HTTPException(
            status_code=404,
            detail="Buyer not found"
        )

    return buyer


# 4. Update buyer details
@router.put(
    "/{buyer_id}",
    response_model=BuyerResponse
)
def update_buyer(
    buyer_id: str,
    data: BuyerUpdate,
    db: Session = Depends(get_db)
):

    buyer = db.get(Buyer, buyer_id)

    if buyer is None:

        raise HTTPException(
            status_code=404,
            detail="Buyer not found"
        )

    for key, value in data.model_dump().items():

        setattr(buyer, key, value)

    try:

        db.commit()
        db.refresh(buyer)

    except IntegrityError:

        db.rollback()

        raise HTTPException(
            status_code=409,
            detail="Buyer could not be updated"
        )

    return buyer


# 5. Update buyer availability
@router.patch(
    "/{buyer_id}/status",
    response_model=BuyerResponse
)
def update_buyer_status(
    buyer_id: str,
    new_status: Literal["active", "inactive"],
    db: Session = Depends(get_db)
):

    buyer = db.get(Buyer, buyer_id)

    if buyer is None:

        raise HTTPException(
            status_code=404,
            detail="Buyer not found"
        )

    buyer.status = new_status

    db.commit()
    db.refresh(buyer)

    return buyer


# 6. Delete a biomass buyer
@router.delete(
    "/{buyer_id}",
    status_code=status.HTTP_204_NO_CONTENT
)
def delete_buyer(
    buyer_id: str,
    db: Session = Depends(get_db)
):

    buyer = db.get(Buyer, buyer_id)

    if buyer is None:

        raise HTTPException(
            status_code=404,
            detail="Buyer not found"
        )

    try:

        db.delete(buyer)
        db.commit()

    except IntegrityError:

        db.rollback()

        raise HTTPException(
            status_code=409,
            detail="Buyer has dependent records"
        )

    return Response(
        status_code=status.HTTP_204_NO_CONTENT
    )
