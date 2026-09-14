"""
api/routes/profile.py
----------------------
FastAPI route handlers for User Profile endpoints:
- GET   /api/profile
- PATCH /api/profile
"""

from fastapi import APIRouter, Depends

from api.auth import verify_api_key
from api.schemas import ProfileUpdateRequest
from schemas.user_profile import UserProfile
from services.api_services import profile_service

router = APIRouter(prefix="/api/profile", tags=["Profile"])


@router.get(
    "",
    response_model=UserProfile,
    summary="Get User Traveler Profile",
    description="Returns the active traveler profile containing budget, climate, transport, and accessibility preferences.",
)
async def get_profile(
    _: str = Depends(verify_api_key),
) -> UserProfile:
    return profile_service.get_profile()


@router.patch(
    "",
    response_model=UserProfile,
    summary="Update User Traveler Profile",
    description="Updates traveler preferences and marks updated fields as explicit user preferences.",
)
async def patch_profile(
    req: ProfileUpdateRequest,
    _: str = Depends(verify_api_key),
) -> UserProfile:
    return profile_service.update_profile(req)
