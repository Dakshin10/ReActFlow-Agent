"""
services/search_provider.py
----------------------------
Provider-Agnostic Web Search Layer for Vazhikaatti_AI.

Provides a unified SearchProvider interface exposing:
    search(query: str, topic: str = "general", max_results: int = 5) -> SearchResponse

Key Features:
  - Provider failure isolation (never crashes research run)
  - Latency tracking (latency_ms reported per call)
  - Normalized SearchResult objects preserving source URL and metadata
  - URL normalization and deduplication
  - FastMCP tool compatibility
  - Observability logging
"""

from __future__ import annotations

import logging
import os
import time
from abc import ABC, abstractmethod
from typing import Any
from urllib.parse import urlparse

import httpx
from pydantic import BaseModel, Field

from schemas.research_schema import Source, SearchResult, SourceAuthority
from services.source_authority import evaluate_source_authority

logger = logging.getLogger("search_provider")


# ============================================================================
# 1. MODELS
# ============================================================================

class SearchResponse(BaseModel):
    """Normalized response container for search execution."""
    provider_name: str
    query: str
    results: list[SearchResult] = Field(default_factory=list)
    latency_ms: float = 0.0
    status: str = "success"  # "success" | "partial" | "error"
    error_message: str | None = None
    raw_response: dict[str, Any] = Field(default_factory=dict)


# ============================================================================
# 2. URL NORMALIZATION & DEDUPLICATION HELPERS
# ============================================================================

def normalize_url(url: str) -> str:
    """Delegates to services.result_normalizer.clean_url for clean URL normalization."""
    from services.result_normalizer import clean_url as _clean_url
    return _clean_url(url)


def deduplicate_search_results(results: list[SearchResult]) -> list[SearchResult]:
    """Delegates to services.result_normalizer.normalize_and_deduplicate_results."""
    from services.result_normalizer import normalize_and_deduplicate_results as _norm_dedup
    return _norm_dedup(results)


# ============================================================================
# 3. BASE SEARCH PROVIDER INTERFACE
# ============================================================================

class BaseSearchProvider(ABC):
    """Abstract Base Class for provider-agnostic search engines."""

    def __init__(self, name: str, timeout: float = 15.0):
        self.name = name
        self.timeout = timeout

    @abstractmethod
    def _execute_search(
        self, query: str, topic: str = "general", max_results: int = 5
    ) -> Any:
        """Provider-specific search API execution."""
        pass

    @abstractmethod
    def _normalize_results(self, raw_data: Any, query: str) -> list[SearchResult]:
        """Converts raw provider data into normalized SearchResult models."""
        pass

    def search(
        self, query: str, topic: str = "general", max_results: int = 5
    ) -> SearchResponse:
        """
        Executes search with failure isolation, latency tracking, and normalization.
        Guarantees non-throwing behavior on provider failures or timeouts.
        """
        t0 = time.time()
        logger.info("[%s] Executing search for query: '%s'", self.name, query)
        try:
            raw_data = self._execute_search(query=query, topic=topic, max_results=max_results)
            latency_ms = round((time.time() - t0) * 1000, 2)

            # Check for explicit error responses returned as dicts
            if isinstance(raw_data, dict) and "error" in raw_data:
                err_msg = str(raw_data["error"])
                logger.warning("[%s] Provider reported error: %s", self.name, err_msg)
                return SearchResponse(
                    provider_name=self.name,
                    query=query,
                    results=[],
                    latency_ms=latency_ms,
                    status="error",
                    error_message=err_msg,
                    raw_response=raw_data if isinstance(raw_data, dict) else {},
                )

            normalized = self._normalize_results(raw_data, query=query)
            deduped = deduplicate_search_results(normalized)[:max_results]

            logger.info(
                "[%s] Search completed in %sms. Found %d results.",
                self.name, latency_ms, len(deduped)
            )

            return SearchResponse(
                provider_name=self.name,
                query=query,
                results=deduped,
                latency_ms=latency_ms,
                status="success",
                raw_response=raw_data if isinstance(raw_data, dict) else {},
            )
        except Exception as exc:
            latency_ms = round((time.time() - t0) * 1000, 2)
            err_msg = f"{self.name} search failed: {exc}"
            logger.error("[%s] Search exception after %sms: %s", self.name, latency_ms, exc)
            return SearchResponse(
                provider_name=self.name,
                query=query,
                results=[],
                latency_ms=latency_ms,
                status="error",
                error_message=err_msg,
            )


# ============================================================================
# 4. TAVILY SEARCH PROVIDER ADAPTER
# ============================================================================

class TavilySearchProvider(BaseSearchProvider):
    """Adapter for Tavily Travel & Web Search Engine."""

    def __init__(self, timeout: float = 15.0):
        super().__init__(name="Tavily", timeout=timeout)

    def _execute_search(
        self, query: str, topic: str = "general", max_results: int = 5
    ) -> Any:
        from tools.tavily_search import tavily_search as _tavily_search
        if hasattr(_tavily_search, "invoke"):
            return _tavily_search.invoke({"query": query, "topic": topic})
        return _tavily_search(query=query, topic=topic)

    def _normalize_results(self, raw_data: Any, query: str) -> list[SearchResult]:
        if not isinstance(raw_data, dict):
            return []

        raw_items = raw_data.get("results", [])
        if not isinstance(raw_items, list):
            return []

        from services.result_normalizer import normalize_raw_result
        return [
            normalize_raw_result(item, provider=self.name, rank=rank)
            for rank, item in enumerate(raw_items, start=1)
            if isinstance(item, dict)
        ]


# ============================================================================
# 5. SERPAPI GOOGLE SEARCH PROVIDER ADAPTER
# ============================================================================

class SerpAPISearchProvider(BaseSearchProvider):
    """Adapter for SerpAPI Google Search Engine."""

    def __init__(self, timeout: float = 15.0):
        super().__init__(name="SerpAPI", timeout=timeout)

    def _execute_search(
        self, query: str, topic: str = "general", max_results: int = 5
    ) -> Any:
        api_key = os.getenv("SERPAPI_API_KEY")
        if not api_key:
            return {"error": "SERPAPI_API_KEY not configured"}

        resp = httpx.get(
            "https://serpapi.com/search.json",
            params={"engine": "google", "q": query, "api_key": api_key, "num": max_results},
            timeout=self.timeout,
        )
        resp.raise_for_status()
        return resp.json()

    def _normalize_results(self, raw_data: Any, query: str) -> list[SearchResult]:
        if not isinstance(raw_data, dict):
            return []

        organic_items = raw_data.get("organic_results", [])
        if not isinstance(organic_items, list):
            return []

        from services.result_normalizer import normalize_raw_result
        return [
            normalize_raw_result(item, provider=self.name, rank=rank)
            for rank, item in enumerate(organic_items, start=1)
            if isinstance(item, dict)
        ]


# ============================================================================
# 6. COMPOSITE SEARCH ENGINE (MULTI-PROVIDER AGGREGATOR)
# ============================================================================

class CompositeSearchEngine(BaseSearchProvider):
    """
    Aggregates multiple search providers (e.g. Tavily + SerpAPI).
    Executes providers sequentially or in parallel, merges results,
    deduplicates by URL, and aggregates latencies and status.
    """

    def __init__(
        self, providers: list[BaseSearchProvider] | None = None, timeout: float = 15.0
    ):
        super().__init__(name="CompositeEngine", timeout=timeout)
        self.providers = providers or [
            TavilySearchProvider(timeout=timeout),
            SerpAPISearchProvider(timeout=timeout),
        ]

    def _execute_search(
        self, query: str, topic: str = "general", max_results: int = 5
    ) -> dict[str, Any]:
        """Executes across all enabled providers."""
        responses: list[SearchResponse] = []
        all_results: list[SearchResult] = []
        total_latency = 0.0
        errors: list[str] = []

        for provider in self.providers:
            res = provider.search(query=query, topic=topic, max_results=max_results)
            responses.append(res)
            total_latency += res.latency_ms
            if res.results:
                all_results.extend(res.results)
            if res.status == "error" and res.error_message:
                errors.append(f"[{provider.name}]: {res.error_message}")

        return {
            "responses": [r.model_dump() for r in responses],
            "all_results": all_results,
            "total_latency": total_latency,
            "errors": errors,
        }

    def _normalize_results(self, raw_data: Any, query: str) -> list[SearchResult]:
        if isinstance(raw_data, dict) and "all_results" in raw_data:
            return raw_data["all_results"]
        return []

    def search(
        self, query: str, topic: str = "general", max_results: int = 5
    ) -> SearchResponse:
        t0 = time.time()
        raw_data = self._execute_search(query=query, topic=topic, max_results=max_results)
        latency_ms = round((time.time() - t0) * 1000, 2)

        results = raw_data.get("all_results", [])
        deduped = deduplicate_search_results(results)[:max_results]
        errors = raw_data.get("errors", [])

        status = "success"
        if errors and not deduped:
            status = "error"
        elif errors and deduped:
            status = "partial"

        return SearchResponse(
            provider_name=self.name,
            query=query,
            results=deduped,
            latency_ms=latency_ms,
            status=status,
            error_message=" | ".join(errors) if errors else None,
            raw_response=raw_data,
        )


# Global default search engine instance
default_search_engine = CompositeSearchEngine()
