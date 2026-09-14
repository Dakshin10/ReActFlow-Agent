"""
memory/graph/__init__.py
------------------------
Factory functions and exports for graph database repositories.
"""

import logging
from typing import Optional

from config.retrieval_config import GRAPH_BACKEND
from memory.graph.graph_repository import BaseGraphRepository
from memory.graph.neo4j_repository import Neo4jGraphRepository
from memory.graph.networkx_repository import NetworkXGraphRepository

logger = logging.getLogger("graph_repository_factory")

_global_repository_instance: Optional[BaseGraphRepository] = None


def get_graph_repository(backend: Optional[str] = None, force_new: bool = False) -> BaseGraphRepository:
    """
    Factory function returning the configured graph repository backend.
    Falls back gracefully to NetworkX if Neo4j is requested but unavailable.
    """
    global _global_repository_instance
    if _global_repository_instance is not None and not force_new:
        return _global_repository_instance

    selected_backend = (backend or GRAPH_BACKEND or "networkx").strip().lower()

    if selected_backend == "neo4j":
        try:
            repo = Neo4jGraphRepository()
            if repo.health_check():
                logger.info("[Graph Repository] Successfully initialized Neo4j graph backend.")
                _global_repository_instance = repo
                return _global_repository_instance
            else:
                logger.warning(
                    "[Graph Repository] Neo4j backend selected but health check failed. Falling back to NetworkX."
                )
        except Exception as exc:
            logger.warning(
                "[Graph Repository] Neo4j initialization error (%s). Falling back to NetworkX.", exc
            )

    logger.info("[Graph Repository] Initialized NetworkX graph backend.")
    repo = NetworkXGraphRepository()
    if not force_new:
        _global_repository_instance = repo
    return repo


__all__ = [
    "BaseGraphRepository",
    "NetworkXGraphRepository",
    "Neo4jGraphRepository",
    "get_graph_repository",
]
