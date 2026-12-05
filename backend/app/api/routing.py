from fastapi import APIRouter, HTTPException

from app.schemas.intelligence import RoutingMatrixRequest
from app.services.routing_service import compute_route_matrix

router = APIRouter(prefix="/routing", tags=["Geospatial Routing"])


@router.post("/matrix")
def routing_matrix(payload: RoutingMatrixRequest):
    try:
        return compute_route_matrix(
            origins=[o.model_dump() for o in payload.origins],
            destinations=[d.model_dump() for d in payload.destinations],
            speed_kmph=payload.speed_kmph,
            use_osrm=payload.use_osrm,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
