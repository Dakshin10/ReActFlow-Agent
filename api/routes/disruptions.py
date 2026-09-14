"""
api/routes/disruptions.py
--------------------------
FastAPI route handlers for Disruption Recovery endpoints:
- POST /api/disruptions/{id}/recover
"""

from fastapi import APIRouter, Depends, status

from api.auth import verify_api_key
from api.schemas import DisruptionRecoverRequest, DisruptionRecoveryResponse
from services.api_services import disruption_service

router = APIRouter(prefix="/api/disruptions", tags=["Disruptions"])


@router.post(
    "/{id}/recover",
    response_model=DisruptionRecoveryResponse,
    status_code=status.HTTP_200_OK,
    summary="Execute Disruption Recovery",
    description="Executes a closed-loop disruption recovery booking change for a trip workspace.",
)
async def recover_disruption(
    id: str,
    req: DisruptionRecoverRequest,
    _: str = Depends(verify_api_key),
) -> DisruptionRecoveryResponse:
    return disruption_service.recover_disruption(workspace_id=id, req=req)
