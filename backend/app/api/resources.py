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
from app.models.operations import CollectionPlan, ResourceReservation
from app.models.resource import Resource
from app.schemas.resource import ResourceCreate, ResourceResponse, ResourceUpdate

router = APIRouter(prefix="/resources", tags=["Machinery Resources"])


class ResourceStatusBody(BaseModel):
    status: Literal["available", "unavailable", "maintenance"]
    auto_rescue: bool = True
    disruption_hour: float = 0.0
    reason: str = ""


class ResourceStatusResponse(ResourceResponse):
    active_plan_affected: bool = False
    rescue_revision_id: str | None = None
    rescue_status: str | None = None


@router.post("", response_model=ResourceResponse, status_code=status.HTTP_201_CREATED)
def create_resource(data: ResourceCreate, db: Session = Depends(get_db)):
    resource = Resource(**data.model_dump())
    try:
        db.add(resource)
        db.commit()
        db.refresh(resource)
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Resource could not be registered",
        ) from None
    return resource


@router.get("", response_model=list[ResourceResponse])
def get_resources(
    resource_type: Literal["baler", "truck"] | None = None,
    resource_status: Literal["available", "unavailable", "maintenance"] | None = None,
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
):
    statement = select(Resource)
    if resource_type is not None:
        statement = statement.where(Resource.resource_type == resource_type)
    if resource_status is not None:
        statement = statement.where(Resource.status == resource_status)

    statement = (
        statement.order_by(Resource.name, Resource.id)
        .offset(offset)
        .limit(limit)
    )
    return db.scalars(statement).all()


@router.get("/{resource_id}", response_model=ResourceResponse)
def get_resource(resource_id: str, db: Session = Depends(get_db)):
    resource = db.get(Resource, resource_id)
    if resource is None:
        raise HTTPException(status_code=404, detail="Resource not found")
    return resource


@router.put("/{resource_id}", response_model=ResourceResponse)
def update_resource(
    resource_id: str,
    data: ResourceUpdate,
    db: Session = Depends(get_db),
):
    resource = db.get(Resource, resource_id)
    if resource is None:
        raise HTTPException(status_code=404, detail="Resource not found")
    if resource.resource_type != data.resource_type:
        raise HTTPException(
            status_code=409,
            detail="Resource type cannot be changed",
        )

    for key, value in data.model_dump().items():
        setattr(resource, key, value)

    try:
        db.commit()
        db.refresh(resource)
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Resource could not be updated",
        ) from None
    return resource


@router.patch("/{resource_id}/status", response_model=ResourceStatusResponse)
def update_resource_status(
    resource_id: str,
    new_status: Literal["available", "unavailable", "maintenance"] | None = Query(
        default=None
    ),
    body: ResourceStatusBody | None = Body(default=None),
    auto_rescue: bool = Query(default=True),
    db: Session = Depends(get_db),
):
    target_status = body.status if body else new_status
    if target_status is None:
        raise HTTPException(
            status_code=422,
            detail="Provide new_status query param or JSON body with status",
        )

    resource = db.get(Resource, resource_id)
    if resource is None:
        raise HTTPException(status_code=404, detail="Resource not found")

    active_plan = db.scalars(
        select(CollectionPlan)
        .where(
            CollectionPlan.status == "active",
            CollectionPlan.is_simulation.is_(False),
        )
        .order_by(CollectionPlan.activated_at.desc())
        .limit(1)
    ).first()

    has_active_reservation = False
    if active_plan is not None and target_status in ("unavailable", "maintenance"):
        existing_res = db.scalar(
            select(ResourceReservation.id).where(
                ResourceReservation.plan_id == active_plan.id,
                ResourceReservation.resource_id == resource_id,
                ResourceReservation.reservation_status == "active",
            ).limit(1)
        )
        has_active_reservation = existing_res is not None

    use_auto_rescue = body.auto_rescue if body else auto_rescue
    if has_active_reservation and use_auto_rescue and active_plan is not None:
        ev_type = (
            "resource_maintenance"
            if target_status == "maintenance"
            else (
                "baler_breakdown"
                if resource.resource_type == "baler"
                else "truck_breakdown"
            )
        )
        rescue = trigger_rescue(
            db=db,
            event_type=ev_type,
            target_entity_type="resource",
            target_entity_id=resource_id,
            plan_id=active_plan.id,
            disruption_hour=body.disruption_hour if body else 0.0,
            reason=(
                body.reason
                if body and body.reason
                else f"{resource.name} marked {target_status}"
            ),
            is_simulation=False,
            auto_activate_revised=True,
        )
        db.refresh(resource)
        return ResourceStatusResponse(
            **ResourceResponse.model_validate(resource, from_attributes=True).model_dump(),
            active_plan_affected=True,
            rescue_revision_id=rescue["id"],
            rescue_status=rescue["status"],
        )

    resource.status = target_status
    db.commit()
    db.refresh(resource)
    return ResourceStatusResponse(
        **ResourceResponse.model_validate(resource, from_attributes=True).model_dump(),
        active_plan_affected=has_active_reservation,
        rescue_revision_id=None,
        rescue_status="pending_manual_rescue" if has_active_reservation else None,
    )


@router.delete("/{resource_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_resource(resource_id: str, db: Session = Depends(get_db)):
    resource = db.get(Resource, resource_id)
    if resource is None:
        raise HTTPException(status_code=404, detail="Resource not found")

    try:
        db.delete(resource)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Resource has dependent records",
        ) from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)
