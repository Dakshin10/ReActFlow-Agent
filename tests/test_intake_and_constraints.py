"""
tests/test_intake_and_constraints.py
------------------------------------
Unit tests for Phase 8 Intake Agent, Ambiguity Clarification Router, Hard vs Soft
Constraint Schemas, and Preference Learning Loop.
"""

from __future__ import annotations

import pytest
from unittest.mock import patch, MagicMock

from agents.intake_agent import TripConstraints, run_intake_agent
from schemas.user_profile import UserProfile
from graph.workflow import clarification_router, intake_node
from agents.profile_agent import record_feedback


class TestTripConstraintsExtraction:
    """Test TripConstraints schema extraction and defaults."""

    def test_trip_constraints_defaults(self):
        constraints = TripConstraints()
        assert constraints.num_travelers == 1
        assert constraints.budget_currency == "INR"
        assert constraints.hard_constraints == []
        assert constraints.soft_preferences == []
        assert constraints.ambiguous_fields == []

    def test_run_intake_agent_extracts_fields(self):
        mock_output = TripConstraints(
            origin="Mumbai",
            destination="Tokyo",
            start_date="2026-12-01",
            duration_days=7,
            num_travelers=2,
            budget_amount=200000.0,
            budget_currency="INR",
            hard_constraints=["vegetarian food only"],
            soft_preferences=["boutique hotel"],
            ambiguous_fields=[],
        )

        mock_chain = MagicMock()
        mock_chain.invoke.return_value = mock_output

        with patch("agents.intake_agent.intake_chain", mock_chain):
            res = run_intake_agent("7-day trip to Tokyo from Mumbai for 2 people in December")
            assert res.destination == "Tokyo"
            assert res.num_travelers == 2
            assert "vegetarian food only" in res.hard_constraints
            assert res.ambiguous_fields == []


class TestAmbiguityClarificationRouting:
    """Test 3 required query cases: fully specified, missing destination, missing budget."""

    def test_fully_specified_query_skips_clarification(self):
        state = {
            "critical_ambiguous_fields": []
        }
        route = clarification_router(state)
        assert route == "planner", "Fully specified query MUST route directly to planner"

    def test_missing_destination_routes_to_clarification(self):
        state = {
            "critical_ambiguous_fields": ["destination"]
        }
        route = clarification_router(state)
        assert route == "clarification", "Query missing destination MUST route to clarification"

    def test_missing_budget_routes_to_clarification(self):
        state = {
            "critical_ambiguous_fields": ["budget_amount"]
        }
        route = clarification_router(state)
        assert route == "clarification", "Query missing budget_amount MUST route to clarification"

    def test_missing_soft_preference_does_not_trigger_clarification(self):
        # Soft preferences (e.g. cabin_class, loyalty_programs) do NOT trigger critical clarification
        state = {
            "critical_ambiguous_fields": []  # cabin_class is soft, not in critical set
        }
        route = clarification_router(state)
        assert route == "planner"


class TestHardVsSoftProfileSchema:
    """Test UserProfile hard_constraints vs soft_preferences schema split."""

    def test_user_profile_hard_soft_split(self):
        profile = UserProfile(
            travel_style="adventure",
            hard_constraints={"dietary": ["vegetarian"], "max_budget": 150000},
            soft_preferences={"lodging": "hostel", "pace": "relaxed"},
        )
        assert "dietary" in profile.hard_constraints
        assert profile.hard_constraints["max_budget"] == 150000
        assert profile.soft_preferences["lodging"] == "hostel"


class TestPreferenceLearningLoop:
    """Test record_feedback writing accepted/rejected decisions to procedural RAG memory."""

    def test_record_feedback_accepted(self):
        mock_profile = UserProfile(travel_style="backpacking")
        with patch("agents.profile_agent.load_profile", return_value=mock_profile), \
             patch("agents.profile_agent.save_memory") as mock_save:
            res = record_feedback("session_123", "Day 1: Hike up Mount Fuji", accepted=True)
            assert "ACCEPTED 👍" in res
            assert mock_save.called
            args, kwargs = mock_save.call_args
            assert "Hike up Mount Fuji" in args[0]
            assert kwargs.get("lane") == "procedural"

    def test_record_feedback_rejected(self):
        mock_profile = UserProfile(travel_style="luxury")
        with patch("agents.profile_agent.load_profile", return_value=mock_profile), \
             patch("agents.profile_agent.save_memory") as mock_save:
            res = record_feedback("session_123", "Nightclub pub crawl", accepted=False)
            assert "REJECTED 👎" in res
            assert mock_save.called
            args, kwargs = mock_save.call_args
            assert "Nightclub pub crawl" in args[0]
            assert kwargs.get("lane") == "procedural"
