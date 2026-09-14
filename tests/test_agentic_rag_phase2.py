"""
tests/test_agentic_rag_phase2.py
---------------------------------
Unit test suite for Phase 2 Agentic RAG components:
- Retrieval Planner
- Retrieval Router
- Query Transformer
- Adaptive Retriever
"""

import pytest
from agents.retrieval_planner import create_retrieval_plan, RetrievalPlan
from agents.retrieval_router import route_and_execute_retrieval
from agents.query_transformer import transform_query, QueryExpansions
from agents.adaptive_retriever import evaluate_evidence_sufficiency


def test_query_transformer():
    exp = transform_query("Best places to visit in Japan in November")
    assert isinstance(exp, QueryExpansions)
    assert exp.original_query == "Best places to visit in Japan in November"
    assert "Japan" in exp.semantic_query
    assert "japan" in exp.keyword_query
    assert "2026" in exp.web_query
    assert exp.graph_query == "Japan"


def test_retrieval_planner():
    plan = create_retrieval_plan("Plan a 5-day budget trip to Tokyo", user_constraints={"budget": 100000})
    assert isinstance(plan, RetrievalPlan)
    assert len(plan.sub_tasks) >= 2
    assert any("semantic" in t.target_sources or "web" in t.target_sources for t in plan.sub_tasks)


def test_retrieval_router_weather_and_maps():
    res = route_and_execute_retrieval(
        task_id="t-01",
        question="Tokyo",
        target_sources=["weather", "maps"],
    )
    assert res["task_id"] == "t-01"
    assert len(res["results"]) >= 1
    types = [r["source_type"] for r in res["results"]]
    assert "weather_api" in types or "maps_api" in types


def test_adaptive_retriever():
    # Empty evidence should trigger adaptive retry expansion
    sufficient, items = evaluate_evidence_sufficiency(
        query="Tokyo ramen places",
        evidence_items=[],
        attempt=1,
        max_attempts=2,
    )
    assert isinstance(sufficient, bool)
    assert isinstance(items, list)
