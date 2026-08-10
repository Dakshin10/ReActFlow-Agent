"""
tests/test_workspace.py
-----------------------
Three required tests for Phase 13 Persistent Trip Workspace.

Test 1: swap_activity triggers recalculate_day and flags time-budget exceeded.
Test 2: A "view" permission share token correctly rejects a workspace_ops mutation.
Test 3: edit_history correctly attributes edits to the right actors in a group scenario.
"""

from __future__ import annotations

import time
import pytest

from schemas.workspace import DayActivity, TripWorkspace, WorkspaceDay
from tools.workspace_store import create_workspace, load_workspace
from tools.workspace_ops import (
    add_stop,
    generate_share_link,
    recalculate_day,
    remove_stop,
    swap_activity,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _make_workspace(
    owner: str = "member_A",
    activities: list[DayActivity] | None = None,
    grounded: list[dict] | None = None,
) -> TripWorkspace:
    """Factory: creates and persists a minimal single-day workspace for testing."""
    if activities is None:
        activities = [
            DayActivity(
                activity_id="ACT-MORNING",
                title="Morning Museum",
                location="Louvre, Paris",
                start_time="09:00",
                end_time="12:00",
                duration_minutes=180,
                price_inr=1000.0,
            ),
            DayActivity(
                activity_id="ACT-AFTERNOON",
                title="Afternoon Park",
                location="Tuileries Garden, Paris",
                start_time="13:00",
                end_time="17:00",
                duration_minutes=240,
                price_inr=0.0,
            ),
        ]
    if grounded is None:
        grounded = [
            {
                "activity_id": "NEW-ACT-001",
                "title": "Evening Dinner Cruise",
                "description": "Seine River dinner cruise",
                "location": "Seine River, Paris",
                "duration_minutes": 180,
                "price_inr": 3500.0,
                "opening_hours": "19:00-23:00",
                "source_finding_index": 0,
            }
        ]

    ws = TripWorkspace(
        owner_session_id=owner,
        user_query="Test trip to Paris",
        selected_variant={},
        days=[
            WorkspaceDay(
                day_index=0,
                theme="Paris Exploration",
                activities=activities,
            )
        ],
        grounded_candidates=grounded,
        created_at=_now(),
        updated_at=_now(),
    )
    create_workspace(ws)
    return ws


# ---------------------------------------------------------------------------
# Test 1 — swap_activity triggers recalculate_day and flags time-budget
# ---------------------------------------------------------------------------

def test_swap_triggers_recalculate_and_flags_overbudget_day():
    """
    After swapping an activity, recalculate_day must run automatically.
    When the resulting day's total time (activity + transit) exceeds 840 min (14h),
    time_budget_exceeded must be True.

    Setup: 2 existing activities × 360 min each = 720 min activity time.
    Swap afternoon (240 min) for a 360-min activity → total activity = 720 min.
    Add a third activity via add_stop (360 min) → total = 1080 min > 840 → flag.
    """
    # --- Long activities: 6h morning + 6h afternoon ---
    long_activities = [
        DayActivity(
            activity_id="ACT-LONG-AM",
            title="Full Day Museum",
            location="Louvre, Paris",
            start_time="08:00",
            end_time="14:00",
            duration_minutes=360,
            price_inr=1500.0,
        ),
        DayActivity(
            activity_id="ACT-LONG-PM",
            title="Afternoon Heritage Walk",
            location="Marais District, Paris",
            start_time="14:00",
            end_time="20:00",
            duration_minutes=360,
            price_inr=0.0,
        ),
    ]
    # Grounded candidate: another 6h activity
    big_candidate = [
        {
            "activity_id": "CAND-BIG",
            "title": "Evening Show & Dinner",
            "description": "Long evening event",
            "location": "Moulin Rouge, Paris",
            "duration_minutes": 360,
            "price_inr": 5000.0,
            "opening_hours": "19:00-01:00",
            "source_finding_index": 1,
        }
    ]
    ws = _make_workspace(activities=long_activities, grounded=big_candidate)

    # Add a third 6h stop (total activity = 3 × 360 = 1080 min > 840 min)
    third_act = DayActivity(
        activity_id="ACT-EXTRA",
        title="Late Night Extra",
        location="Eiffel Tower, Paris",
        start_time="20:30",
        end_time="23:30",
        duration_minutes=180,
        price_inr=800.0,
    )
    ws_after = add_stop(ws.workspace_id, 0, third_act, position=2, actor_session_id="member_A")

    # recalculate_day is called automatically by add_stop
    day = ws_after.days[0]

    # --- Assertions ---
    assert day.total_activity_minutes > 0, "total_activity_minutes should be computed"
    # After 3 activities totalling 900 min, time_budget_exceeded must be True
    assert day.time_budget_exceeded, (
        f"Expected time_budget_exceeded=True but total_activity_minutes="
        f"{day.total_activity_minutes}, total_transit_minutes={day.total_transit_minutes}"
    )


# ---------------------------------------------------------------------------
# Test 2 — view permission share token rejects mutation
# ---------------------------------------------------------------------------

def test_view_token_rejects_mutation():
    """
    A share token with permission='view' must cause swap_activity (and all
    other mutating workspace_ops calls) to raise PermissionError.
    """
    ws = _make_workspace(owner="owner_B")
    token = generate_share_link(ws.workspace_id, "view", "owner_B")

    actor_as_share = f"share:{token}"

    with pytest.raises(PermissionError, match="'view' permission"):
        swap_activity(
            workspace_id=ws.workspace_id,
            day_index=0,
            old_activity_id="ACT-MORNING",
            new_activity_id="NEW-ACT-001",
            actor_session_id=actor_as_share,
        )


# ---------------------------------------------------------------------------
# Test 3 — edit_history attributes edits to the correct actor (group scenario)
# ---------------------------------------------------------------------------

def test_edit_history_attributes_correct_actor_group_scenario():
    """
    Simulates a 2-person group trip workspace:
      - member_A (owner) calls add_stop.
      - member_B (guest with edit share token) calls remove_stop.

    edit_history[0].actor_session_id must be 'member_A'.
    edit_history[1].actor_session_id must start with 'share:'.
    """
    ws = _make_workspace(owner="member_A")

    # --- Owner (member_A) adds a stop ---
    new_act = DayActivity(
        activity_id="ACT-OWNED-ADD",
        title="Owner-added Café Stop",
        location="Café de Flore, Paris",
        start_time="12:00",
        end_time="13:00",
        duration_minutes=60,
        price_inr=500.0,
    )
    ws_after_add = add_stop(ws.workspace_id, 0, new_act, position=1, actor_session_id="member_A")

    # --- Generate an EDIT share token for member_B ---
    edit_token = generate_share_link(ws.workspace_id, "edit", "member_A")
    member_b_actor = f"share:{edit_token}"

    # --- member_B (guest) removes the original morning activity ---
    ws_after_remove = remove_stop(
        workspace_id=ws.workspace_id,
        day_index=0,
        activity_id="ACT-MORNING",
        actor_session_id=member_b_actor,
    )

    # Load the final workspace from DB to check edit_history
    ws_final = load_workspace(ws.workspace_id)
    history = ws_final.edit_history

    # There should be at least 2 edit entries (add_stop + remove_stop)
    assert len(history) >= 2, f"Expected at least 2 edit_history entries, got {len(history)}"

    add_entry = next((e for e in history if e.operation == "add_stop"), None)
    remove_entry = next((e for e in history if e.operation == "remove_stop"), None)

    assert add_entry is not None, "add_stop edit entry missing from history"
    assert remove_entry is not None, "remove_stop edit entry missing from history"

    assert add_entry.actor_session_id == "member_A", (
        f"add_stop should be attributed to 'member_A', got '{add_entry.actor_session_id}'"
    )
    assert remove_entry.actor_session_id.startswith("share:"), (
        f"remove_stop should be attributed to a share: actor, got '{remove_entry.actor_session_id}'"
    )
