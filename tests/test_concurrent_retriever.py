"""
tests/test_concurrent_retriever.py
-----------------------------------
Unit tests for Async Concurrent Retrieval Controller in Vazhikaatti_AI.
"""

import time
import asyncio
import pytest
from services.concurrent_retriever import ConcurrentRetriever, ConcurrentRetrievalResult


@pytest.mark.asyncio
async def test_concurrent_retrieval_success():
    """Tests parallel execution of vector, graph, web, weather, and memory retrievers."""
    retriever = ConcurrentRetriever(per_tool_timeout=2.0, overall_timeout=3.0)
    res = await retriever.retrieve_all_concurrent(query="Tokyo hidden gems", lane="semantic")

    assert isinstance(res, ConcurrentRetrievalResult)
    assert res.query == "Tokyo hidden gems"
    assert res.vector_results is not None
    assert res.graph_results is not None
    assert len(res.web_results) >= 1
    assert len(res.weather_results) >= 1
    assert len(res.memory_results) >= 1
    assert res.total_latency_seconds < 3.0
    assert "vector" in res.latency_by_task


@pytest.mark.asyncio
async def test_partial_failure_handling():
    """Tests that a failing retriever task is captured in partial_failures without aborting the rest."""
    retriever = ConcurrentRetriever(per_tool_timeout=0.1, overall_timeout=2.0)

    # Slow function simulating timeout
    def slow_tool():
        time.sleep(0.3)
        return ["slow_data"]

    t_name, res, elapsed, err = await retriever._run_single_task_async("slow_task", slow_tool)

    assert res is None
    assert err is not None
    assert "Timeout" in err
