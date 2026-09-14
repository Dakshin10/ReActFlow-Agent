"""
services/cache/cache_policy.py
-------------------------------
Cache Policy Manager for Vazhikaatti_AI RAG Cache.

Defines safety rules for freshness checking, bypass logic for real-time live queries,
and TTL hierarchy per namespace.
"""

from __future__ import annotations

import re
from typing import Any, Dict, Optional

# Standard TTL Hierarchy (in seconds)
DEFAULT_TTL_MAP: dict[str, int] = {
    "query_transform": 86400,  # 24 hours
    "graph": 7200,            # 2 hours
    "vector": 3600,           # 1 hour
    "hybrid": 3600,           # 1 hour
    "semantic": 3600,         # 1 hour
    "procedural": 86400,      # 24 hours
    "episodic": 1800,         # 30 minutes
    "live_research": 300,     # 5 minutes if safe
}

# Time-sensitive real-time query terms requiring live data bypass
LIVE_FRESHNESS_KEYWORDS = frozenset([
    "weather forecast", "current weather", "live price", "flight price today",
    "train status", "strike news", "disruption", "travel advisory today",
    "opening hours today", "closing time today", "event today",
])


class CachePolicyManager:
    """Evaluates caching safety rules and assigns appropriate TTL values."""

    def __init__(self, custom_ttl_map: Optional[dict[str, int]] = None):
        self.ttl_map = {**DEFAULT_TTL_MAP, **(custom_ttl_map or {})}

    def is_safe_to_cache(
        self,
        query: str,
        freshness_requirements: str = "any",
        namespace: str = "hybrid",
    ) -> bool:
        """
        Determines whether a retrieval operation is safe to cache.
        Returns False (BYPASS) for live requirements or real-time time-sensitive queries.
        """
        if freshness_requirements.lower() == "live":
            return False

        norm_query = query.strip().lower()
        if any(kw in norm_query for kw in LIVE_FRESHNESS_KEYWORDS):
            # Live research namespace may use short 300s TTL if allowed, but strict live bypasses
            if freshness_requirements.lower() == "strict_live":
                return False

        return True

    def get_ttl_seconds(
        self,
        namespace: str,
        query: str = "",
        freshness_requirements: str = "any",
    ) -> int:
        """Returns the TTL in seconds for a given namespace and query context."""
        if not self.is_safe_to_cache(query, freshness_requirements, namespace):
            return 0  # Bypass

        ns_clean = namespace.strip().lower()
        return self.ttl_map.get(ns_clean, 3600)
