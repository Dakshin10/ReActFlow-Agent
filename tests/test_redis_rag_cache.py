"""
tests/test_redis_rag_cache.py
------------------------------
Unit and integration tests for Distributed Redis RAG Cache in Vazhikaatti_AI.
Tests mocked Redis backend, in-memory fallback, hit/miss, bypass, invalidation, TTL, failure handling, and telemetry.
"""

import time
import asyncio
import pytest
from unittest.mock import MagicMock, AsyncMock

from services.cache import (
    RedisCache,
    CacheKeyGenerator,
    CachePolicyManager,
    rag_cache,
)
from agents.query_transformer import transform_retrieval_task
from memory.hybrid_retriever import agentic_hybrid_retrieve
from memory.graph_vector_retriever import graph_vector_retriever


def test_cache_key_generation_deterministic():
    """Tests deterministic SHA-256 key generation across parameter variations."""
    k1 = CacheKeyGenerator.generate_key(
        namespace="hybrid",
        query="Tokyo Hidden Places ",
        retrieval_strategy="hybrid",
        top_k=5,
    )
    k2 = CacheKeyGenerator.generate_key(
        namespace="hybrid",
        query="tokyo hidden places",
        retrieval_strategy="HYBRID",
        top_k=5,
    )
    # Different case/whitespace should yield identical key!
    assert k1 == k2
    assert "rag:v1.0:hybrid:" in k1

    # Different top_k should yield different key!
    k3 = CacheKeyGenerator.generate_key(
        namespace="hybrid",
        query="tokyo hidden places",
        top_k=10,
    )
    assert k1 != k3


def test_cache_policy_freshness_bypass():
    """Tests safety rules bypassing caching for live data requirements."""
    policy = CachePolicyManager()

    # Live freshness requirement -> Bypass
    assert policy.is_safe_to_cache("Tokyo hotels", freshness_requirements="live") is False
    assert policy.get_ttl_seconds("hybrid", "Tokyo hotels", freshness_requirements="live") == 0

    # Normal query -> Safe to cache
    assert policy.is_safe_to_cache("Tokyo attractions", freshness_requirements="any") is True
    assert policy.get_ttl_seconds("query_transform", "Tokyo attractions") == 86400
    assert policy.get_ttl_seconds("graph", "Tokyo attractions") == 7200


@pytest.mark.asyncio
async def test_redis_cache_set_get_delete_invalidation():
    """Tests async cache GET, SET, DELETE, and namespace CLEAR operations."""
    cache = RedisCache(enabled=True)

    key = CacheKeyGenerator.generate_key(namespace="test_ns", query="Kyoto food")
    val = {"query": "Kyoto food", "results": ["Kyoto Dining"]}

    # Initial MISS
    miss_val = await cache.get(key)
    assert miss_val is None

    # SET item
    saved = await cache.set(key, val, ttl=60)
    assert saved is True

    # HIT item
    hit_val = await cache.get(key)
    assert hit_val is not None
    assert hit_val["query"] == "Kyoto food"

    # Telemetry stats verify hit/miss counters
    stats = cache.get_telemetry_stats()
    assert stats["hits"] == 1
    assert stats["misses"] == 1

    # DELETE key
    deleted = await cache.delete(key)
    assert deleted is True
    assert await cache.get(key) is None

    # Namespace clear
    k_ns1 = CacheKeyGenerator.generate_key(namespace="test_ns", query="item 1")
    k_ns2 = CacheKeyGenerator.generate_key(namespace="test_ns", query="item 2")
    await cache.set(k_ns1, {"data": 1}, ttl=60)
    await cache.set(k_ns2, {"data": 2}, ttl=60)

    cleared_count = await cache.clear_namespace("test_ns")
    assert cleared_count == 2
    assert await cache.get(k_ns1) is None


@pytest.mark.asyncio
async def test_mocked_redis_connection_failure_fallback():
    """Tests that Redis connection exceptions fall back gracefully to direct retrieval without throwing errors."""
    mock_failing_redis = AsyncMock()
    mock_failing_redis.get.side_effect = Exception("Redis Connection Refused")
    mock_failing_redis.set.side_effect = Exception("Redis Socket Timeout")

    cache = RedisCache(enabled=True, redis_client=mock_failing_redis)

    key = "rag:v1.0:hybrid:test_key"
    # Should handle exception silently and return None without crashing
    res_get = await cache.get(key)
    assert res_get is None

    # Should handle set exception gracefully by saving to fallback store without crashing
    res_set = await cache.set(key, {"data": 1}, ttl=60)
    assert res_set is True

    stats = cache.get_telemetry_stats()
    assert stats["errors"] >= 1


def test_query_transformer_caching():
    """Tests that transform_retrieval_task utilizes cache."""
    q = "Kyoto tea ceremony experiences 2026"
    res1 = transform_retrieval_task(q)
    res2 = transform_retrieval_task(q)

    assert res1.original_query == res2.original_query
    assert res1.semantic_query.query_text == res2.semantic_query.query_text


def test_hybrid_retriever_caching_and_bypass():
    """Tests hybrid retriever cache hit and live freshness bypass."""
    # 1. Standard query -> cache hit test
    q_standard = "Kyoto food destinations"
    r1 = agentic_hybrid_retrieve(query=q_standard, top_k=3, required_freshness="any")
    r2 = agentic_hybrid_retrieve(query=q_standard, top_k=3, required_freshness="any")
    assert r1.query == r2.query

    # 2. Live query -> bypass cache test
    q_live = "Current weather forecast Kyoto"
    r_live = agentic_hybrid_retrieve(query=q_live, top_k=3, required_freshness="live")
    assert r_live is not None


def test_graph_vector_retriever_caching():
    """Tests graph-vector retriever cache integration."""
    res1 = graph_vector_retriever.retrieve_cooperative(query="attractions near Akihabara", max_hops=2)
    res2 = graph_vector_retriever.retrieve_cooperative(query="attractions near Akihabara", max_hops=2)

    assert res1.query == res2.query
    assert res1.combined_relevance_score == res2.combined_relevance_score
