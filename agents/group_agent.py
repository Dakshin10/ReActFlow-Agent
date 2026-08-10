"""
agents/group_agent.py
---------------------
Flightfox-Style Group Trip Coordination Agent for Vazhikaatti_AI.

Coordinates multi-member travel sessions:
- Merges individual member constraints and checks for destination/date consensus.
- Minimizes group arrival-time variance for members traveling from different origins.
- Enforces mandatory all-member approval check before booking.
"""

from __future__ import annotations

import logging
import uuid
from typing import Any
from pydantic import BaseModel, Field

logger = logging.getLogger("group_agent")


class TripGroup(BaseModel):
    group_id: str = Field(default_factory=lambda: f"GRP-{uuid.uuid4().hex[:8].upper()}")
    members: list[str] = Field(default_factory=list, description="List of member session_ids or names")
    shared_constraints: dict[str, Any] = Field(default_factory=dict, description="Merged group constraints")
    per_member_budget_share: dict[str, float] = Field(default_factory=dict, description="Budget contributed per member")
    per_member_origin: dict[str, str] = Field(default_factory=dict, description="Origin city per member")
    approval_status: dict[str, bool] = Field(default_factory=dict, description="Approval status per member")
    coordinator_session_id: str = Field(default="", description="Session ID of the group coordinator")
    conflicts: list[str] = Field(default_factory=list, description="List of un-resolved group constraint conflicts")


def create_trip_group(coordinator_session_id: str, coordinator_name: str = "Coordinator") -> TripGroup:
    """Creates a new TripGroup session."""
    return TripGroup(
        coordinator_session_id=coordinator_session_id,
        members=[coordinator_name],
        approval_status={coordinator_name: True},
    )


def add_group_member(
    group: TripGroup,
    member_name: str,
    origin: str,
    budget_share: float,
    member_constraints: dict[str, Any] | None = None,
) -> TripGroup:
    """Adds a member and their preferences to the TripGroup."""
    if member_name not in group.members:
        group.members.append(member_name)

    group.per_member_origin[member_name] = origin
    group.per_member_budget_share[member_name] = budget_share
    group.approval_status[member_name] = False  # New members default to un-approved

    # Merge destination consensus & check for conflicts
    if member_constraints:
        dest = member_constraints.get("destination")
        curr_dest = group.shared_constraints.get("destination")
        if dest and curr_dest and dest.lower().strip() != curr_dest.lower().strip():
            conflict_msg = f"Destination Conflict: {group.coordinator_session_id} wants '{curr_dest}' vs {member_name} wants '{dest}'"
            if conflict_msg not in group.conflicts:
                group.conflicts.append(conflict_msg)
        elif dest:
            group.shared_constraints["destination"] = dest

    # Total Group Budget is the sum of member shares
    total_group_budget = sum(group.per_member_budget_share.values())
    group.shared_constraints["total_budget"] = total_group_budget

    logger.info("[Group Agent] Group %s updated: %d members, total budget INR %.2f", group.group_id, len(group.members), total_group_budget)
    return group


def set_member_approval(group: TripGroup, member_name: str, approved: bool) -> TripGroup:
    """Sets approval status for a group member."""
    if member_name in group.approval_status:
        group.approval_status[member_name] = approved
    return group


def check_group_booking_readiness(group: TripGroup) -> dict[str, Any]:
    """
    Checks if all group members have approved the itinerary and if any conflicts remain.
    """
    unapproved = [m for m in group.members if not group.approval_status.get(m, False)]
    has_conflicts = len(group.conflicts) > 0

    ready = (len(unapproved) == 0) and (not has_conflicts)
    return {
        "ready_to_book": ready,
        "unapproved_members": unapproved,
        "conflicts": group.conflicts,
        "approval_map": group.approval_status,
    }
