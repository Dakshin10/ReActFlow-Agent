"""
services/cache/__init__.py
---------------------------
Unified Distributed Redis RAG Cache package exports for Vazhikaatti_AI.
"""

from services.cache.cache_interface import BaseCacheInterface
from services.cache.cache_key import CacheKeyGenerator
from services.cache.cache_policy import CachePolicyManager, DEFAULT_TTL_MAP
from services.cache.redis_cache import RedisCache

# Global singleton instance
rag_cache = RedisCache()


def get_rag_cache() -> RedisCache:
    """Returns the global Redis RAG cache instance."""
    return rag_cache


__all__ = [
    "BaseCacheInterface",
    "CacheKeyGenerator",
    "CachePolicyManager",
    "DEFAULT_TTL_MAP",
    "RedisCache",
    "get_rag_cache",
    "rag_cache",
]
