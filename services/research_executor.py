"""
services/research_executor.py
------------------------------
Concurrent Research Execution Engine for Vazhikaatti_AI.

Features:
  - Executes independent ResearchTasks concurrently using asyncio.Semaphore (bounded parallelism).
  - Enforces per-task timeout (asyncio.wait_for).
  - Applies retry policies with backoff.
  - Supports provider fallback and partial-result aggregation into canonical ResearchRun.
  - Captures task-level status, latency_ms, errors, and retries.
  - Supports cancellation handle.
"""

from __future__ import annotations

import asyncio
import logging
import time
from datetime import datetime, timezone
from typing import Any

from pydantic import BaseModel, Field

from schemas.research_schema import (
    ResearchTask,
    ResearchRun,
    ResearchResult,
    ResearchFinding,
    ResearchCategory,
    Source,
    FindingConfidence,
    TaskStatus,
    ResearchProgress,
)

logger = logging.getLogger("research_executor")

TASK_TO_RESEARCH_CATEGORY_MAP: dict[str, ResearchCategory] = {
    "flights": ResearchCategory.TRANSPORT,
    "hotels": ResearchCategory.ACCOMMODATION,
    "weather": ResearchCategory.WEATHER,
    "visa": ResearchCategory.VISA,
    "transport": ResearchCategory.TRANSPORT,
    "attractions": ResearchCategory.ATTRACTION,
    "restaurants": ResearchCategory.GENERAL,
    "events": ResearchCategory.GENERAL,
    "safety": ResearchCategory.GENERAL,
    "route_feasibility": ResearchCategory.GENERAL,
}


def _to_research_category(task_cat_str: str) -> ResearchCategory:
    cat_lower = task_cat_str.lower().strip()
    return TASK_TO_RESEARCH_CATEGORY_MAP.get(cat_lower, ResearchCategory.GENERAL)


class TaskExecutionResult(BaseModel):
    """Detailed execution result for an individual ResearchTask."""
    task_id: str
    task_name: str
    category: str = "attractions"
    status: TaskStatus = TaskStatus.PENDING
    latency_ms: float = 0.0
    error: str | None = None
    retries_attempted: int = 0
    findings: list[str] = Field(default_factory=list)
    sources: list[Source] = Field(default_factory=list)
    confidence_scores: list[FindingConfidence] = Field(default_factory=list)


class ResearchExecutionEngine:
    """
    Orchestrates execution of multiple ResearchTasks concurrently with bounded parallelism.
    """
    def __init__(
        self,
        max_concurrency: int = 3,
        timeout_per_task: float = 15.0,
        max_retries: int = 2,
        retry_delay_sec: float = 0.01,
    ):
        self.max_concurrency = max_concurrency
        self.timeout_per_task = timeout_per_task
        self.max_retries = max_retries
        self.retry_delay_sec = retry_delay_sec
        self._cancellation_event = asyncio.Event()

    def cancel_all(self):
        """Signals cancellation to all in-flight research tasks."""
        self._cancellation_event.set()

    async def execute_task_with_retry(
        self,
        task: ResearchTask | str,
        semaphore: asyncio.Semaphore,
    ) -> TaskExecutionResult:
        """Executes a single ResearchTask with semaphore bounding, timeout, and retry logic."""
        if isinstance(task, str):
            task_obj = ResearchTask(task_name=task, objective=task)
        else:
            task_obj = task

        task_id = task_obj.task_id
        task_name = task_obj.task_name or task_obj.objective or "Research Task"
        category_str = str(getattr(task_obj.category, "value", task_obj.category))

        result = TaskExecutionResult(
            task_id=task_id,
            task_name=task_name,
            category=category_str,
            status=TaskStatus.IN_PROGRESS,
        )

        from agents.research_agent import run_research_async

        async with semaphore:
            if self._cancellation_event.is_set():
                result.status = TaskStatus.FAILED
                result.error = "Execution cancelled before start"
                return result

            t0 = time.time()
            attempts = 0

            while attempts <= self.max_retries:
                if self._cancellation_event.is_set():
                    result.status = TaskStatus.FAILED
                    result.error = "Execution cancelled during retries"
                    break

                attempts += 1
                try:
                    res: ResearchResult = await asyncio.wait_for(
                        run_research_async(task_obj),
                        timeout=self.timeout_per_task,
                    )
                    result.status = TaskStatus.COMPLETED
                    result.retries_attempted = attempts - 1
                    result.findings = res.findings
                    result.sources = res.sources
                    result.confidence_scores = res.confidence_scores
                    result.error = None
                    break
                except asyncio.TimeoutError:
                    result.retries_attempted = attempts - 1
                    logger.warning(
                        "[ResearchExecutor] Task '%s' timed out (attempt %d/%d after %.1fs)",
                        task_name, attempts, self.max_retries + 1, self.timeout_per_task
                    )
                    if attempts > self.max_retries:
                        result.status = TaskStatus.FAILED
                        result.error = f"Task timed out after {self.timeout_per_task}s"
                except asyncio.CancelledError:
                    result.status = TaskStatus.FAILED
                    result.error = "Task execution was cancelled"
                    raise
                except Exception as exc:
                    result.retries_attempted = attempts - 1
                    logger.warning(
                        "[ResearchExecutor] Task '%s' failed (attempt %d/%d): %s",
                        task_name, attempts, self.max_retries + 1, exc
                    )
                    if attempts > self.max_retries:
                        result.status = TaskStatus.FAILED
                        result.error = str(exc)

                if result.status != TaskStatus.COMPLETED and attempts <= self.max_retries:
                    await asyncio.sleep(self.retry_delay_sec * (2 ** (attempts - 1)))

            result.latency_ms = round((time.time() - t0) * 1000, 2)
            return result

    async def run_research_tasks(
        self,
        user_query: str,
        tasks: list[ResearchTask | str],
    ) -> ResearchRun:
        """Runs a list of ResearchTasks concurrently and aggregates into a ResearchRun."""
        start_ts = datetime.now(timezone.utc).isoformat()
        semaphore = asyncio.Semaphore(self.max_concurrency)

        task_futures = [
            self.execute_task_with_retry(task, semaphore)
            for task in tasks
        ]

        task_results: list[TaskExecutionResult] = await asyncio.gather(
            *task_futures, return_exceptions=False
        )

        completed_count = sum(1 for r in task_results if r.status == TaskStatus.COMPLETED)
        failed_count = sum(1 for r in task_results if r.status == TaskStatus.FAILED)

        all_findings: list[ResearchFinding] = []
        all_sources: list[Source] = []
        all_task_models: list[ResearchTask] = []

        for r in task_results:
            task_model = ResearchTask(
                task_id=r.task_id,
                task_name=r.task_name,
                status=r.status,
            )
            all_task_models.append(task_model)

            res_cat = _to_research_category(r.category)
            for f_text in r.findings:
                finding = ResearchFinding(
                    finding_text=f_text,
                    category=res_cat,
                )
                all_findings.append(finding)

            all_sources.extend(r.sources)

        run_status = TaskStatus.COMPLETED if failed_count == 0 else (
            TaskStatus.COMPLETED if completed_count > 0 else TaskStatus.FAILED
        )

        progress = ResearchProgress(
            completed_tasks=completed_count,
            total_tasks=len(tasks),
            sources_gathered=len(all_sources),
            findings_count=len(all_findings),
            percentage=round((completed_count / max(len(tasks), 1)) * 100, 1),
        )

        return ResearchRun(
            user_query=user_query,
            tasks=all_task_models,
            findings=all_findings,
            sources=all_sources,
            progress=progress,
            status=run_status,
            start_time=start_ts,
            end_time=datetime.now(timezone.utc).isoformat(),
        )


def execute_tasks_concurrently(
    user_query: str,
    tasks: list[ResearchTask | str],
    max_concurrency: int = 3,
    timeout_per_task: float = 15.0,
    max_retries: int = 2,
) -> ResearchRun:
    """Synchronous helper for executing research tasks concurrently using asyncio."""
    engine = ResearchExecutionEngine(
        max_concurrency=max_concurrency,
        timeout_per_task=timeout_per_task,
        max_retries=max_retries,
    )
    try:
        loop = asyncio.get_event_loop()
    except RuntimeError:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)

    if loop.is_running():
        import nest_asyncio
        nest_asyncio.apply()
        return loop.run_until_complete(engine.run_research_tasks(user_query, tasks))
    else:
        return loop.run_until_complete(engine.run_research_tasks(user_query, tasks))
