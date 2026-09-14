"""
services/cache/cache_interface.py
-----------------------------------
Abstract Base Class interface for RAG cache backends in Vazhikaatti_AI.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Optional


class BaseCacheInterface(ABC):
    """Abstract async interface for RAG cache implementations."""

    @abstractmethod
    async def get(self, key: str) -> Optional[Any]:
        """Retrieves cached item by key."""
        pass

    @abstractmethod
    async def set(self, key: str, value: Any, ttl: int) -> bool:
        """Stores item in cache with TTL in seconds."""
        pass

    @abstractmethod
    async def delete(self, key: str) -> bool:
        """Deletes item from cache by key."""
        pass

    @abstractmethod
    async def clear_namespace(self, namespace: str) -> int:
        """Clears all keys under namespace prefix. Returns count of deleted keys."""
        pass

    @abstractmethod
    def get_telemetry_stats(self) -> dict[str, Any]:
        """Returns structured cache telemetry stats (hits, misses, bypasses, errors, etc.)."""
        pass
