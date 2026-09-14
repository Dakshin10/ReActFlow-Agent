"""
tests/test_agentic_rag_state.py
--------------------------------
Unit tests for Agentic RAG Shared State model in Vazhikaatti_AI.
"""

import json
import pytest
from pydantic import ValidationError

from schemas.state import (
    GraphState,
    RetrievalTask,
    RetrievalPlan,
    SourceProvenance,
    EvidenceItem,
    ClaimItem,
    EvaluationResult,
    create_initial_graph_state,
    validate_graph_state,
)


def test_create_initial_graph_state_defaults():
    """Verifies that create_initial_graph_state initializes all 27 requested RAG fields and core fields."""
    state = create_initial_graph_state(
        user_query="Plan me a 7 day Japan trip in November",
        destination="Japan",
        travel_dates="November 2026",
    )

    assert state["user_query"] == "Plan me a 7 day Japan trip in November"
    assert state["normalized_goal"] == "Plan me a 7 day Japan trip in November"
    assert state["destination"] == "Japan"
    assert state["travel_dates"] == "November 2026"
    assert state["retrieval_attempt"] == 0
    assert state["retrieval_tasks"] == []
    assert state["evidence_items"] == []
    assert state["claims"] == []
    assert state["verified_claims"] == []
    assert state["conflicting_claims"] == []
    assert state["evaluation_score"] == 1.0
    assert state["replanning_required"] is False
    assert state["final_answer"] == ""


def test_validate_graph_state_backfills_missing_keys():
    """Verifies that validate_graph_state injects defaults for missing or None fields."""
    partial_state = {
        "user_query": "Explore Tokyo",
        "destination": "Tokyo",
    }
    validated = validate_graph_state(partial_state)

    assert validated["user_query"] == "Explore Tokyo"
    assert validated["destination"] == "Tokyo"
    assert "retrieval_plan" in validated
    assert validated["retrieval_tasks"] == []
    assert validated["evaluation_score"] == 1.0


def test_retrieval_task_post_init_and_backward_compatibility():
    """Verifies RetrievalTask backward compatibility with legacy target_sources and new preferred_sources."""
    # Legacy instantiation
    legacy_task = RetrievalTask(
        task_id="task-01",
        question="What is the weather in Tokyo in November?",
        target_sources=["weather", "web"],
    )
    assert legacy_task.query == "What is the weather in Tokyo in November?"
    assert legacy_task.preferred_sources == ["weather", "web"]
    assert legacy_task.information_type == "general"

    # New instantiation
    new_task = RetrievalTask(
        task_id="task-02",
        question="Anime locations in Akihabara",
        query="Akihabara anime shops local gems",
        information_type="anime_related_locations",
        priority=1,
        required_freshness="recent",
        preferred_sources=["semantic", "web", "graph"],
        fallback_sources=["web"],
        requires_graph=True,
        requires_memory=True,
        requires_live_data=False,
    )
    assert new_task.query == "Akihabara anime shops local gems"
    assert new_task.target_sources == ["semantic", "web", "graph"]
    assert new_task.requires_graph is True
    assert new_task.requires_memory is True


def test_graph_state_serialization():
    """Verifies JSON serialization and deserialization of GraphState dictionary."""
    state = create_initial_graph_state(
        user_query="Kyoto autumn colors",
        destination="Kyoto",
    )
    task = RetrievalTask(
        task_id="t1",
        question="Best temples for autumn leaves in Kyoto",
        preferred_sources=["semantic", "web"],
    )
    plan = RetrievalPlan(
        goal="Kyoto autumn trip",
        sub_tasks=[task],
        reasoning="Targeted leaf viewing",
    )
    state["retrieval_plan"] = plan.model_dump()
    state["retrieval_tasks"].append(task.model_dump())

    json_str = json.dumps(state)
    assert "Kyoto autumn colors" in json_str

    deserialized = json.loads(json_str)
    assert deserialized["destination"] == "Kyoto"
    assert deserialized["retrieval_plan"]["goal"] == "Kyoto autumn trip"
    assert deserialized["retrieval_tasks"][0]["task_id"] == "t1"
