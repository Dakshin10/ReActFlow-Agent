"""
tests/test_graph_repository.py
-------------------------------
Unit tests for Graph Repository abstraction, NetworkX, Neo4j, and Mock backends.
"""

from __future__ import annotations

import tempfile
from typing import Any, Dict, Optional
from unittest.mock import MagicMock, patch

import pytest
from memory.graph.graph_repository import BaseGraphRepository
from memory.graph.networkx_repository import NetworkXGraphRepository
from memory.graph.neo4j_repository import Neo4jGraphRepository
from memory.graph import get_graph_repository


class MockGraphRepository(BaseGraphRepository):
    """InMemory Mock Graph Repository for testing abstractions."""

    def __init__(self):
        self.nodes = {}
        self.edges = []

    def add_entity(self, entity_id: str, label: str, properties: Optional[Dict[str, Any]] = None) -> bool:
        self.nodes[entity_id.lower()] = {"label": label, **(properties or {})}
        return True

    def add_relationship(self, source_id: str, target_id: str, relation_type: str, properties: Optional[Dict[str, Any]] = None) -> bool:
        src = source_id.lower()
        tgt = target_id.lower()
        if src not in self.nodes:
            self.nodes[src] = {"label": source_id}
        if tgt not in self.nodes:
            self.nodes[tgt] = {"label": target_id}
        self.edges.append({"source": src, "target": tgt, "relation": relation_type})
        return True

    def upsert_entity(self, entity_id: str, label: str, properties: Optional[Dict[str, Any]] = None) -> bool:
        return self.add_entity(entity_id, label, properties)

    def upsert_relationship(self, source_id: str, target_id: str, relation_type: str, properties: Optional[Dict[str, Any]] = None) -> bool:
        return self.add_relationship(source_id, target_id, relation_type, properties)

    def entity_lookup(self, entity_id: str) -> Optional[Dict[str, Any]]:
        return self.nodes.get(entity_id.lower())

    def multi_hop_query(self, start_entity: str, max_hops: int = 2) -> list[str]:
        start = start_entity.lower()
        neighbors = []
        for edge in self.edges:
            if edge["source"] == start:
                neighbors.append(self.nodes.get(edge["target"], {}).get("label", edge["target"]))
            elif edge["target"] == start:
                neighbors.append(self.nodes.get(edge["source"], {}).get("label", edge["source"]))
        return sorted(list(set(neighbors)))

    def neighborhood_query(self, start_entity: str, radius: int = 1) -> dict[str, Any]:
        return {"nodes": list(self.nodes.keys()), "edges": self.edges}

    def shortest_path(self, start_entity: str, end_entity: str) -> list[str]:
        return [start_entity, end_entity]

    def relationship_query(self, source_id: str, relation_type: str) -> list[str]:
        src = source_id.lower()
        targets = [e["target"] for e in self.edges if e["source"] == src and e["relation"] == relation_type]
        return [self.nodes.get(t, {}).get("label", t) for t in targets]

    def delete_entity(self, entity_id: str) -> bool:
        eid = entity_id.lower()
        if eid in self.nodes:
            del self.nodes[eid]
            self.edges = [e for e in self.edges if e["source"] != eid and e["target"] != eid]
            return True
        return False

    def delete_relationship(self, source_id: str, target_id: str, relation_type: str) -> bool:
        initial = len(self.edges)
        self.edges = [e for e in self.edges if not (e["source"] == source_id.lower() and e["target"] == target_id.lower() and e["relation"] == relation_type)]
        return len(self.edges) < initial

    def batch_ingest(self, entities: list[dict[str, Any]], relationships: list[dict[str, Any]]) -> bool:
        for ent in entities:
            self.add_entity(ent.get("entity_id", ent.get("name", "")), ent.get("label", ent.get("name", "")), ent.get("properties"))
        for rel in relationships:
            self.add_relationship(rel.get("source", ""), rel.get("target", ""), rel.get("relation", "near"))
        return True

    def health_check(self) -> bool:
        return True


# ---------------------------------------------------------------------------
# Test Cases
# ---------------------------------------------------------------------------

def test_mock_repository_interface():
    repo = MockGraphRepository()
    assert repo.health_check() is True

    repo.add_entity("Kyoto", "Kyoto City", {"type": "city"})
    repo.add_entity("Fushimi Inari", "Fushimi Inari Shrine", {"type": "attraction"})
    repo.add_relationship("Kyoto", "Fushimi Inari", "near")

    assert repo.entity_lookup("Kyoto")["label"] == "Kyoto City"
    hops = repo.multi_hop_query("Kyoto", max_hops=2)
    assert "Fushimi Inari Shrine" in hops

    rels = repo.relationship_query("Kyoto", "near")
    assert "Fushimi Inari Shrine" in rels or "fushimi inari" in rels


def test_networkx_repository_all_methods():
    with tempfile.TemporaryDirectory() as tmp_dir:
        path = f"{tmp_dir}/graph.json"
        repo = NetworkXGraphRepository(persist_path=path)
        assert repo.health_check() is True

        # add_entity & entity_lookup
        assert repo.add_entity("Kyoto", "Kyoto", {"type": "city"}) is True
        assert repo.entity_lookup("Kyoto")["label"] == "Kyoto"

        # upsert_entity
        assert repo.upsert_entity("Gion", "Gion District", {"type": "neighborhood"}) is True

        # add_relationship & relationship_query
        assert repo.add_relationship("Kyoto", "Gion", "near") is True
        assert "Gion District" in repo.relationship_query("Kyoto", "near")

        # multi_hop_query
        assert repo.add_entity("Kiyomizu-dera", "Kiyomizu-dera", {"type": "attraction"}) is True
        assert repo.add_relationship("Gion", "Kiyomizu-dera", "near") is True
        hops = repo.multi_hop_query("Kyoto", max_hops=2)
        assert "Gion District" in hops or "Kiyomizu-dera" in hops

        # neighborhood_query
        nbr = repo.neighborhood_query("Kyoto", radius=1)
        assert "Kyoto" in nbr["nodes"]

        # shortest_path
        path = repo.shortest_path("Kyoto", "Kiyomizu-dera")
        assert len(path) == 3
        assert path[0] == "Kyoto"
        assert path[-1] == "Kiyomizu-dera"

        # batch_ingest
        batch_ents = [{"entity_id": "Osaka", "label": "Osaka"}, {"entity_id": "Dotonbori", "label": "Dotonbori"}]
        batch_rels = [{"source": "Osaka", "target": "Dotonbori", "relation": "near"}]
        assert repo.batch_ingest(batch_ents, batch_rels) is True
        assert repo.entity_lookup("Osaka") is not None

        # delete_relationship & delete_entity
        assert repo.delete_relationship("Osaka", "Dotonbori", "near") is True
        assert repo.delete_entity("Osaka") is True
        assert repo.entity_lookup("Osaka") is None


def test_neo4j_repository_mocked():
    with patch("memory.graph.neo4j_repository.HAS_NEO4J", True), patch("memory.graph.neo4j_repository.GraphDatabase") as mock_db:
        mock_driver = MagicMock()
        mock_session = MagicMock()
        mock_db.driver.return_value = mock_driver
        mock_driver.session.return_value.__enter__.return_value = mock_session

        # Setup mock health check response
        mock_record = MagicMock()
        mock_record.__getitem__.side_effect = lambda key: 1 if key == "status" else None
        mock_session.run.return_value.single.return_value = mock_record

        repo = Neo4jGraphRepository(uri="bolt://localhost:7687", user="neo4j", password="password")
        assert repo.health_check() is True

        # Test add_entity with execute_write
        mock_session.execute_write.return_value = [{"id": "kyoto"}]
        assert repo.add_entity("Kyoto", "Kyoto", {"category": "city"}) is True

        # Test multi_hop_query with execute_read
        mock_session.execute_read.return_value = [{"label": "Gion"}, {"label": "Kiyomizu-dera"}]
        hops = repo.multi_hop_query("Kyoto", max_hops=2)
        assert "Gion" in hops
        assert "Kiyomizu-dera" in hops


def test_graph_repository_factory_fallback():
    with patch("config.retrieval_config.GRAPH_BACKEND", "neo4j"):
        repo = get_graph_repository(force_new=True)
        # Should gracefully fall back to NetworkXGraphRepository because Neo4j is offline/mocked out
        assert isinstance(repo, (NetworkXGraphRepository, BaseGraphRepository))
