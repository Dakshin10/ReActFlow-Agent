"""
tests/test_in_trip_disruption.py
---------------------------------
Unit tests for Phase 15 In-Trip Assistance, Disruption Recovery & Offline Bundle Export.

Test 1: Flight delay with layover buffer below threshold escalates to missed_connection_risk with critical severity.
Test 2: Response loop blocks execute_change without explicit approval.
Test 3: System-initiated workspace edits from disruption recovery are distinctly tagged in edit_history.
"""

from __future__ import annotations

import os
import pytest

from agents.disruption_agent import evaluate_flight_delay_and_connections
from schemas.workspace import DayActivity, TripWorkspace, WorkspaceDay
from tools.disruption_recovery import (
    _active_alerts,
    execute_disruption_recovery,
)
from tools.offline_exporter import export_offline_bundle
from tools.translator_tool import translate_phrase
from tools.workspace_ops import add_stop
from tools.workspace_store import save_workspace


# ---------------------------------------------------------------------------
# Test 1 — Flight Delay & Layover Buffer Escalation
# ---------------------------------------------------------------------------

def test_flight_delay_with_tight_buffer_escalates_to_missed_connection_critical():
    """
    Flight delay that causes layover buffer to fall below 45m (domestic) or 90m (intl)
    MUST escalate alert_type to 'missed_connection_risk' with severity='critical'
    and requires_approval=True.
    """
    # Case A: Domestic connection — 60 min delay reduces 90 min scheduled buffer to 30 min (< 45 min threshold)
    alert_dom = evaluate_flight_delay_and_connections(
        flight_number="AI-101",
        scheduled_arrival="10:00",
        delay_minutes=60,
        connecting_departure="11:30",  # Scheduled buffer 90m -> actual buffer 30m
        is_international=False,
    )
    assert alert_dom.alert_type == "missed_connection_risk"
    assert alert_dom.severity == "critical"
    assert alert_dom.requires_approval is True
    assert "30 mins" in alert_dom.description or "below 45-min threshold" in alert_dom.description

    # Case B: International connection — 30 min delay reduces 100 min buffer to 70 min (< 90 min threshold)
    alert_intl = evaluate_flight_delay_and_connections(
        flight_number="BA-202",
        scheduled_arrival="14:00",
        delay_minutes=30,
        connecting_departure="15:40",  # Scheduled buffer 100m -> actual buffer 70m
        is_international=True,
    )
    assert alert_intl.alert_type == "missed_connection_risk"
    assert alert_intl.severity == "critical"
    assert alert_intl.requires_approval is True

    # Case C: Delay with safe buffer — 15 min delay with 120 min buffer remains safe (105m > 45m)
    alert_safe = evaluate_flight_delay_and_connections(
        flight_number="6E-303",
        scheduled_arrival="08:00",
        delay_minutes=15,
        connecting_departure="10:00",  # Actual buffer 105m
        is_international=False,
    )
    assert alert_safe.alert_type == "flight_delay"
    assert alert_safe.severity in ["info", "warning"]
    assert alert_safe.requires_approval is False


# ---------------------------------------------------------------------------
# Test 2 — Response Loop Approval Gate Enforcement
# ---------------------------------------------------------------------------

def test_response_loop_blocks_execute_change_without_approval():
    """
    Calling execute_disruption_recovery with approved=False for an alert requiring approval
    MUST raise PermissionError and block modification.
    """
    workspace_id = "WS-TEST-RECOVERY-001"
    ws = TripWorkspace(
        workspace_id=workspace_id,
        owner_session_id="test_session",
        user_query="Bengaluru to Chennai Trip",
        days=[
            WorkspaceDay(
                day_index=0,
                theme="Arrival & Transit",
                activities=[
                    DayActivity(
                        activity_id="ACT-FLIGHT-01",
                        title="Flight AI-101 Bengaluru to Chennai",
                        start_time="10:00",
                        end_time="11:15",
                        location="Chennai Airport",
                        price_inr=4500.0,
                    )
                ],
            )
        ],
    )
    save_workspace(ws)

    # Register a critical missed connection alert requiring approval
    alert = evaluate_flight_delay_and_connections(
        flight_number="AI-101",
        scheduled_arrival="10:00",
        delay_minutes=60,
        connecting_departure="11:30",
        is_international=False,
    )
    _active_alerts[alert.alert_id] = alert

    replacement_opt = {
        "option_id": "REC-OPT-TEST",
        "title": "Express Transit Cab",
        "estimated_extra_cost": 1200.0,
    }

    # Expect PermissionError when approved=False
    with pytest.raises(PermissionError) as exc_info:
        execute_disruption_recovery(
            workspace_id=workspace_id,
            alert_id=alert.alert_id,
            replacement_option=replacement_opt,
            approved=False,
        )

    assert "approval is required" in str(exc_info.value).lower()


# ---------------------------------------------------------------------------
# Test 3 — System-Initiated Edit Attribution in Edit History
# ---------------------------------------------------------------------------

def test_system_initiated_edits_tagged_distinctly_in_edit_history():
    """
    Disruption recovery edits applied by the system MUST log a WorkspaceEdit
    in edit_history with operation='disruption_recovery_system' and actor_session_id='system:disruption_agent',
    clearly distinguished from user-initiated edits (operation='user_swap' / user session ID).
    """
    workspace_id = "WS-TEST-AUDIT-002"
    ws = TripWorkspace(
        workspace_id=workspace_id,
        owner_session_id="UserAlice",
        user_query="Goa Vacation",
        days=[
            WorkspaceDay(
                day_index=0,
                theme="Beach Arrival",
                activities=[
                    DayActivity(
                        activity_id="ACT-CAB-01",
                        title="Airport Shuttle",
                        start_time="14:00",
                        end_time="15:00",
                        location="Goa Airport",
                        price_inr=800.0,
                    )
                ],
            )
        ],
    )
    save_workspace(ws)

    # 1. User performs a user edit
    add_stop(
        workspace_id=workspace_id,
        day_index=0,
        activity=DayActivity(
            activity_id="ACT-USER-02",
            title="User Evening Snacks",
            start_time="16:00",
            end_time="17:00",
            location="Calangute",
            price_inr=300.0,
        ),
        position=1,
        actor_session_id="UserAlice",
    )

    # 2. System performs a disruption recovery edit
    alert = evaluate_flight_delay_and_connections(
        flight_number="ACT-CAB-01",
        scheduled_arrival="14:00",
        delay_minutes=60,
        connecting_departure="15:15",
        is_international=False,
    )
    _active_alerts[alert.alert_id] = alert

    replacement_opt = {
        "option_id": "REC-OPT-SYSTEM",
        "title": "Private Express Taxi",
        "estimated_extra_cost": 1500.0,
    }

    execute_disruption_recovery(
        workspace_id=workspace_id,
        alert_id=alert.alert_id,
        replacement_option=replacement_opt,
        approved=True,
        actor_session_id="system:disruption_agent",
    )

    # Reload workspace and inspect edit history
    from tools.workspace_store import load_workspace
    updated_ws = load_workspace(workspace_id)

    assert len(updated_ws.edit_history) >= 2

    # Check user edit entry
    user_edits = [e for e in updated_ws.edit_history if e.actor_session_id == "UserAlice"]
    assert len(user_edits) >= 1
    assert user_edits[0].operation in ["add_stop", "user_add_stop"]

    # Check system edit entry
    sys_edits = [e for e in updated_ws.edit_history if e.operation == "disruption_recovery_system"]
    assert len(sys_edits) >= 1
    assert sys_edits[0].actor_session_id == "system:disruption_agent"
    assert sys_edits[0].operation == "disruption_recovery_system"


# ---------------------------------------------------------------------------
# Auxiliary Test — Offline Bundle Exporter & Translator Utility
# ---------------------------------------------------------------------------

def test_offline_bundle_exporter_and_translator():
    workspace_id = "WS-TEST-BUNDLE-003"
    ws = TripWorkspace(
        workspace_id=workspace_id,
        owner_session_id="UserBob",
        user_query="Tokyo Sightseeing",
        days=[
            WorkspaceDay(
                day_index=0,
                theme="Asakusa Cultural Tour",
                activities=[
                    DayActivity(
                        activity_id="ACT-TEMPLE-01",
                        title="Senso-ji Temple",
                        start_time="09:00",
                        end_time="11:00",
                        location="Asakusa",
                        price_inr=0.0,
                    )
                ],
            )
        ],
    )
    save_workspace(ws)

    # Test Offline Bundle Export
    zip_path = export_offline_bundle(workspace_id)
    assert os.path.exists(zip_path)
    assert zip_path.endswith(".zip")

    # Test Quick Translation Utility
    trans_res = translate_phrase("Where is the train station?", "Japanese")
    assert trans_res["original_phrase"] == "Where is the train station?"
    assert trans_res["target_language"] == "Japanese"
    assert len(trans_res["translation"]) > 0
