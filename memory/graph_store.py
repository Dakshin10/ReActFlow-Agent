"""
memory/graph_store.py
---------------------
Travel Knowledge Graph store for Vazhikaatti_AI.
Uses BaseGraphRepository abstraction supporting NetworkX and Neo4j backends.

Nodes: destinations, attractions, transport hubs
Edges: "near" | "connects_to" | "same_city"

Public API:
    ingest_findings(findings: list[str]) -> None
    graph_multi_hop_query(start_entity: str, max_hops: int = 2) -> list[str]
"""

from __future__ import annotations

import logging
import threading
import warnings
from typing import Optional

from pydantic import BaseModel, Field

from config.retrieval_config import GRAPH_EXTRACTION_MODEL
from memory.graph import BaseGraphRepository, get_graph_repository

logger = logging.getLogger(__name__)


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
# Graph manager (singleton wrapping repository abstraction)
# ---------------------------------------------------------------------------

class TravelGraphStore:
    """Graph manager wrapping BaseGraphRepository abstraction."""

    def __init__(self, repository: Optional[BaseGraphRepository] = None):
        self.repo: BaseGraphRepository = repository or get_graph_repository()
        # Lazy-loaded Groq extraction chain
        self._extractor: Optional[object] = None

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
    # Graph operations via repository
    # ------------------------------------------------------------------

    def _merge_place_graph(self, place_graph: PlaceGraph) -> None:
        """Ingest extracted entities and relationships using graph repository batch ingest."""
        entities = [
            {
                "entity_id": entity.strip().lower(),
                "label": entity.strip(),
                "properties": {"name": entity.strip()},
            }
            for entity in place_graph.entities
            if entity.strip()
        ]

        relationships = [
            {
                "source": rel.source.strip(),
                "target": rel.target.strip(),
                "relation": rel.relation.strip().lower(),
            }
            for rel in place_graph.relationships
            if rel.source.strip() and rel.target.strip() and rel.relation.strip().lower() in ("near", "connects_to", "same_city")
        ]

        self.repo.batch_ingest(entities=entities, relationships=relationships)

    def _extract_and_merge(self, text: str) -> None:
        """Run Groq extraction and merge into graph repository."""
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
        Runs in a background daemon thread — does NOT block research execution.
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
        Return all node labels reachable from `start_entity` within `max_hops` depth.
        Delegates directly to repository abstraction.
        """
        return self.repo.multi_hop_query(start_entity=start_entity, max_hops=max_hops)


# ---------------------------------------------------------------------------
# Singleton graph store
# ---------------------------------------------------------------------------

graph_store = TravelGraphStore()
