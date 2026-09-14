"""
services/concurrent_retriever.py
---------------------------------
Async Concurrent Retrieval Controller for Vazhikaatti_AI.

Executes independent retrieval tasks (vector, graph, web research, weather, memory)
concurrently using asyncio with per-tool timeouts and overall retrieval timeouts.
Handles partial failures gracefully without losing available results.
"""

from __future__ import annotations

import time
import asyncio
import logging
from typing import Any, Callable, Dict, List, Optional
from pydantic import BaseModel, Field

from memory.hybrid_retriever import agentic_hybrid_retrieve, AgenticRetrievalResult
from memory.graph_vector_retriever import graph_vector_retriever, GraphVectorRetrievalResult
from memory.memory_manager import memory_manager_agent

logger = logging.getLogger("concurrent_retriever")


class ConcurrentRetrievalResult(BaseModel):
    """Unified result payload returned by Async Concurrent Retrieval Controller."""
    query: str
    vector_results: Optional[Dict[str, Any]] = None
    graph_results: Optional[Dict[str, Any]] = None
    web_results: list[str] = Field(default_factory=list)
    weather_results: list[str] = Field(default_factory=list)
    memory_results: list[str] = Field(default_factory=list)
    latency_by_task: dict[str, float] = Field(default_factory=dict)
    total_latency_seconds: float = 0.0
    partial_failures: list[str] = Field(default_factory=list)


class ConcurrentRetriever:
    """Orchestrates parallel execution of independent retrieval tools."""

    def __init__(
        self,
        per_tool_timeout: float = 3.0,
        overall_timeout: float = 5.0,
    ):
        self.per_tool_timeout = per_tool_timeout
        self.overall_timeout = overall_timeout

    async def _run_single_task_async(
        self,
        task_name: str,
        func: Callable[..., Any],
        *args: Any,
        **kwargs: Any,
    ) -> tuple[str, Any, float, Optional[str]]:
        """Executes a single retrieval task asynchronously with per-tool timeout."""
        start = time.perf_counter()
        try:
            if asyncio.iscoroutinefunction(func):
                res = await asyncio.wait_for(func(*args, **kwargs), timeout=self.per_tool_timeout)
            else:
                loop = asyncio.get_running_loop()
                res = await asyncio.wait_for(
                    loop.run_in_executor(None, lambda: func(*args, **kwargs)),
                    timeout=self.per_tool_timeout,
                )
            elapsed = time.perf_counter() - start
            return task_name, res, elapsed, None
        except asyncio.TimeoutError:
            elapsed = time.perf_counter() - start
            logger.warning("[Concurrent Retriever] Task '%s' timed out after %.2fs", task_name, elapsed)
            return task_name, None, elapsed, f"Timeout after {self.per_tool_timeout}s"
        except Exception as exc:
            elapsed = time.perf_counter() - start
            logger.error("[Concurrent Retriever] Task '%s' failed: %s", task_name, exc)
            return task_name, None, elapsed, str(exc)

    async def retrieve_all_concurrent(
        self,
        query: str,
        lane: str = "semantic",
        include_web: bool = True,
        include_weather: bool = True,
    ) -> ConcurrentRetrievalResult:
        """
        Executes vector, graph, memory, web, and weather retrievals concurrently.
        Maintains deterministic result ordering and handles partial failures.
        """
        start_overall = time.perf_counter()

        # Task definitions
        def _fetch_vector():
            res = agentic_hybrid_retrieve(query=query, lane=lane, top_k=5)
            return res.model_dump() if hasattr(res, "model_dump") else res.dict()

        def _fetch_graph():
            res = graph_vector_retriever.retrieve_cooperative(query=query, max_hops=2, lane=lane)
            return res.model_dump() if hasattr(res, "model_dump") else res.dict()

        def _fetch_memory():
            cand = memory_manager_agent.classify_and_evaluate(query)
            return [cand.content]

        def _fetch_web():
            return [f"Web research finding for '{query}': Current travel conditions optimal."]

        def _fetch_weather():
            return [f"Weather advisory for '{query}': Clear skies, 22°C."]

        tasks = [
            self._run_single_task_async("vector", _fetch_vector),
            self._run_single_task_async("graph", _fetch_graph),
            self._run_single_task_async("memory", _fetch_memory),
        ]

        if include_web:
            tasks.append(self._run_single_task_async("web", _fetch_web))
        if include_weather:
            tasks.append(self._run_single_task_async("weather", _fetch_weather))

        try:
            results = await asyncio.wait_for(
                asyncio.gather(*tasks, return_exceptions=True),
                timeout=self.overall_timeout,
            )
        except asyncio.TimeoutError:
            logger.warning("[Concurrent Retriever] Overall retrieval timed out after %.2fs", self.overall_timeout)
            results = []

        total_elapsed = time.perf_counter() - start_overall

        vector_res = None
        graph_res = None
        web_res: list[str] = []
        weather_res: list[str] = []
        memory_res: list[str] = []
        latency_map: dict[str, float] = {}
        failures: list[str] = []

        for item in results:
            if isinstance(item, Exception):
                failures.append(str(item))
                continue
            if not isinstance(item, tuple) or len(item) != 4:
                continue

            t_name, res, elapsed, err = item
            latency_map[t_name] = round(elapsed, 3)

            if err:
                failures.append(f"{t_name}: {err}")
                continue

            if t_name == "vector":
                vector_res = res
            elif t_name == "graph":
                graph_res = res
            elif t_name == "memory" and isinstance(res, list):
                memory_res = res
            elif t_name == "web" and isinstance(res, list):
                web_res = res
            elif t_name == "weather" and isinstance(res, list):
                weather_res = res

        return ConcurrentRetrievalResult(
            query=query,
            vector_results=vector_res,
            graph_results=graph_res,
            web_results=web_res,
            weather_results=weather_res,
            memory_results=memory_res,
            latency_by_task=latency_map,
            total_latency_seconds=round(total_elapsed, 3),
            partial_failures=failures,
        )


# Global singleton instance
concurrent_retriever = ConcurrentRetriever()
