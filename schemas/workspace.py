"""
schemas/workspace.py
--------------------
Pydantic data models for the persistent, editable TripWorkspace (Phase 13).

Hierarchy:
    TripWorkspace
        ├── selected_variant: ItineraryVariant   (original generated variant)
        ├── days: list[WorkspaceDay]              (mutable, diverges on edit)
        │       └── activities: list[DayActivity]
        ├── notes: list[WorkspaceNote]
        ├── booking_refs: list[BookingConfirmation]
        └── edit_history: list[WorkspaceEdit]
"""

from __future__ import annotations

import time
import uuid
from typing import Any, Literal

from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Activity-level models
# ---------------------------------------------------------------------------

class DayActivity(BaseModel):
    """
    A single activity/stop within a day's plan.

    activity_id must be stable so that swap/remove/reorder can reference it.
    source_finding_index: position in the run's research_results list that
    grounds this activity — None for activities added via add_stop from
    research candidates.
    """
    activity_id: str = Field(
        default_factory=lambda: f"ACT-{uuid.uuid4().hex[:8].upper()}",
        description="Stable unique identifier for this activity",
    )
    title: str = Field(description="Short display name of the activity or stop")
    description: str = Field(default="", description="Longer description or notes about the stop")
    location: str = Field(default="", description="Human-readable location / address")
    lat: float | None = Field(default=None, description="Geocoded latitude (populated by recalculate_day)")
    lng: float | None = Field(default=None, description="Geocoded longitude (populated by recalculate_day)")
    start_time: str = Field(default="09:00", description="Planned start time HH:MM (24h)")
    end_time: str = Field(default="11:00", description="Planned end time HH:MM (24h)")
    duration_minutes: int = Field(default=120, description="Activity duration in minutes")
    opening_hours: str = Field(
        default="",
        description="Opening hours string e.g. '09:00-18:00' — used for constraint checking",
    )
    opening_hours_conflict: bool = Field(
        default=False,
        description="True if end_time exceeds the place's closing time",
    )
    price_inr: float = Field(default=0.0, description="Estimated cost in INR")
    transport_mode: str = Field(default="walk", description="How to get to this stop from the previous one")
    transit_minutes_from_prev: int = Field(
        default=0,
        description="Estimated transit time from the previous activity (minutes, computed by recalculate_day)",
    )
    source_finding_index: int | None = Field(
        default=None,
        description="Index into grounded_candidates that sourced this activity for swap validation",
    )
    activity_tags: dict[str, Any] | None = Field(
        default=None,
        description="Serialized ActivityTags dict e.g. {'accessibility_friendly': True, 'family_friendly': True}",
    )
    trusted_attribution: str | None = Field(
        default=None,
        description="Trust attribution text e.g. 'Recommended by local_expert: Kenji Sato'",
    )


# ---------------------------------------------------------------------------
# Day-level model
# ---------------------------------------------------------------------------

class WorkspaceDay(BaseModel):
    """
    One day's ordered list of activities with computed time totals.
    """
    day_index: int = Field(description="0-based day index within the workspace")
    theme: str = Field(default="", description="Day theme inherited from the itinerary variant")
    activities: list[DayActivity] = Field(default_factory=list)
    total_activity_minutes: int = Field(default=0, description="Sum of all activity durations")
    total_transit_minutes: int = Field(default=0, description="Sum of all inter-activity transit times")
    total_cost_inr: float = Field(default=0.0, description="Sum of activity costs for the day")
    time_budget_exceeded: bool = Field(
        default=False,
        description="True if (total_activity_minutes + total_transit_minutes) > 840 (14 hours)",
    )


# ---------------------------------------------------------------------------
# Notes & audit trail
# ---------------------------------------------------------------------------

class WorkspaceNote(BaseModel):
    note_id: str = Field(default_factory=lambda: f"NOTE-{uuid.uuid4().hex[:8].upper()}")
    author_session_id: str = Field(description="Session ID of the note author")
    text: str = Field(description="Free-text note content")
    created_at: str = Field(description="ISO-8601 timestamp")


class WorkspaceEdit(BaseModel):
    """Audit entry appended to edit_history on every mutation."""
    edit_id: str = Field(default_factory=lambda: f"EDIT-{uuid.uuid4().hex[:8].upper()}")
    timestamp: str = Field(description="ISO-8601 timestamp of the edit")
    actor_session_id: str = Field(description="Session ID of the user who made the change (or 'share:<token>')")
    operation: str = Field(description="Operation name: swap_activity | add_stop | remove_stop | reorder_day | recalculate_day")
    day_index: int | None = Field(default=None, description="Day index affected, if applicable")
    before: dict[str, Any] = Field(default_factory=dict, description="Serialized state before the change")
    after: dict[str, Any] = Field(default_factory=dict, description="Serialized state after the change")


# ---------------------------------------------------------------------------
# Top-level TripWorkspace
# ---------------------------------------------------------------------------

class TripWorkspace(BaseModel):
    """
    Persistent, editable workspace created at the end of an agent run.

    The workspace is keyed by workspace_id and persisted to SQLite.
    The selected_variant holds the original agent-generated variant;
    days is a mutable copy that diverges from selected_variant on edit.
    """
    workspace_id: str = Field(
        default_factory=lambda: f"WS-{uuid.uuid4().hex[:10].upper()}",
        description="Globally unique workspace identifier",
    )
    owner_session_id: str = Field(description="Thread/session ID of the originating agent run")
    trip_group_id: str | None = Field(
        default=None,
        description="Links to Phase 11 TripGroup.group_id if this is a group trip workspace",
    )
    user_query: str = Field(default="", description="Original user query that generated this workspace")

    # --- Itinerary content ---
    selected_variant: dict[str, Any] = Field(
        default_factory=dict,
        description="The ItineraryVariant (serialized) the user picked or that was auto-selected",
    )
    days: list[WorkspaceDay] = Field(
        default_factory=list,
        description="Mutable day plans; diverges from selected_variant.days on edit",
    )

    # --- Grounded candidates for swap validation ---
    grounded_candidates: list[dict[str, Any]] = Field(
        default_factory=list,
        description="Subset of research_results + route_options from the originating run, "
                    "used to validate new_activity_id on swap_activity calls",
    )

    # --- Collaboration artefacts ---
    notes: list[WorkspaceNote] = Field(default_factory=list)
    booking_refs: list[dict[str, Any]] = Field(
        default_factory=list,
        description="BookingConfirmation objects from Phase 10 (serialized)",
    )
    edit_history: list[WorkspaceEdit] = Field(default_factory=list)

    # --- Sharing ---
    share_token: str = Field(
        default="",
        description="Most-recently generated share token (view or edit)",
    )
    share_permission: Literal["view", "edit"] = Field(
        default="view",
        description="Permission level for the active share_token",
    )

    # --- Timestamps ---
    created_at: str = Field(
        default_factory=lambda: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        description="ISO-8601 creation timestamp",
    )
    updated_at: str = Field(
        default_factory=lambda: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        description="ISO-8601 last-updated timestamp",
    )
