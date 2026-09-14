"""
memory/graph/networkx_repository.py
-----------------------------------
NetworkX implementation of BaseGraphRepository for Vazhikaatti_AI.
Thread-safe with JSON persistence.
"""

from __future__ import annotations

import json
import logging
import threading
import warnings
from pathlib import Path
from typing import Any, Dict, List, Optional

import networkx as nx
from config.retrieval_config import GRAPH_PERSIST_PATH
from memory.graph.graph_repository import BaseGraphRepository

logger = logging.getLogger("networkx_repository")


class NetworkXGraphRepository(BaseGraphRepository):
    """Thread-safe NetworkX-backed Graph Repository with JSON persistence."""

    _lock = threading.Lock()

    def __init__(self, persist_path: str = GRAPH_PERSIST_PATH):
        self._path = Path(persist_path)
        self._graph: nx.DiGraph = nx.DiGraph()
        self._load()

    def _load(self) -> None:
        if self._path.exists():
            try:
                with self._path.open("r", encoding="utf-8") as f:
                    data = json.load(f)
                self._graph = nx.node_link_graph(data, directed=True, multigraph=False)
            except Exception as exc:
                warnings.warn(f"[NetworkX Repo] Could not load graph ({exc}); starting fresh.")
                self._graph = nx.DiGraph()

    def _save(self) -> None:
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            data = nx.node_link_data(self._graph, edges="links")
            with self._path.open("w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
        except Exception as exc:
            warnings.warn(f"[NetworkX Repo] Could not persist graph: {exc}")

    def add_entity(self, entity_id: str, label: str, properties: Optional[Dict[str, Any]] = None) -> bool:
        node = entity_id.strip().lower()
        if not node:
            return False
        with self._lock:
            props = properties or {}
            props["label"] = label.strip()
            self._graph.add_node(node, **props)
            self._save()
        return True

    def add_relationship(self, source_id: str, target_id: str, relation_type: str, properties: Optional[Dict[str, Any]] = None) -> bool:
        src = source_id.strip().lower()
        tgt = target_id.strip().lower()
        rtype = relation_type.strip().lower()

        if not src or not tgt or not rtype:
            return False

        with self._lock:
            if not self._graph.has_node(src):
                self._graph.add_node(src, label=source_id.strip())
            if not self._graph.has_node(tgt):
                self._graph.add_node(tgt, label=target_id.strip())

            props = properties or {}
            props["relation"] = rtype
            # Undirected graph semantics — set both directions
            self._graph.add_edge(src, tgt, **props)
            self._graph.add_edge(tgt, src, **props)
            self._save()
        return True

    def upsert_entity(self, entity_id: str, label: str, properties: Optional[Dict[str, Any]] = None) -> bool:
        return self.add_entity(entity_id, label, properties)

    def upsert_relationship(self, source_id: str, target_id: str, relation_type: str, properties: Optional[Dict[str, Any]] = None) -> bool:
        return self.add_relationship(source_id, target_id, relation_type, properties)

    def entity_lookup(self, entity_id: str) -> Optional[Dict[str, Any]]:
        node = entity_id.strip().lower()
        with self._lock:
            if node in self._graph:
                return dict(self._graph.nodes[node])
        return None

    def multi_hop_query(self, start_entity: str, max_hops: int = 2) -> list[str]:
        start = start_entity.strip().lower()
        with self._lock:
            if start not in self._graph:
                return []
            reachable = set()
            try:
                for node in nx.single_source_shortest_path_length(self._graph, start, cutoff=max_hops):
                    if node != start:
                        lbl = self._graph.nodes[node].get("label", node)
                        reachable.add(lbl)
            except Exception as exc:
                logger.warning("[NetworkX Repo] Multi-hop query error: %s", exc)
            return sorted(reachable)

    def neighborhood_query(self, start_entity: str, radius: int = 1) -> dict[str, Any]:
        start = start_entity.strip().lower()
        with self._lock:
            if start not in self._graph:
                return {"nodes": [], "edges": []}
            nodes = list(nx.single_source_shortest_path_length(self._graph, start, cutoff=radius).keys())
            sub = self._graph.subgraph(nodes)
            edges = []
            for u, v, d in sub.edges(data=True):
                edges.append({"source": u, "target": v, "relation": d.get("relation", "near")})
            return {"nodes": [sub.nodes[n].get("label", n) for n in sub.nodes()], "edges": edges}

    def shortest_path(self, start_entity: str, end_entity: str) -> list[str]:
        src = start_entity.strip().lower()
        tgt = end_entity.strip().lower()
        with self._lock:
            if src in self._graph and tgt in self._graph:
                try:
                    path = nx.shortest_path(self._graph, src, tgt)
                    return [self._graph.nodes[n].get("label", n) for n in path]
                except nx.NetworkXNoPath:
                    return []
        return []

    def relationship_query(self, source_id: str, relation_type: str) -> list[str]:
        src = source_id.strip().lower()
        rtype = relation_type.strip().lower()
        results = []
        with self._lock:
            if src in self._graph:
                for _, tgt, d in self._graph.out_edges(src, data=True):
                    if d.get("relation") == rtype:
                        results.append(self._graph.nodes[tgt].get("label", tgt))
        return results

    def delete_entity(self, entity_id: str) -> bool:
        node = entity_id.strip().lower()
        with self._lock:
            if node in self._graph:
                self._graph.remove_node(node)
                self._save()
                return True
        return False

    def delete_relationship(self, source_id: str, target_id: str, relation_type: str) -> bool:
        src = source_id.strip().lower()
        tgt = target_id.strip().lower()
        with self._lock:
            if self._graph.has_edge(src, tgt):
                self._graph.remove_edge(src, tgt)
                if self._graph.has_edge(tgt, src):
                    self._graph.remove_edge(tgt, src)
                self._save()
                return True
        return False

    def batch_ingest(self, entities: list[dict[str, Any]], relationships: list[dict[str, Any]]) -> bool:
        with self._lock:
            for ent in entities:
                e_id = str(ent.get("entity_id") or ent.get("name") or "").strip().lower()
                lbl = str(ent.get("label") or ent.get("name") or "")
                if e_id:
                    self._graph.add_node(e_id, label=lbl, **(ent.get("properties") or {}))

            for rel in relationships:
                src = str(rel.get("source") or "").strip().lower()
                tgt = str(rel.get("target") or "").strip().lower()
                rtype = str(rel.get("relation") or "near").strip().lower()
                if src and tgt:
                    if not self._graph.has_node(src):
                        self._graph.add_node(src, label=rel.get("source"))
                    if not self._graph.has_node(tgt):
                        self._graph.add_node(tgt, label=rel.get("target"))
                    self._graph.add_edge(src, tgt, relation=rtype)
                    self._graph.add_edge(tgt, src, relation=rtype)
            self._save()
        return True

    def health_check(self) -> bool:
        return True
