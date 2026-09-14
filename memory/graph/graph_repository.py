"""
memory/graph/graph_repository.py
---------------------------------
Abstract Base Class defining the graph repository interface for Vazhikaatti_AI.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional


class BaseGraphRepository(ABC):
    """Abstract interface for Graph Database Repositories (NetworkX, Neo4j, etc.)."""

    @abstractmethod
    def add_entity(
        self,
        entity_id: str,
        label: str,
        properties: Optional[Dict[str, Any]] = None,
    ) -> bool:
        """Adds an entity node to the graph."""
        pass

    @abstractmethod
    def add_relationship(
        self,
        source_id: str,
        target_id: str,
        relation_type: str,
        properties: Optional[Dict[str, Any]] = None,
    ) -> bool:
        """Adds a directed/undirected relationship between two entities."""
        pass

    @abstractmethod
    def upsert_entity(
        self,
        entity_id: str,
        label: str,
        properties: Optional[Dict[str, Any]] = None,
    ) -> bool:
        """Upserts an entity node in the graph."""
        pass

    @abstractmethod
    def upsert_relationship(
        self,
        source_id: str,
        target_id: str,
        relation_type: str,
        properties: Optional[Dict[str, Any]] = None,
    ) -> bool:
        """Upserts a relationship edge between two entities."""
        pass

    @abstractmethod
    def entity_lookup(self, entity_id: str) -> Optional[Dict[str, Any]]:
        """Retrieves properties and label for an entity."""
        pass

    @abstractmethod
    def multi_hop_query(
        self,
        start_entity: str,
        max_hops: int = 2,
    ) -> list[str]:
        """Returns all reachable entity labels from start_entity within max_hops."""
        pass

    @abstractmethod
    def neighborhood_query(
        self,
        start_entity: str,
        radius: int = 1,
    ) -> dict[str, Any]:
        """Returns subgraph nodes and edges within radius of start_entity."""
        pass

    @abstractmethod
    def shortest_path(
        self,
        start_entity: str,
        end_entity: str,
    ) -> list[str]:
        """Finds the shortest path of entity labels between start_entity and end_entity."""
        pass

    @abstractmethod
    def relationship_query(
        self,
        source_id: str,
        relation_type: str,
    ) -> list[str]:
        """Returns target entities connected to source_id by relation_type."""
        pass

    @abstractmethod
    def delete_entity(self, entity_id: str) -> bool:
        """Deletes an entity node and its connected edges."""
        pass

    @abstractmethod
    def delete_relationship(
        self,
        source_id: str,
        target_id: str,
        relation_type: str,
    ) -> bool:
        """Deletes a specific relationship edge between source and target."""
        pass

    @abstractmethod
    def batch_ingest(
        self,
        entities: list[dict[str, Any]],
        relationships: list[dict[str, Any]],
    ) -> bool:
        """In-transaction batch write for multiple entities and relationships."""
        pass

    @abstractmethod
    def health_check(self) -> bool:
        """Returns True if the backend database connection is healthy."""
        pass
