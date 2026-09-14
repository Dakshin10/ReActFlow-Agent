"""
api/routes/research.py
-----------------------
FastAPI route handlers for Research endpoints:
- POST /api/research
- GET  /api/research/{id}
- GET  /api/research/{id}/progress  (Server-Sent Events streaming)
- GET  /api/research/{id}/findings
"""

import json
from typing import Optional
from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from fastapi.responses import StreamingResponse

from api.auth import verify_api_key
from api.schemas import (
    ResearchInitRequest,
    ResearchInitResponse,
    ResearchSSEEvent,
)
from schemas.research_schema import ResearchFinding, ResearchRun
from services.api_services import research_service

router = APIRouter(prefix="/api/research", tags=["Research"])


@router.post(
    "",
    response_model=ResearchInitResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Initialize Research Run",
    description="Initializes a new travel research run and starts background execution.",
)
async def initialize_research(
    req: ResearchInitRequest,
    _: str = Depends(verify_api_key),
) -> ResearchInitResponse:
    return research_service.create_research_run(req)


@router.get(
    "/{id}",
    response_model=ResearchRun,
    summary="Get Research Run State",
    description="Returns the full canonical state and progress of a research run by ID.",
)
async def get_research(
    id: str,
    _: str = Depends(verify_api_key),
) -> ResearchRun:
    try:
        return research_service.get_research_run(id)
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))


@router.get(
    "/{id}/progress",
    summary="Stream Research Progress (SSE)",
    description="Server-Sent Events (SSE) stream yielding real-time research execution status.",
    response_class=StreamingResponse,
)
async def stream_research_progress(
    id: str,
    last_event_id: Optional[int] = Query(default=None, alias="last_event_id"),
    last_event_header: Optional[str] = Header(default=None, alias="Last-Event-ID"),
    _: str = Depends(verify_api_key),
):
    try:
        research_service.get_research_run(id)
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))

    # Support reconnect via query parameter or Last-Event-ID header
    effective_last_id = last_event_id
    if effective_last_id is None and last_event_header:
        try:
            effective_last_id = int(last_event_header)
        except ValueError:
            pass

    async def event_generator():
        async for event in research_service.subscribe_progress(id, last_event_id=effective_last_id):
            # Format SSE payload: id, event, data
            event_dict = event.model_dump()
            data_str = json.dumps(event_dict)
            yield f"id: {event.event_id}\nevent: {event.event_type}\ndata: {data_str}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get(
    "/{id}/findings",
    response_model=list[ResearchFinding],
    summary="Get Research Findings",
    description="Returns all verified research findings grounded in claims and evidence for a run.",
)
async def get_research_findings(
    id: str,
    _: str = Depends(verify_api_key),
) -> list[ResearchFinding]:
    try:
        return research_service.get_research_findings(id)
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
