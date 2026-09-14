"""
api/schemas.py
--------------
Canonical Pydantic request, response, SSE event, and error models for the Vazhikaatti_AI API layer.
"""

from __future__ import annotations

import time
import uuid
from datetime import datetime, timezone
from typing import Any, Literal
from pydantic import BaseModel, Field

from schemas.research_schema import (
    ResearchRun,
    ResearchFinding,
    ResearchTask,
    ResearchCategory,
    TaskStatus,
)
from schemas.user_profile import UserProfile
from schemas.workspace import TripWorkspace, WorkspaceDay, WorkspaceNote


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


# ============================================================================
# 1. RESEARCH SCHEMAS
# ============================================================================

class ResearchInitRequest(BaseModel):
    user_query: str = Field(
        ...,
        description="Natural language travel query or research instructions",
        example="Plan a 5-day budget trip to Tokyo with sushi and temples",
    )
    destinations: list[str] = Field(
        default_factory=list,
        description="Target destinations, e.g. ['Tokyo', 'Kyoto']",
    )
    categories: list[ResearchCategory] = Field(
        default_factory=list,
        description="Optional list of specific research categories to focus on",
    )
    uploaded_images: list[str] = Field(
        default_factory=list,
        description="Paths or URLs of uploaded reference moodboard images",
    )
    force_deep_memory: bool = Field(
        default=False,
        description="Force 3-lane vector memory retrieval even for ordinary queries",
    )


class ResearchInitResponse(BaseModel):
    research_run_id: str = Field(..., description="Unique research run identifier")
    status: TaskStatus = Field(default=TaskStatus.PENDING, description="Initial run status")
    start_time: str = Field(default_factory=_now_iso, description="ISO-8601 creation timestamp")
    user_query: str = Field(..., description="Original research query")
    tasks: list[ResearchTask] = Field(default_factory=list, description="Initial research tasks planned")
    message: str = Field(default="Research run initialized", description="Human readable status message")


class ResearchSSEEvent(BaseModel):
    """
    Standard Server-Sent Event (SSE) model broadcasted to frontend clients.
    Guarantees no internal chain-of-thought or raw LLM scratchpads are exposed.
    """
    research_run_id: str = Field(..., description="Target research run ID")
    event_type: str = Field(
        ...,
        description=(
            "Type of event e.g. research.started, research.task.started, "
            "research.task.completed, research.task.failed, research.claim.extracted, "
            "research.claim.verified, research.conflict.detected, research.progress, research.completed"
        ),
    )
    timestamp: str = Field(default_factory=_now_iso, description="ISO-8601 event timestamp")
    task_id: str | None = Field(default=None, description="Task ID if applicable")
    event_id: int = Field(default_factory=lambda: int(time.time() * 1000), description="Sequence ID for SSE reconnect")
    payload: dict[str, Any] = Field(default_factory=dict, description="Safe structured payload details")


# ============================================================================
# 2. TRIP WORKSPACE SCHEMAS
# ============================================================================

class CreateTripRequest(BaseModel):
    user_query: str = Field(..., description="User query that originated this trip plan")
    owner_session_id: str = Field(default="guest_user", description="Session/user ID of creator")
    selected_variant: dict[str, Any] = Field(default_factory=dict, description="Initial itinerary variant dict")
    days: list[WorkspaceDay] = Field(default_factory=list, description="Day-by-day activity plans")


class PatchTripRequest(BaseModel):
    days: list[WorkspaceDay] | None = Field(default=None, description="Updated day plans")
    add_note_text: str | None = Field(default=None, description="Optional text of a new note to add")
    share_permission: Literal["view", "edit"] | None = Field(
        default=None,
        description="Update or generate a share token with this permission",
    )


# ============================================================================
# 3. USER PROFILE SCHEMAS
# ============================================================================

class ProfileUpdateRequest(BaseModel):
    budget_style: str | None = Field(default=None, description="Budget preference e.g. 'budget', 'mid-range', 'luxury'")
    preferred_transport: str | None = Field(default=None, description="Transport preference e.g. 'train', 'flight', 'car'")
    climate_preference: str | None = Field(default=None, description="Climate preference e.g. 'hot', 'temperate', 'tropical'")
    travel_style: str | None = Field(default=None, description="Travel style e.g. 'adventure', 'backpacking', 'boutique'")
    favorite_destinations: list[str] | None = Field(default=None, description="Favorite destinations list")
    food_preferences: list[str] | None = Field(default=None, description="Food preference tags e.g. ['local', 'sushi']")
    accessibility_needs: list[str] | None = Field(default=None, description="Accessibility requirements e.g. ['wheelchair']")
    dietary_constraints: list[str] | None = Field(default=None, description="Dietary requirements e.g. ['vegetarian', 'vegan']")


# ============================================================================
# 4. DISRUPTION RECOVERY SCHEMAS
# ============================================================================

class DisruptionRecoverRequest(BaseModel):
    alert_id: str = Field(..., description="ID of the disruption alert to resolve")
    replacement_option: dict[str, Any] = Field(..., description="Chosen replacement option dict")
    approved: bool = Field(default=True, description="Explicit human approval for recovery execution")
    actor_session_id: str = Field(default="user:api", description="Session or user ID triggering recovery")


class DisruptionRecoveryResponse(BaseModel):
    status: str = Field(..., description="Status e.g. 'SUCCESS', 'BLOCKED'")
    workspace_id: str = Field(..., description="Target workspace ID")
    alert_id: str = Field(..., description="Resolved alert ID")
    pnr_reference: str | None = Field(default=None, description="Confirmed PNR reference if booking modified")
    booking_details: dict[str, Any] = Field(default_factory=dict, description="Booking confirmation details")
    message: str = Field(default="", description="Execution output summary message")


# ============================================================================
# 5. ERROR & COMMON SCHEMAS
# ============================================================================

class APIErrorPayload(BaseModel):
    code: str = Field(..., description="Error code identifier e.g. NOT_FOUND, VALIDATION_ERROR")
    message: str = Field(..., description="Human-readable error description")
    request_id: str | None = Field(default=None, description="Associated HTTP request ID")
    timestamp: str = Field(default_factory=_now_iso, description="ISO-8601 timestamp of failure")
    details: dict[str, Any] = Field(default_factory=dict, description="Additional context or validation errors")


class APIErrorResponse(BaseModel):
    error: APIErrorPayload
