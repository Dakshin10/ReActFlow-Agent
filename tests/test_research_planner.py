"""
tests/test_research_planner.py
-------------------------------
Unit test suite for Vazhikaatti_AI Research Specification Planner.
"""

import pytest

from schemas.research_schema import TaskCategory, FreshnessRequirement, SourceAuthority
from agents.planner_agent import run_planner, planner_agent, _detect_query_intent


def test_intent_detection():
    """Tests deterministic single-intent query detection."""
    assert _detect_query_intent("Weather in Goa tomorrow") == "weather_only"
    assert _detect_query_intent("Best hotels in Goa under ₹5000") == "hotel_only"
    assert _detect_query_intent("Japan visa requirements for Indian citizens") == "visa_only"
    assert _detect_query_intent("Plan 6 days in Kerala under ₹50,000") == "full_trip"
    assert _detect_query_intent("12-day Japan trip for 4 people") == "full_trip"


def test_weather_only_query_planning():
    """Tests weather-only query planning produces strictly 1 weather task."""
    spec = run_planner("Weather in Goa tomorrow", complexity="simple")

    assert spec.total_task_count == 1
    assert len(spec.tasks) == 1

    task = spec.tasks[0]
    assert task.category == TaskCategory.WEATHER
    assert task.freshness_requirement == FreshnessRequirement.REALTIME
    assert task.maximum_search_depth == 1
    assert task.minimum_acceptable_source_authority == SourceAuthority.STRUCTURED_PROVIDER
    assert len(task.search_queries) >= 1

    # Verify no irrelevant tasks generated
    categories = [t.category for t in spec.tasks]
    assert TaskCategory.FLIGHTS not in categories
    assert TaskCategory.VISA not in categories


def test_hotel_only_query_planning():
    """Tests hotel-only query planning produces strictly 1 hotel task."""
    spec = run_planner("Best hotels in Goa under ₹5000", complexity="simple")

    assert spec.total_task_count == 1
    assert len(spec.tasks) == 1

    task = spec.tasks[0]
    assert task.category == TaskCategory.HOTELS
    assert task.maximum_search_depth == 1
    assert "Goa" in task.objective or "hotel" in task.objective.lower()

    # Verify no irrelevant tasks generated
    categories = [t.category for t in spec.tasks]
    assert TaskCategory.FLIGHTS not in categories
    assert TaskCategory.VISA not in categories


def test_standard_kerala_trip_planning():
    """Tests standard trip query planning produces multi-category focused tasks."""
    spec = run_planner("Plan 6 days in Kerala under ₹50,000", complexity="standard")

    assert spec.total_task_count > 0
    assert spec.total_task_count <= 4

    categories = [t.category for t in spec.tasks]
    # Check that appropriate categories are generated
    assert len(categories) == len(set(categories))  # No duplicate categories
    for t in spec.tasks:
        assert t.objective != ""
        assert len(t.search_queries) >= 1
        assert t.maximum_search_depth <= 2


def test_complex_japan_trip_planning():
    """Tests complex international trip planning produces comprehensive research specification."""
    spec = run_planner("12-day Japan trip for 4 people", complexity="complex")

    assert spec.total_task_count > 0
    assert spec.total_task_count <= 5

    for t in spec.tasks:
        assert t.category in list(TaskCategory)
        assert t.priority >= 1
        assert t.maximum_search_depth >= 1


def test_legacy_planner_agent_adapter():
    """Tests backward compatibility of legacy planner_agent.invoke()."""
    plan = planner_agent.invoke({"user_query": "Weather in Goa tomorrow"})

    assert hasattr(plan, "tasks")
    assert isinstance(plan.tasks, list)
    assert len(plan.tasks) == 1
    assert "Weather" in plan.tasks[0]
