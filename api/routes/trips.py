"""
api/routes/trips.py
--------------------
FastAPI route handlers for Trip Workspace endpoints:
- POST  /api/trips
- GET   /api/trips/{id}
- PATCH /api/trips/{id}
"""

from fastapi import APIRouter, Depends, HTTPException, status

from api.auth import verify_api_key
from api.schemas import CreateTripRequest, PatchTripRequest
from schemas.workspace import TripWorkspace
from services.api_services import trip_service

router = APIRouter(prefix="/api/trips", tags=["Trips"])


@router.post(
    "",
    response_model=TripWorkspace,
    status_code=status.HTTP_201_CREATED,
    summary="Create Trip Workspace",
    description="Creates a new persistent, editable trip workspace.",
)
async def create_trip(
    req: CreateTripRequest,
    _: str = Depends(verify_api_key),
) -> TripWorkspace:
    return trip_service.create_trip(req)


@router.get(
    "/{id}",
    response_model=TripWorkspace,
    summary="Get Trip Workspace",
    description="Fetches a trip workspace by ID.",
)
async def get_trip(
    id: str,
    _: str = Depends(verify_api_key),
) -> TripWorkspace:
    try:
        return trip_service.get_trip(id)
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))


@router.patch(
    "/{id}",
    response_model=TripWorkspace,
    summary="Update Trip Workspace",
    description="Mutates trip activities, adds collaboration notes, or manages share permissions.",
)
async def patch_trip(
    id: str,
    req: PatchTripRequest,
    _: str = Depends(verify_api_key),
) -> TripWorkspace:
    try:
        return trip_service.patch_trip(id, req)
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
