"""
services/cache/redis_cache.py
------------------------------
Distributed Redis RAG Cache implementation for Vazhikaatti_AI.

Features:
- Async-compatible with configurable Redis timeout.
- Connection pooling via redis.asyncio (with automatic in-memory fallback if Redis is unavailable).
- PII and credential scrubbing before cache serialization.
- Full cache telemetry tracking (hits, misses, bypasses, invalidations, errors, latency).
- Namespace invalidation and TTL support.
"""

from __future__ import annotations

import time
import json
import asyncio
import logging
from typing import Any, Dict, Optional

from config.retrieval_config import RAG_CACHE_ENABLED, REDIS_URL, REDIS_TIMEOUT
from services.cache.cache_interface import BaseCacheInterface
from services.cache.cache_key import CacheKeyGenerator
from services.cache.cache_policy import CachePolicyManager
from services.rag_telemetry import redact_sensitive_info, rag_telemetry_tracker

logger = logging.getLogger("redis_rag_cache")


class InMemoryFallbackStore:
    """In-memory fallback dictionary with TTL support for offline/test environments."""

    def __init__(self) -> None:
        self._store: dict[str, tuple[Any, float]] = {}  # key -> (value, expiry_timestamp)

    def get(self, key: str) -> Optional[Any]:
        if key not in self._store:
            return None
        val, expiry = self._store[key]
        if time.time() > expiry:
            del self._store[key]
            return None
        return val

    def set(self, key: str, value: Any, ttl: int) -> None:
        expiry = time.time() + ttl
        self._store[key] = (value, expiry)

    def delete(self, key: str) -> bool:
        if key in self._store:
            del self._store[key]
            return True
        return False

    def clear_namespace(self, namespace: str) -> int:
        keys_to_del = [k for k in self._store if f":{namespace}:" in k or k.startswith(namespace)]
        for k in keys_to_del:
            del self._store[k]
        return len(keys_to_del)


class RedisCache(BaseCacheInterface):
    """Distributed Redis RAG Cache implementation."""

    def __init__(
        self,
        redis_url: str = REDIS_URL,
        enabled: bool = RAG_CACHE_ENABLED,
        timeout: float = REDIS_TIMEOUT,
        redis_client: Optional[Any] = None,
    ):
        self.redis_url = redis_url
        self.enabled = enabled
        self.timeout = timeout
        self._client = redis_client
        self._use_fallback = (redis_client is None)
        self._fallback_store = InMemoryFallbackStore()
        self._policy_manager = CachePolicyManager()

        # Telemetry metrics
        self.stats = {
            "hits": 0,
            "misses": 0,
            "bypasses": 0,
            "invalidations": 0,
            "errors": 0,
            "total_latency_ms": 0.0,
        }

    async def _get_client(self) -> Optional[Any]:
        """Lazy initializer for Redis client with exception safety."""
        if self._use_fallback:
            return None
        if self._client is not None:
            return self._client

        try:
            import redis.asyncio as aioredis
            client = aioredis.from_url(
                self.redis_url,
                socket_timeout=self.timeout,
                socket_connect_timeout=self.timeout,
                decode_responses=True,
            )
            # Test connection
            await asyncio.wait_for(client.ping(), timeout=self.timeout)
            self._client = client
            return self._client
        except Exception as exc:
            logger.warning("[Redis Cache] Failed to connect to Redis server at %s: %s; switching to in-memory fallback store.", self.redis_url, exc)
            self._use_fallback = True
            self._client = None
            return None

    async def get(self, key: str) -> Optional[Any]:
        """Retrieves cached payload by key with timeout and error fallback."""
        if not self.enabled:
            self.stats["bypasses"] += 1
            return None

        start = time.perf_counter()
        try:
            client = await self._get_client()
            val_str = None

            if client is not None:
                try:
                    val_str = await asyncio.wait_for(client.get(key), timeout=self.timeout)
                except Exception as exc:
                    self.stats["errors"] += 1
                    logger.warning("[Redis Cache] Exception on GET key '%s': %s; switching to fallback store.", key, exc)
                    self._use_fallback = True
                    val_str = self._fallback_store.get(key)
            else:
                val_str = self._fallback_store.get(key)

            elapsed_ms = (time.perf_counter() - start) * 1000.0
            self.stats["total_latency_ms"] += elapsed_ms

            if val_str is not None:
                self.stats["hits"] += 1
                logger.debug("[Redis Cache] HIT for key: %s (%.2fms)", key, elapsed_ms)
                return json.loads(val_str) if isinstance(val_str, str) else val_str
            else:
                self.stats["misses"] += 1
                logger.debug("[Redis Cache] MISS for key: %s (%.2fms)", key, elapsed_ms)
                return None

        except Exception as exc:
            elapsed_ms = (time.perf_counter() - start) * 1000.0
            self.stats["errors"] += 1
            self.stats["total_latency_ms"] += elapsed_ms
            logger.warning("[Redis Cache] Exception on GET key '%s': %s; falling back to direct retrieval.", key, exc)
            return None

    async def set(self, key: str, value: Any, ttl: int) -> bool:
        """Stores item in cache with TTL after scrubbing sensitive PII/secrets."""
        if not self.enabled or ttl <= 0:
            self.stats["bypasses"] += 1
            return False

        start = time.perf_counter()
        try:
            # Scrub value if string or serializable dict
            serialized = json.dumps(value, default=str)
            clean_serialized = redact_sensitive_info(serialized)

            client = await self._get_client()
            if client is not None:
                try:
                    await asyncio.wait_for(client.set(key, clean_serialized, ex=ttl), timeout=self.timeout)
                except Exception as exc:
                    self.stats["errors"] += 1
                    logger.warning("[Redis Cache] Exception on SET key '%s': %s; switching to fallback store.", key, exc)
                    self._use_fallback = True
                    self._fallback_store.set(key, json.loads(clean_serialized), ttl)
            else:
                self._fallback_store.set(key, json.loads(clean_serialized), ttl)

            elapsed_ms = (time.perf_counter() - start) * 1000.0
            self.stats["total_latency_ms"] += elapsed_ms
            logger.debug("[Redis Cache] SET key: %s (ttl=%ds, %.2fms)", key, ttl, elapsed_ms)
            return True

        except Exception as exc:
            elapsed_ms = (time.perf_counter() - start) * 1000.0
            self.stats["errors"] += 1
            self.stats["total_latency_ms"] += elapsed_ms
            logger.warning("[Redis Cache] Exception on SET key '%s': %s", key, exc)
            return False

    async def delete(self, key: str) -> bool:
        """Deletes item from cache by key."""
        try:
            client = await self._get_client()
            if client is not None:
                try:
                    res = await asyncio.wait_for(client.delete(key), timeout=self.timeout)
                    deleted = bool(res)
                except Exception:
                    self._use_fallback = True
                    deleted = self._fallback_store.delete(key)
            else:
                deleted = self._fallback_store.delete(key)

            if deleted:
                self.stats["invalidations"] += 1
            return deleted
        except Exception as exc:
            self.stats["errors"] += 1
            logger.warning("[Redis Cache] Exception on DELETE key '%s': %s", key, exc)
            return False

    async def clear_namespace(self, namespace: str) -> int:
        """Clears all keys in namespace."""
        try:
            client = await self._get_client()
            count = 0
            pattern = f"rag:*:{namespace.strip().lower()}:*"

            if client is not None:
                try:
                    keys = await asyncio.wait_for(client.keys(pattern), timeout=self.timeout)
                    if keys:
                        count = await asyncio.wait_for(client.delete(*keys), timeout=self.timeout)
                except Exception:
                    self._use_fallback = True
                    count = self._fallback_store.clear_namespace(namespace)
            else:
                count = self._fallback_store.clear_namespace(namespace)

            self.stats["invalidations"] += count
            logger.info("[Redis Cache] Cleared %d keys for namespace '%s'", count, namespace)
            return count
        except Exception as exc:
            self.stats["errors"] += 1
            logger.warning("[Redis Cache] Exception on clear_namespace '%s': %s", namespace, exc)
            return 0

    def get_telemetry_stats(self) -> dict[str, Any]:
        """Returns structured cache stats."""
        total_ops = self.stats["hits"] + self.stats["misses"]
        hit_ratio = round(self.stats["hits"] / max(total_ops, 1), 3)
        avg_latency = round(self.stats["total_latency_ms"] / max(total_ops, 1), 2)

        return {
            "enabled": self.enabled,
            "hits": self.stats["hits"],
            "misses": self.stats["misses"],
            "bypasses": self.stats["bypasses"],
            "invalidations": self.stats["invalidations"],
            "errors": self.stats["errors"],
            "hit_ratio": hit_ratio,
            "avg_latency_ms": avg_latency,
        }
