"""
agents/retrieval_router.py
--------------------------
Agentic Retrieval Router Agent/Service for Vazhikaatti_AI.

Routes RetrievalTasks to specialized, pre-existing retrieval mechanisms:
- Memory (semantic, episodic, procedural)
- Vector / Chroma dense retrieval
- BM25 sparse retrieval
- Hybrid retrieval
- Graph retrieval (TravelGraphStore)
- Web & News Search (SearchProvider / Tavily)
- Maps API
- Weather API
- Domain Tools

Preserves full provenance metadata (source, query, timestamp, method, count, latency_ms, errors).
Supports fallback sources, deterministic execution, and parallel task execution.
"""

from __future__ import annotations

import logging
import time
from abc import ABC, abstractmethod
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional, Union

from langchain_core.documents import Document

from schemas.state import RetrievalTask, RetrievalPlan
from memory.rag_memory import retrieve_memory
from memory.vector_store import get_lane
from memory.hybrid_retriever import hybrid_retrieve
from memory.graph_store import graph_store
from tools.weather_tool import get_weather
from tools.maps_tool import maps_tool
from services.search_provider import default_search_engine

logger = logging.getLogger("retrieval_router")


# ============================================================================
# 1. PROVENANCE & RESULT DATA STRUCTURES
# ============================================================================

def create_provenance_record(
    source: str,
    query: str,
    retrieval_method: str,
    result_count: int,
    latency_ms: float,
    errors: Optional[str] = None,
) -> dict[str, Any]:
    """Helper to record standardized provenance metadata for a retrieval attempt."""
    return {
        "source": source,
        "query": query,
        "timestamp": datetime.now(tz=timezone.utc).isoformat(),
        "retrieval_method": retrieval_method,
        "result_count": result_count,
        "latency_ms": round(latency_ms, 2),
        "errors": errors,
    }


# ============================================================================
# 2. ABSTRACT BACKEND INTERFACE & REGISTRY
# ============================================================================

class BaseRetrievalBackend(ABC):
    """Abstract Base Class for retrieval backends."""

    def __init__(self, name: str):
        self.name = name

    @abstractmethod
    def execute(self, query: str, k: int = 5) -> tuple[list[dict[str, Any]], str]:
        """
        Executes query against backend.

        Returns:
            (results_list, retrieval_method_name)
        """
        pass


class SemanticMemoryBackend(BaseRetrievalBackend):
    def __init__(self):
        super().__init__("semantic")

    def execute(self, query: str, k: int = 5) -> tuple[list[dict[str, Any]], str]:
        docs = retrieve_memory(query=query, lane="semantic", k=k)
        results = [
            {
                "content": doc.page_content,
                "source_type": "vector_memory",
                "lane": "semantic",
                "confidence": 0.85,
                "metadata": doc.metadata or {},
            }
            for doc in docs
        ]
        return results, "semantic_memory_hybrid"


class EpisodicMemoryBackend(BaseRetrievalBackend):
    def __init__(self):
        super().__init__("episodic")

    def execute(self, query: str, k: int = 5) -> tuple[list[dict[str, Any]], str]:
        docs = retrieve_memory(query=query, lane="episodic", k=k)
        results = [
            {
                "content": doc.page_content,
                "source_type": "episodic_memory",
                "lane": "episodic",
                "confidence": 0.80,
                "metadata": doc.metadata or {},
            }
            for doc in docs
        ]
        return results, "episodic_memory_hybrid"


class ProceduralMemoryBackend(BaseRetrievalBackend):
    def __init__(self):
        super().__init__("procedural")

    def execute(self, query: str, k: int = 5) -> tuple[list[dict[str, Any]], str]:
        docs = retrieve_memory(query=query, lane="procedural", k=k)
        results = [
            {
                "content": doc.page_content,
                "source_type": "procedural_memory",
                "lane": "procedural",
                "confidence": 0.90,
                "metadata": doc.metadata or {},
            }
            for doc in docs
        ]
        return results, "procedural_memory_hybrid"


class VectorRetrievalBackend(BaseRetrievalBackend):
    def __init__(self):
        super().__init__("vector")

    def execute(self, query: str, k: int = 5) -> tuple[list[dict[str, Any]], str]:
        store = get_lane("semantic")
        docs = store.similarity_search(query, k=k)
        results = [
            {
                "content": doc.page_content,
                "source_type": "chroma_vector_db",
                "lane": "semantic",
                "confidence": 0.85,
                "metadata": doc.metadata or {},
            }
            for doc in docs
        ]
        return results, "dense_similarity_search"


class BM25RetrievalBackend(BaseRetrievalBackend):
    def __init__(self):
        super().__init__("bm25")

    def execute(self, query: str, k: int = 5) -> tuple[list[dict[str, Any]], str]:
        from memory.hybrid_retriever import _get_bm25
        try:
            _ids, docs, bm25 = _get_bm25("semantic")
            tokens = query.lower().split()
            scores = bm25.get_scores(tokens).tolist()
            pairs = sorted(zip(docs, scores), key=lambda x: x[1], reverse=True)[:k]
            results = [
                {
                    "content": doc.page_content,
                    "source_type": "bm25_sparse_index",
                    "lane": "semantic",
                    "confidence": 0.80,
                    "metadata": doc.metadata or {},
                }
                for doc, score in pairs if score > 0
            ]
        except Exception:
            # Fallback to hybrid retrieve
            docs = hybrid_retrieve(query, k=k, lane="semantic")
            results = [
                {
                    "content": doc.page_content,
                    "source_type": "bm25_sparse_index",
                    "lane": "semantic",
                    "confidence": 0.80,
                    "metadata": doc.metadata or {},
                }
                for doc in docs
            ]
        return results, "bm25_sparse_search"


class HybridRetrievalBackend(BaseRetrievalBackend):
    def __init__(self):
        super().__init__("hybrid")

    def execute(self, query: str, k: int = 5) -> tuple[list[dict[str, Any]], str]:
        docs = hybrid_retrieve(query, k=k, lane="semantic")
        results = [
            {
                "content": doc.page_content,
                "source_type": "hybrid_retriever",
                "lane": "semantic",
                "confidence": 0.90,
                "metadata": doc.metadata or {},
            }
            for doc in docs
        ]
        return results, "bm25_dense_rrf_crossencoder"


class GraphRetrievalBackend(BaseRetrievalBackend):
    def __init__(self):
        super().__init__("graph")

    def execute(self, query: str, k: int = 5) -> tuple[list[dict[str, Any]], str]:
        graph_hits = graph_store.graph_multi_hop_query(query, max_hops=2)
        results = []
        if graph_hits:
            g_text = f"[GRAPH] Connected entities for '{query}': " + ", ".join(graph_hits[:10])
            results.append({
                "content": g_text,
                "source_type": "graph_store",
                "lane": "graph",
                "confidence": 0.88,
                "metadata": {"entities": graph_hits},
            })
        return results, "networkx_multi_hop_traversal"


class WebSearchBackend(BaseRetrievalBackend):
    def __init__(self):
        super().__init__("web")

    def execute(self, query: str, k: int = 5) -> tuple[list[dict[str, Any]], str]:
        response = default_search_engine.search(query=query, topic="general", max_results=k)
        results = []
        for r in response.results:
            content_snippet = f"{r.source.title}: {r.snippet}" if hasattr(r, "snippet") else str(r)
            results.append({
                "content": content_snippet,
                "source_type": "web_search",
                "lane": "web",
                "confidence": 0.85,
                "metadata": {"url": r.source.url, "title": r.source.title} if hasattr(r, "source") else {},
            })
        return results, "provider_agnostic_web_search"


class NewsSearchBackend(BaseRetrievalBackend):
    def __init__(self):
        super().__init__("news")

    def execute(self, query: str, k: int = 5) -> tuple[list[dict[str, Any]], str]:
        response = default_search_engine.search(query=query, topic="news", max_results=k)
        results = []
        for r in response.results:
            content_snippet = f"[NEWS] {r.source.title}: {r.snippet}" if hasattr(r, "snippet") else str(r)
            results.append({
                "content": content_snippet,
                "source_type": "news_search",
                "lane": "live_api",
                "confidence": 0.88,
                "metadata": {"url": r.source.url, "title": r.source.title} if hasattr(r, "source") else {},
            })
        return results, "realtime_news_search"


class MapsBackend(BaseRetrievalBackend):
    def __init__(self):
        super().__init__("maps")

    def execute(self, query: str, k: int = 5) -> tuple[list[dict[str, Any]], str]:
        geo_res = str(maps_tool.invoke({"place": query}))
        results = [{
            "content": geo_res,
            "source_type": "maps_api",
            "lane": "live_api",
            "confidence": 0.90,
            "metadata": {"place": query},
        }]
        return results, "maps_geocoding_api"


class WeatherBackend(BaseRetrievalBackend):
    def __init__(self):
        super().__init__("weather")

    def execute(self, query: str, k: int = 5) -> tuple[list[dict[str, Any]], str]:
        w_text = get_weather(query)
        results = [{
            "content": w_text,
            "source_type": "weather_api",
            "lane": "live_api",
            "confidence": 0.95,
            "metadata": {"query": query},
        }]
        return results, "open_meteo_weather_api"


class BackendRegistry:
    """Registry allowing dynamic registration of retrieval backends."""

    def __init__(self):
        self._backends: dict[str, BaseRetrievalBackend] = {}

    def register(self, key: str, backend: BaseRetrievalBackend) -> None:
        self._backends[key.lower().strip()] = backend

    def get(self, key: str) -> Optional[BaseRetrievalBackend]:
        return self._backends.get(key.lower().strip())

    def list_backends(self) -> list[str]:
        return sorted(list(self._backends.keys()))


# Instantiate global registry & register default backends
registry = BackendRegistry()
registry.register("semantic", SemanticMemoryBackend())
registry.register("episodic", EpisodicMemoryBackend())
registry.register("procedural", ProceduralMemoryBackend())
registry.register("vector", VectorRetrievalBackend())
registry.register("dense", VectorRetrievalBackend())
registry.register("bm25", BM25RetrievalBackend())
registry.register("hybrid", HybridRetrievalBackend())
registry.register("graph", GraphRetrievalBackend())
registry.register("web", WebSearchBackend())
registry.register("news", NewsSearchBackend())
registry.register("maps", MapsBackend())
registry.register("weather", WeatherBackend())


# ============================================================================
# 3. CORE ROUTING & EXECUTION SERVICE
# ============================================================================

def execute_single_source(
    source: str,
    query: str,
    k: int = 5,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """
    Executes a query against a single backend by name, capturing provenance and latency.
    Integrates query transformation to use system-specific query variants.
    """
    t0 = time.time()
    backend = registry.get(source)

    if backend is None:
        latency_ms = (time.time() - t0) * 1000.0
        err_msg = f"Unknown retrieval backend: '{source}'"
        logger.warning("[Retrieval Router] %s", err_msg)
        prov = create_provenance_record(
            source=source,
            query=query,
            retrieval_method="unknown",
            result_count=0,
            latency_ms=latency_ms,
            errors=err_msg,
        )
        return [], prov

    try:
        from agents.query_transformer import transform_retrieval_task
        transformed = transform_retrieval_task(query)
        target_variant = transformed.get_variant_for_system(source)
        exec_query = target_variant.query_text or query

        results, method_name = backend.execute(query=exec_query, k=k)
        latency_ms = (time.time() - t0) * 1000.0
        prov = create_provenance_record(
            source=source,
            query=exec_query,
            retrieval_method=method_name,
            result_count=len(results),
            latency_ms=latency_ms,
            errors=None,
        )
        # Attach provenance to each result item
        for r in results:
            r["provenance"] = prov
        return results, prov
    except Exception as exc:
        latency_ms = (time.time() - t0) * 1000.0
        err_msg = f"Backend '{source}' execution failed: {exc}"
        logger.error("[Retrieval Router] %s", err_msg)
        prov = create_provenance_record(
            source=source,
            query=query,
            retrieval_method="error",
            result_count=0,
            latency_ms=latency_ms,
            errors=err_msg,
        )
        return [], prov


def route_and_execute_retrieval(
    task_id: Optional[str] = None,
    question: Optional[str] = None,
    target_sources: Optional[list[str]] = None,
    task: Optional[Union[RetrievalTask, dict[str, Any]]] = None,
    k: int = 5,
) -> dict[str, Any]:
    """
    Routes a RetrievalTask (or target_sources list) to appropriate retrieval backends.
    Supports preferred sources, fallback sources, and provenance tracking.
    """
    # Normalize input task
    if task is not None:
        if isinstance(task, dict):
            task_obj = RetrievalTask(**task)
        else:
            task_obj = task
        t_id = task_obj.task_id
        q_text = task_obj.query or task_obj.question
        pref_sources = task_obj.preferred_sources or task_obj.target_sources or ["semantic", "web"]
        fall_sources = task_obj.fallback_sources or []
        max_k = task_obj.max_results or k
    else:
        t_id = task_id or "task-01"
        q_text = question or "General inquiry"
        pref_sources = target_sources or ["semantic", "web"]
        fall_sources = []
        max_k = k

    all_results: list[dict[str, Any]] = []
    provenance_records: list[dict[str, Any]] = []
    executed_sources: list[str] = []
    errors: list[str] = []

    # Execute preferred sources
    for src in pref_sources:
        results, prov = execute_single_source(source=src, query=q_text, k=max_k)
        provenance_records.append(prov)
        executed_sources.append(src)
        if prov["errors"]:
            errors.append(prov["errors"])
        if results:
            all_results.extend(results)

    # Fallback logic if preferred sources produced no valid results
    if not all_results and fall_sources:
        logger.info("[Retrieval Router] Preferred sources produced 0 results for '%s'. Trying fallbacks: %s", q_text, fall_sources)
        for f_src in fall_sources:
            if f_src in executed_sources:
                continue
            results, prov = execute_single_source(source=f_src, query=q_text, k=max_k)
            provenance_records.append(prov)
            executed_sources.append(f_src)
            if prov["errors"]:
                errors.append(prov["errors"])
            if results:
                all_results.extend(results)
                break  # Stop at first successful fallback

    return {
        "task_id": t_id,
        "question": q_text,
        "query": q_text,
        "results": all_results,
        "provenance_records": provenance_records,
        "executed_sources": executed_sources,
        "errors": errors,
    }


def execute_retrieval_plan_parallel(
    plan: RetrievalPlan,
    max_workers: int = 4,
) -> list[dict[str, Any]]:
    """
    Executes all independent RetrievalTasks in a RetrievalPlan in parallel using ThreadPoolExecutor.
    """
    if not plan or not plan.sub_tasks:
        return []

    task_results: list[dict[str, Any]] = []

    with ThreadPoolExecutor(max_workers=min(max_workers, len(plan.sub_tasks))) as executor:
        future_to_task = {
            executor.submit(route_and_execute_retrieval, task=task): task
            for task in plan.sub_tasks
        }
        for future in as_completed(future_to_task):
            task = future_to_task[future]
            try:
                res = future.result()
                task_results.append(res)
            except Exception as exc:
                logger.error("[Retrieval Router Parallel] Task %s failed: %s", task.task_id, exc)
                task_results.append({
                    "task_id": task.task_id,
                    "question": task.question,
                    "query": task.query or task.question,
                    "results": [],
                    "provenance_records": [create_provenance_record(
                        source="parallel_executor",
                        query=task.question,
                        retrieval_method="error",
                        result_count=0,
                        latency_ms=0.0,
                        errors=str(exc),
                    )],
                    "executed_sources": [],
                    "errors": [str(exc)],
                })

    return task_results

