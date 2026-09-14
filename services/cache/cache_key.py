"""
services/cache/cache_key.py
----------------------------
Deterministic SHA-256 Cache Key Generator for Vazhikaatti_AI RAG Cache.

Incorporates normalized query, strategy, destination, filters, top_k, freshness,
embedding model version, and index version.
"""

from __future__ import annotations

import re
import json
import hashlib
from typing import Any, Dict, Optional

from config.retrieval_config import EMBEDDING_MODEL, RAG_INDEX_VERSION


class CacheKeyGenerator:
    """Generates deterministic, namespace-prefixed SHA-256 cache keys."""

    @staticmethod
    def normalize_query(query: str) -> str:
        """Normalizes query text (lowercase, strip, collapse spaces)."""
        clean = query.strip().lower()
        return re.sub(r"\s+", " ", clean)

    @classmethod
    def generate_key(
        cls,
        namespace: str,
        query: str,
        retrieval_strategy: str = "hybrid",
        destination: Optional[str] = None,
        filters: Optional[Dict[str, Any]] = None,
        top_k: int = 5,
        freshness_requirements: str = "any",
        model_version: str = EMBEDDING_MODEL,
        index_version: str = RAG_INDEX_VERSION,
    ) -> str:
        """
        Generates a SHA-256 hash key prefixed with namespace and index version.
        Format: `rag:{index_version}:{namespace}:{sha256_hex[:16]}`
        """
        norm_query = cls.normalize_query(query)
        norm_dest = cls.normalize_query(destination) if destination else ""

        # Normalize filters dictionary for consistent hashing
        clean_filters = json.dumps(filters or {}, sort_keys=True)

        payload_components = {
            "query": norm_query,
            "strategy": retrieval_strategy.lower(),
            "destination": norm_dest,
            "filters": clean_filters,
            "top_k": top_k,
            "freshness": freshness_requirements.lower(),
            "model_version": model_version,
            "index_version": index_version,
        }

        serialized = json.dumps(payload_components, sort_keys=True)
        hash_digest = hashlib.sha256(serialized.encode("utf-8")).hexdigest()[:16]

        ns_clean = namespace.strip().lower()
        return f"rag:{index_version}:{ns_clean}:{hash_digest}"
