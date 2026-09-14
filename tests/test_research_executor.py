"""
tests/test_research_executor.py
---------------------------------
Unit test suite for Vazhikaatti_AI Concurrent Research Execution Engine.
"""

import asyncio
import time
import pytest
from unittest.mock import AsyncMock, patch, MagicMock

from schemas.research_schema import (
    ResearchTask,
    ResearchRun,
    ResearchResult,
    Source,
    FindingConfidence,
    TaskStatus,
    TaskCategory,
)
from services.research_executor import (
    ResearchExecutionEngine,
    execute_tasks_concurrently,
    TaskExecutionResult,
)


@pytest.mark.asyncio
async def test_all_tasks_succeed_concurrently():
    """Tests concurrent execution when all research tasks succeed."""
    tasks = [
        ResearchTask(task_name="Flight Search", category=TaskCategory.FLIGHTS),
        ResearchTask(task_name="Hotel Search", category=TaskCategory.HOTELS),
        ResearchTask(task_name="Attractions Search", category=TaskCategory.ATTRACTIONS),
    ]

    mock_result = ResearchResult(
        findings=["Sample research finding"],
        sources=[Source(title="Sample Source", url="https://example.com")],
        confidence_scores=[FindingConfidence(finding="Sample research finding", category="general")],
    )

    with patch("agents.research_agent.run_research_async", new_callable=AsyncMock) as mock_run:
        mock_run.return_value = mock_result

        engine = ResearchExecutionEngine(max_concurrency=3, timeout_per_task=5.0, max_retries=1)
        run: ResearchRun = await engine.run_research_tasks("Trip to Goa", tasks)

        assert run.status == TaskStatus.COMPLETED
        assert run.progress.completed_tasks == 3
        assert run.progress.total_tasks == 3
        assert len(run.findings) == 3
        assert len(run.sources) == 3
        assert mock_run.call_count == 3


@pytest.mark.asyncio
async def test_partial_task_failure():
    """Tests that run continues and aggregates partial results when an individual task fails."""
    tasks = [
        ResearchTask(task_name="Flights Task", category=TaskCategory.FLIGHTS),
        ResearchTask(task_name="Hotels Task", category=TaskCategory.HOTELS),
        ResearchTask(task_name="Weather Task", category=TaskCategory.WEATHER),
        ResearchTask(task_name="Visa Task", category=TaskCategory.VISA),
    ]

    async def mock_research_side_effect(task):
        task_name = task.task_name if hasattr(task, "task_name") else str(task)
        if "Weather" in task_name:
            raise RuntimeError("Weather API Service Unavailable")
        return ResearchResult(
            findings=[f"Findings for {task_name}"],
            sources=[Source(title=f"Source for {task_name}", url=f"https://example.com/{task_name}")],
        )

    with patch("agents.research_agent.run_research_async", side_effect=mock_research_side_effect):
        engine = ResearchExecutionEngine(max_concurrency=4, timeout_per_task=5.0, max_retries=1, retry_delay_sec=0.01)
        run: ResearchRun = await engine.run_research_tasks("Trip to Europe", tasks)

        # Overall run completes with partial results
        assert run.status == TaskStatus.COMPLETED
        assert run.progress.completed_tasks == 3
        assert run.progress.total_tasks == 4
        assert len(run.findings) == 3
        assert any("Weather" not in f.finding_text for f in run.findings)

        # Weather task marked as FAILED in task results
        weather_task = next(t for t in run.tasks if "Weather" in t.task_name)
        assert weather_task.status == TaskStatus.FAILED


@pytest.mark.asyncio
async def test_per_task_timeout():
    """Tests that slow tasks timing out do not block remaining tasks."""
    tasks = [
        ResearchTask(task_name="Fast Task 1", category=TaskCategory.ATTRACTIONS),
        ResearchTask(task_name="Slow Task Timeout", category=TaskCategory.WEATHER),
        ResearchTask(task_name="Fast Task 2", category=TaskCategory.HOTELS),
    ]

    async def mock_research_timeout_effect(task):
        task_name = task.task_name if hasattr(task, "task_name") else str(task)
        if "Slow Task" in task_name:
            await asyncio.sleep(2.0)  # Exceeds 0.2s timeout
        return ResearchResult(
            findings=[f"Finding for {task_name}"],
            sources=[Source(title="Fast Source", url="https://example.com")],
        )

    with patch("agents.research_agent.run_research_async", side_effect=mock_research_timeout_effect):
        engine = ResearchExecutionEngine(max_concurrency=3, timeout_per_task=0.2, max_retries=0)
        run: ResearchRun = await engine.run_research_tasks("Fast vs Slow Test", tasks)

        assert run.progress.completed_tasks == 2
        assert run.progress.total_tasks == 3

        timeout_task = next(t for t in run.tasks if "Slow Task" in t.task_name)
        assert timeout_task.status == TaskStatus.FAILED


@pytest.mark.asyncio
async def test_task_retries():
    """Tests automatic retry logic with exponential backoff on transient errors."""
    task = ResearchTask(task_name="Flaky Task", category=TaskCategory.TRANSPORT)
    attempts_tracker = {"count": 0}

    async def mock_flaky_research(task):
        attempts_tracker["count"] += 1
        if attempts_tracker["count"] < 3:
            raise ConnectionResetError("Transient network glitch")
        return ResearchResult(findings=["Flaky task succeeded after retry"], sources=[])

    with patch("agents.research_agent.run_research_async", side_effect=mock_flaky_research):
        engine = ResearchExecutionEngine(max_concurrency=1, timeout_per_task=5.0, max_retries=3, retry_delay_sec=0.01)
        semaphore = asyncio.Semaphore(1)
        res: TaskExecutionResult = await engine.execute_task_with_retry(task, semaphore)

        assert res.status == TaskStatus.COMPLETED
        assert res.retries_attempted == 2
        assert len(res.findings) == 1
        assert attempts_tracker["count"] == 3


@pytest.mark.asyncio
async def test_concurrency_limit_bounding():
    """Tests that active concurrent executions never exceed max_concurrency."""
    tasks = [ResearchTask(task_name=f"Task {i}", category=TaskCategory.ATTRACTIONS) for i in range(6)]
    active_count = 0
    max_active_observed = 0

    async def mock_bounded_research(task):
        nonlocal active_count, max_active_observed
        active_count += 1
        if active_count > max_active_observed:
            max_active_observed = active_count
        await asyncio.sleep(0.05)
        active_count -= 1
        return ResearchResult(findings=["Done"], sources=[])

    with patch("agents.research_agent.run_research_async", side_effect=mock_bounded_research):
        max_concurrency_cap = 2
        engine = ResearchExecutionEngine(max_concurrency=max_concurrency_cap, timeout_per_task=5.0, max_retries=0)
        run = await engine.run_research_tasks("Concurrency Bounding Test", tasks)

        assert run.status == TaskStatus.COMPLETED
        assert run.progress.completed_tasks == 6
        assert max_active_observed <= max_concurrency_cap


@pytest.mark.asyncio
async def test_provider_fallback_on_failure():
    """Tests that primary search provider failure gracefully falls back to secondary provider."""
    from services.search_provider import CompositeSearchEngine, BaseSearchProvider, SearchResponse, SearchResult

    class MockFailingPrimaryProvider(BaseSearchProvider):
        def __init__(self): super().__init__(name="PrimaryProvider")
        def _execute_search(self, query: str, topic: str = "general", max_results: int = 5):
            raise RuntimeError("Primary Tavily API limit exceeded")
        def _normalize_results(self, raw_data, query: str): return []

    class MockBackupProvider(BaseSearchProvider):
        def __init__(self): super().__init__(name="BackupProvider")
        def _execute_search(self, query: str, topic: str = "general", max_results: int = 5):
            return {"results": [{"title": "Backup Result", "url": "https://backup.com", "content": "Backup snippet"}]}
        def _normalize_results(self, raw_data, query: str):
            src = Source(title="Backup Result", url="https://backup.com", content="Backup snippet")
            return [SearchResult(source=src, snippet="Backup snippet")]

    engine = CompositeSearchEngine(providers=[MockFailingPrimaryProvider(), MockBackupProvider()])
    response = engine.search("Search fallback query")

    assert response.status == "partial"
    assert len(response.results) == 1
    assert response.results[0].source.url == "https://backup.com"


def test_sync_execute_tasks_concurrently_wrapper():
    """Tests synchronous helper wrapper execute_tasks_concurrently."""
    tasks = [ResearchTask(task_name="Sync Task", category=TaskCategory.ATTRACTIONS)]
    mock_res = ResearchResult(findings=["Sync finding"], sources=[Source(title="Sync src", url="https://sync.com")])

    with patch("agents.research_agent.run_research_async", new_callable=AsyncMock) as mock_run:
        mock_run.return_value = mock_res
        run = execute_tasks_concurrently("Sync test", tasks, max_concurrency=2)

        assert run.status == TaskStatus.COMPLETED
        assert run.progress.completed_tasks == 1
        assert len(run.findings) == 1

