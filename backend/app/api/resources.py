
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
from app.models.resource import Resource

from app.schemas.resource import (
    ResourceCreate,
    ResourceUpdate,
    ResourceResponse
)


router = APIRouter(
    prefix="/resources",
    tags=["Machinery Resources"]
)


# 1. Register a baler or truck
@router.post(
    "",
    response_model=ResourceResponse,
    status_code=status.HTTP_201_CREATED
)
def create_resource(
    data: ResourceCreate,
    db: Session = Depends(get_db)
):

    resource = Resource(**data.model_dump())

    try:

        db.add(resource)
        db.commit()
        db.refresh(resource)

    except IntegrityError:

        db.rollback()

        raise HTTPException(
            status_code=409,
            detail="Resource could not be registered"
        )

    return resource


# 2. Retrieve all machinery resources
@router.get(
    "",
    response_model=list[ResourceResponse]
)
def get_resources(
    resource_type: Literal["baler", "truck"] | None = None,
    resource_status: Literal[
        "available",
        "unavailable",
        "maintenance"
    ] | None = None,
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db)
):

    statement = select(Resource)

    if resource_type is not None:

        statement = statement.where(
            Resource.resource_type == resource_type
        )

    if resource_status is not None:

        statement = statement.where(
            Resource.status == resource_status
        )

    statement = (
        statement
        .order_by(Resource.name, Resource.id)
        .offset(offset)
        .limit(limit)
    )

    return db.scalars(statement).all()


# 3. Retrieve a specific resource
@router.get(
    "/{resource_id}",
    response_model=ResourceResponse
)
def get_resource(
    resource_id: str,
    db: Session = Depends(get_db)
):

    resource = db.get(Resource, resource_id)

    if resource is None:

        raise HTTPException(
            status_code=404,
            detail="Resource not found"
        )

    return resource


# 4. Update resource information
@router.put(
    "/{resource_id}",
    response_model=ResourceResponse
)
def update_resource(
    resource_id: str,
    data: ResourceUpdate,
    db: Session = Depends(get_db)
):

    resource = db.get(Resource, resource_id)

    if resource is None:

        raise HTTPException(
            status_code=404,
            detail="Resource not found"
        )

    if resource.resource_type != data.resource_type:

        raise HTTPException(
            status_code=409,
            detail="Resource type cannot be changed"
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
            detail="Resource could not be updated"
        )

    return resource


# 5. Update machinery availability
@router.patch(
    "/{resource_id}/status",
    response_model=ResourceResponse
)
def update_resource_status(
    resource_id: str,
    new_status: Literal[
        "available",
        "unavailable",
        "maintenance"
    ],
    db: Session = Depends(get_db)
):

    resource = db.get(Resource, resource_id)

    if resource is None:

        raise HTTPException(
            status_code=404,
            detail="Resource not found"
        )

    resource.status = new_status

    db.commit()
    db.refresh(resource)

    return resource


# 6. Delete a machinery resource
@router.delete(
    "/{resource_id}",
    status_code=status.HTTP_204_NO_CONTENT
)
def delete_resource(
    resource_id: str,
    db: Session = Depends(get_db)
):

    resource = db.get(Resource, resource_id)

    if resource is None:

        raise HTTPException(
            status_code=404,
            detail="Resource not found"
        )

    try:

        db.delete(resource)
        db.commit()

    except IntegrityError:

        db.rollback()

        raise HTTPException(
            status_code=409,
            detail="Resource has dependent records"
        )

    return Response(
        status_code=status.HTTP_204_NO_CONTENT
    )
