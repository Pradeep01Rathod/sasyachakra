from typing import Literal

from fastapi import (
    APIRouter,
    Body,
    Depends,
    HTTPException,
    Query,
    Response,
    status,
)
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.engine.rescue_engine import trigger_rescue
from app.models.buyer import Buyer
from app.models.operations import CollectionPlan, CollectionTask
from app.schemas.buyer import BuyerCreate, BuyerResponse, BuyerUpdate

router = APIRouter(prefix="/buyers", tags=["Biomass Buyers"])


class BuyerStatusBody(BaseModel):
    status: Literal["active", "inactive"]
    auto_rescue: bool = True
    disruption_hour: float = 0.0
    reason: str = ""


class BuyerStatusResponse(BuyerResponse):
    active_plan_affected: bool = False
    rescue_revision_id: str | None = None
    rescue_status: str | None = None


@router.post("", response_model=BuyerResponse, status_code=status.HTTP_201_CREATED)
def create_buyer(data: BuyerCreate, db: Session = Depends(get_db)):
    buyer = Buyer(**data.model_dump())
    try:
        db.add(buyer)
        db.commit()
        db.refresh(buyer)
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Buyer could not be registered",
        ) from None
    return buyer


@router.get("", response_model=list[BuyerResponse])
def get_buyers(
    buyer_status: Literal["active", "inactive"] | None = None,
    buyer_type: str | None = None,
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
):
    statement = select(Buyer)
    if buyer_status is not None:
        statement = statement.where(Buyer.status == buyer_status)
    if buyer_type is not None:
        statement = statement.where(Buyer.buyer_type == buyer_type)

    statement = (
        statement.order_by(Buyer.name, Buyer.id).offset(offset).limit(limit)
    )
    return db.scalars(statement).all()


@router.get("/{buyer_id}", response_model=BuyerResponse)
def get_buyer(buyer_id: str, db: Session = Depends(get_db)):
    buyer = db.get(Buyer, buyer_id)
    if buyer is None:
        raise HTTPException(status_code=404, detail="Buyer not found")
    return buyer


@router.put("/{buyer_id}", response_model=BuyerResponse)
def update_buyer(
    buyer_id: str,
    data: BuyerUpdate,
    db: Session = Depends(get_db),
):
    buyer = db.get(Buyer, buyer_id)
    if buyer is None:
        raise HTTPException(status_code=404, detail="Buyer not found")

    for key, value in data.model_dump().items():
        setattr(buyer, key, value)

    try:
        db.commit()
        db.refresh(buyer)
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Buyer could not be updated",
        ) from None
    return buyer


@router.patch("/{buyer_id}/status", response_model=BuyerStatusResponse)
def update_buyer_status(
    buyer_id: str,
    new_status: Literal["active", "inactive"] | None = Query(default=None),
    body: BuyerStatusBody | None = Body(default=None),
    auto_rescue: bool = Query(default=True),
    db: Session = Depends(get_db),
):
    target_status = body.status if body else new_status
    if target_status is None:
        raise HTTPException(
            status_code=422,
            detail="Provide new_status query param or JSON body with status",
        )

    buyer = db.get(Buyer, buyer_id)
    if buyer is None:
        raise HTTPException(status_code=404, detail="Buyer not found")

    active_plan = db.scalars(
        select(CollectionPlan)
        .where(
            CollectionPlan.status == "active",
            CollectionPlan.is_simulation.is_(False),
        )
        .order_by(CollectionPlan.activated_at.desc())
        .limit(1)
    ).first()

    has_active_task = False
    if active_plan is not None and target_status == "inactive":
        existing_task = db.scalar(
            select(CollectionTask.id).where(
                CollectionTask.plan_id == active_plan.id,
                CollectionTask.buyer_id == buyer_id,
            ).limit(1)
        )
        has_active_task = existing_task is not None

    use_auto_rescue = body.auto_rescue if body else auto_rescue
    if has_active_task and use_auto_rescue and active_plan is not None:
        rescue = trigger_rescue(
            db=db,
            event_type="buyer_cancellation",
            target_entity_type="buyer",
            target_entity_id=buyer_id,
            plan_id=active_plan.id,
            disruption_hour=body.disruption_hour if body else 0.0,
            reason=(
                body.reason
                if body and body.reason
                else f"Buyer {buyer.name} marked inactive"
            ),
            is_simulation=False,
            auto_activate_revised=True,
        )
        db.refresh(buyer)
        return BuyerStatusResponse(
            **BuyerResponse.model_validate(buyer, from_attributes=True).model_dump(),
            active_plan_affected=True,
            rescue_revision_id=rescue["id"],
            rescue_status=rescue["status"],
        )

    buyer.status = target_status
    db.commit()
    db.refresh(buyer)
    return BuyerStatusResponse(
        **BuyerResponse.model_validate(buyer, from_attributes=True).model_dump(),
        active_plan_affected=has_active_task,
        rescue_revision_id=None,
        rescue_status="pending_manual_rescue" if has_active_task else None,
    )


@router.delete("/{buyer_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_buyer(buyer_id: str, db: Session = Depends(get_db)):
    buyer = db.get(Buyer, buyer_id)
    if buyer is None:
        raise HTTPException(status_code=404, detail="Buyer not found")

    try:
        db.delete(buyer)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Buyer has dependent records",
        ) from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)
