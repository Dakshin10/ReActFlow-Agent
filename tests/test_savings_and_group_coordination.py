"""
tests/test_savings_and_group_coordination.py
----------------------------------------------
Unit tests for Phase 11 Axel-Style Post-Plan Savings Agent & Flightfox-Style Group Coordination.
"""

from __future__ import annotations

import pytest
from agents.savings_agent import run_savings_analysis, SavingsRecommendation
from agents.group_agent import (
    create_trip_group,
    add_group_member,
    set_member_approval,
    check_group_booking_readiness,
)
from agents.booking_agent import execute_booking_flow


class TestSavingsAgent:
    """Test savings agent recommendation thresholds."""

    def test_savings_agent_filters_low_savings(self):
        # Alternative cost 19000 vs 20000 = 5% savings (< 8% threshold)
        route_options = [{"mode": "train", "total_cost": 19000.0, "total_door_to_door_minutes": 300}]
        recs = run_savings_analysis(current_cost=20000.0, route_options=route_options)
        # 5% savings should be filtered out
        train_recs = [r for r in recs if r.savings_pct < 8.0]
        assert len(train_recs) == 0, "Recommendations under 8% savings MUST be filtered out"

    def test_savings_agent_surfaces_high_savings(self):
        # Alternative cost 12000 vs 20000 = 40% savings (> 8% threshold)
        route_options = [{"mode": "train", "total_cost": 12000.0, "total_door_to_door_minutes": 480}]
        recs = run_savings_analysis(current_cost=20000.0, route_options=route_options)
        assert len(recs) >= 1
        assert recs[0].savings_pct > 8.0


class TestGroupCoordination:
    """Test group trip coordination, conflict detection, and booking approval block."""

    def test_group_destination_conflict_detection(self):
        group = create_trip_group(coordinator_session_id="coord_123", coordinator_name="Alice")
        group.shared_constraints["destination"] = "Paris"

        # Bob requests Tokyo -> Conflict!
        add_group_member(group, "Bob", origin="Mumbai", budget_share=50000.0, member_constraints={"destination": "Tokyo"})

        assert len(group.conflicts) > 0
        assert "Destination Conflict" in group.conflicts[0]

    def test_group_booking_blocked_when_unapproved(self):
        group = create_trip_group(coordinator_session_id="coord_123", coordinator_name="Alice")
        add_group_member(group, "Bob", origin="Delhi", budget_share=30000.0)

        # Alice approved, Bob un-approved
        readiness = check_group_booking_readiness(group)
        assert readiness["ready_to_book"] is False
        assert "Bob" in readiness["unapproved_members"]

        # Confirm booking agent blocks execution
        res = execute_booking_flow(
            itinerary_variant={"variant_type": "balanced", "total_cost": 50000.0},
            user_approval_token="TOK-123",
            group_data=group.model_dump(),
        )
        assert res["status"] == "BLOCKED_GROUP_APPROVAL_MISSING"

    def test_group_booking_allowed_when_all_approved(self):
        group = create_trip_group(coordinator_session_id="coord_123", coordinator_name="Alice")
        add_group_member(group, "Bob", origin="Delhi", budget_share=30000.0)

        set_member_approval(group, "Alice", True)
        set_member_approval(group, "Bob", True)

        readiness = check_group_booking_readiness(group)
        assert readiness["ready_to_book"] is True
