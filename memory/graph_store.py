"""
memory/graph_store.py
---------------------
Lightweight NetworkX-based destination knowledge graph.

Nodes: destinations, attractions, transport hubs
Edges: "near" | "connects_to" | "same_city"

The graph is populated incrementally by research workers (fire-and-forget
background thread). It is persisted to disk as JSON between sessions.

Public API:
    ingest_findings(findings: list[str]) -> None
    graph_multi_hop_query(start_entity: str, max_hops: int = 2) -> list[str]
"""

from __future__ import annotations

import json
import logging
import os
import threading
import warnings
from pathlib import Path
from typing import Optional

import networkx as nx
from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)

from config.retrieval_config import GRAPH_PERSIST_PATH, GRAPH_EXTRACTION_MODEL

# ---------------------------------------------------------------------------
# Pydantic schema for Groq entity extraction
# ---------------------------------------------------------------------------

class PlaceRelationship(BaseModel):
    source: str = Field(description="Source place/entity name")
    relation: str = Field(description="Relationship type: 'near' | 'connects_to' | 'same_city'")
    target: str = Field(description="Target place/entity name")


class PlaceGraph(BaseModel):
    entities: list[str] = Field(
        default_factory=list,
        description="List of destination/attraction/transport-hub names found in the text",
    )
    relationships: list[PlaceRelationship] = Field(
        default_factory=list,
        description=(
            "Relationships between entities. "
            "relation must be one of: 'near', 'connects_to', 'same_city'."
        ),
    )


# ---------------------------------------------------------------------------
# Graph manager (singleton)
# ---------------------------------------------------------------------------

class TravelGraphStore:
    """Thread-safe NetworkX graph with JSON persistence."""

    _lock = threading.Lock()

    def __init__(self, persist_path: str = GRAPH_PERSIST_PATH):
        self._path = Path(persist_path)
        self._graph: nx.DiGraph = nx.DiGraph()
        self._load()

        # Lazy-loaded Groq extraction chain
        self._extractor: Optional[object] = None

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------

    def _load(self) -> None:
        """Load graph from JSON if it exists."""
        if self._path.exists():
            try:
                with self._path.open("r", encoding="utf-8") as f:
                    data = json.load(f)
                self._graph = nx.node_link_graph(data, directed=True, multigraph=False)
                logger.info(
                    "[graph_store] Loaded graph: %d nodes, %d edges",
                    self._graph.number_of_nodes(),
                    self._graph.number_of_edges(),
                )
            except Exception as exc:
                warnings.warn(f"[graph_store] Could not load graph ({exc}); starting fresh.")
                self._graph = nx.DiGraph()

    def _save(self) -> None:
        """Persist graph to JSON (called within lock)."""
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            data = nx.node_link_data(self._graph, edges="links")
            with self._path.open("w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
        except Exception as exc:
            warnings.warn(f"[graph_store] Could not persist graph: {exc}")

    # ------------------------------------------------------------------
    # Groq extraction chain (lazy-loaded)
    # ------------------------------------------------------------------

    def _get_extractor(self):
        if self._extractor is not None:
            return self._extractor
        try:
            from dotenv import load_dotenv
            load_dotenv()
            from langchain_groq import ChatGroq
            from langchain_core.prompts import ChatPromptTemplate

            llm = ChatGroq(
                model=GRAPH_EXTRACTION_MODEL,
                temperature=0,
                max_retries=3,
            )
            structured_llm = llm.with_structured_output(PlaceGraph)

            prompt = ChatPromptTemplate.from_messages([
                (
                    "system",
                    """You are a travel knowledge graph builder.
Extract all destination names, attractions, and transport hubs from the text.
Identify relationships between them:
  - 'near'         : physically close (same city/area)
  - 'connects_to'  : transport link (train/flight/ferry/bus route exists)
  - 'same_city'    : both in the same city

Return only entities and relationships clearly supported by the text.
Be concise. IMPORTANT: relation field must be exactly one of: near, connects_to, same_city.""",
                ),
                ("human", "{text}"),
            ])

            self._extractor = prompt | structured_llm
            return self._extractor
        except Exception as exc:
            warnings.warn(f"[graph_store] Could not build extractor chain: {exc}")
            return None

    # ------------------------------------------------------------------
    # Graph operations
    # ------------------------------------------------------------------

    def _merge_place_graph(self, place_graph: PlaceGraph) -> None:
        """Add extracted entities and relationships to the NetworkX graph."""
        with self._lock:
            for entity in place_graph.entities:
                node = entity.strip().lower()
                if node and not self._graph.has_node(node):
                    self._graph.add_node(node, label=entity.strip())

            for rel in place_graph.relationships:
                src = rel.source.strip().lower()
                tgt = rel.target.strip().lower()
                rtype = rel.relation.strip().lower()
                if src and tgt and rtype in ("near", "connects_to", "same_city"):
                    if not self._graph.has_node(src):
                        self._graph.add_node(src, label=rel.source.strip())
                    if not self._graph.has_node(tgt):
                        self._graph.add_node(tgt, label=rel.target.strip())
                    # Undirected semantics — add both directions
                    self._graph.add_edge(src, tgt, relation=rtype)
                    self._graph.add_edge(tgt, src, relation=rtype)

            self._save()

    def _extract_and_merge(self, text: str) -> None:
        """Run Groq extraction and merge into graph (called in background thread)."""
        extractor = self._get_extractor()
        if extractor is None:
            return
        try:
            result: PlaceGraph = extractor.invoke({"text": text})
            if result.entities or result.relationships:
                self._merge_place_graph(result)
                logger.debug(
                    "[graph_store] Merged %d entities, %d edges from findings.",
                    len(result.entities),
                    len(result.relationships),
                )
        except Exception as exc:
            warnings.warn(f"[graph_store] Entity extraction failed: {exc}")

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def ingest_findings(self, findings: list[str]) -> None:
        """
        Incrementally populate the graph from a list of research finding strings.
        Runs in a background daemon thread — does NOT block the research node.

        Args:
            findings: List of bullet-point finding strings from ResearchResult.
        """
        if not findings:
            return
        combined = "\n".join(findings)
        thread = threading.Thread(
            target=self._extract_and_merge,
            args=(combined,),
            daemon=True,
            name="graph-ingest",
        )
        thread.start()

    def graph_multi_hop_query(
        self,
        start_entity: str,
        max_hops: int = 2,
    ) -> list[str]:
        """
        Return all node labels reachable from `start_entity` within `max_hops`
        edges. Useful for proximity/relationship queries like
        "what's near X that also fits Y's budget".

        Args:
            start_entity: Starting destination/place name (case-insensitive).
            max_hops:     Maximum graph traversal depth (default 2).

        Returns:
            List of reachable entity labels (strings), excluding the start node.
        """
        start = start_entity.strip().lower()
        if start not in self._graph:
            logger.debug("[graph_store] Entity '%s' not in graph.", start)
            return []

        reachable = set()
        with self._lock:
            try:
                # BFS up to max_hops
                for node in nx.single_source_shortest_path_length(
                    self._graph, start, cutoff=max_hops
                ):
                    if node != start:
                        label = self._graph.nodes[node].get("label", node)
                        reachable.add(label)
            except nx.NetworkXError as exc:
                logger.warning("[graph_store] Multi-hop query failed: %s", exc)

        return sorted(reachable)


# ---------------------------------------------------------------------------
# Module-level singleton
# ---------------------------------------------------------------------------

graph_store = TravelGraphStore()
