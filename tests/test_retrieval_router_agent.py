"""
tests/test_retrieval_router_agent.py
-------------------------------------
Unit tests covering the Retrieval Router Agent/Service in Vazhikaatti_AI.
"""

import pytest
from unittest.mock import MagicMock, patch

from agents.retrieval_router import (
    route_and_execute_retrieval,
    execute_single_source,
    execute_retrieval_plan_parallel,
    registry,
)
from schemas.state import RetrievalTask, RetrievalPlan


def test_vector_retrieval_routing():
    """Tests routing a task to Chroma vector retrieval."""
    task = RetrievalTask(
        task_id="t-vector",
        question="Tokyo hotel options near Shinjuku",
        preferred_sources=["vector"],
    )
    result = route_and_execute_retrieval(task=task)

    assert result["task_id"] == "t-vector"
    assert "vector" in result["executed_sources"]
    assert len(result["provenance_records"]) >= 1
    prov = result["provenance_records"][0]
    assert prov["source"] == "vector"
    assert prov["retrieval_method"] == "dense_similarity_search"
    assert isinstance(prov["latency_ms"], float)


def test_hybrid_retrieval_routing():
    """Tests routing a task to hybrid retrieval (BM25 + Dense + Rerank)."""
    task = RetrievalTask(
        task_id="t-hybrid",
        question="Kyoto temples and autumn leaves schedule",
        preferred_sources=["hybrid"],
    )
    result = route_and_execute_retrieval(task=task)

    assert result["task_id"] == "t-hybrid"
    assert "hybrid" in result["executed_sources"]
    prov = result["provenance_records"][0]
    assert prov["source"] == "hybrid"
    assert prov["retrieval_method"] == "bm25_dense_rrf_crossencoder"


def test_graph_retrieval_routing():
    """Tests routing a task to NetworkX travel graph retrieval."""
    task = RetrievalTask(
        task_id="t-graph",
        question="Attractions near Akihabara",
        preferred_sources=["graph"],
    )
    result = route_and_execute_retrieval(task=task)

    assert result["task_id"] == "t-graph"
    assert "graph" in result["executed_sources"]
    prov = result["provenance_records"][0]
    assert prov["source"] == "graph"
    assert prov["retrieval_method"] == "networkx_multi_hop_traversal"


def test_web_retrieval_routing():
    """Tests routing a task to provider-agnostic web search."""
    task = RetrievalTask(
        task_id="t-web",
        question="Japan Rail Pass price update 2026",
        preferred_sources=["web"],
    )
    result = route_and_execute_retrieval(task=task)

    assert result["task_id"] == "t-web"
    assert "web" in result["executed_sources"]
    prov = result["provenance_records"][0]
    assert prov["source"] == "web"
    assert prov["retrieval_method"] == "provider_agnostic_web_search"


def test_weather_retrieval_routing():
    """Tests routing a task to real-time weather API."""
    task = RetrievalTask(
        task_id="t-weather",
        question="Tokyo weather forecast for November",
        preferred_sources=["weather"],
    )
    result = route_and_execute_retrieval(task=task)

    assert result["task_id"] == "t-weather"
    assert "weather" in result["executed_sources"]
    prov = result["provenance_records"][0]
    assert prov["source"] == "weather"
    assert prov["retrieval_method"] == "open_meteo_weather_api"
    assert len(result["results"]) > 0


def test_maps_retrieval_routing():
    """Tests routing a task to maps geocoding API."""
    task = RetrievalTask(
        task_id="t-maps",
        question="Shinjuku Station Tokyo",
        preferred_sources=["maps"],
    )
    result = route_and_execute_retrieval(task=task)

    assert result["task_id"] == "t-maps"
    assert "maps" in result["executed_sources"]
    prov = result["provenance_records"][0]
    assert prov["source"] == "maps"
    assert prov["retrieval_method"] == "maps_geocoding_api"
    assert len(result["results"]) > 0


def test_fallback_behavior_when_primary_fails():
    """Tests that when preferred source yields 0 results or errors out, fallback source executes."""
    task = RetrievalTask(
        task_id="t-fallback",
        question="Hidden spots in Nara",
        preferred_sources=["non_existent_backend"],
        fallback_sources=["weather"],
    )
    result = route_and_execute_retrieval(task=task)

    assert "non_existent_backend" in result["executed_sources"]
    assert "weather" in result["executed_sources"]
    assert len(result["provenance_records"]) == 2
    assert result["provenance_records"][0]["errors"] is not None
    assert result["provenance_records"][1]["source"] == "weather"


def test_unknown_retrieval_type():
    """Tests graceful error recording without throwing exception when an unknown retrieval type is requested."""
    results, prov = execute_single_source(source="unknown_backend_xyz", query="test query")

    assert results == []
    assert prov["source"] == "unknown_backend_xyz"
    assert prov["retrieval_method"] == "unknown"
    assert prov["result_count"] == 0
    assert "Unknown retrieval backend" in prov["errors"]


def test_parallel_execution_of_plan():
    """Tests parallel execution of multiple retrieval tasks in a RetrievalPlan."""
    t1 = RetrievalTask(task_id="t1", question="Tokyo weather", preferred_sources=["weather"])
    t2 = RetrievalTask(task_id="t2", question="Kyoto maps", preferred_sources=["maps"])
    plan = RetrievalPlan(goal="Parallel test plan", sub_tasks=[t1, t2])

    parallel_results = execute_retrieval_plan_parallel(plan, max_workers=2)

    assert len(parallel_results) == 2
    task_ids = [r["task_id"] for r in parallel_results]
    assert "t1" in task_ids
    assert "t2" in task_ids
