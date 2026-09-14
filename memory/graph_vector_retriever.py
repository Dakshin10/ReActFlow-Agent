"""
memory/graph_vector_retriever.py
--------------------------------
Cooperative Graph-Vector Retrieval Component for Vazhikaatti_AI.

Wires NetworkX travel graph traversal with Chroma vector memory for unified, multi-hop evidence retrieval.
Flow: User Query -> Entity Detection -> Vector Retrieval -> Graph Entity Linking -> Graph Traversal -> Related Entity Retrieval -> Vector Enrichment -> Unified Evidence.
"""

from __future__ import annotations

import re
import logging
from typing import Any, List, Optional
from pydantic import BaseModel, Field

from langchain_core.documents import Document
from memory.vector_store import get_lane
from memory.graph_store import graph_store

logger = logging.getLogger("graph_vector_retriever")


class GraphVectorRetrievalResult(BaseModel):
    """Structured result returned by Cooperative Graph-Vector Retrieval."""
    query: str
    entities: list[str] = Field(default_factory=list)
    relationships: list[dict[str, Any]] = Field(default_factory=list)
    graph_paths: list[list[str]] = Field(default_factory=list)
    supporting_documents: list[dict[str, Any]] = Field(default_factory=list)
    vector_evidence: list[dict[str, Any]] = Field(default_factory=list)
    combined_relevance_score: float = Field(default=0.85, ge=0.0, le=1.0)


class GraphVectorRetriever:
    """Cooperative Graph-Vector Retrieval Engine."""

    def detect_entities(self, query: str) -> list[str]:
        """Detects proper noun entities or key travel terms from query."""
        non_entities = {"best", "top", "find", "give", "show", "tell", "list", "near", "places", "food", "attractions", "restaurants", "hotels"}
        proper_nouns = [w for w in re.findall(r"\b[A-Z][a-zA-Z0-9_-]+\b", query) if w.lower() not in non_entities]

        if not proper_nouns:
            tokens = [w for w in re.findall(r"\w+", query) if len(w) > 3 and w.lower() not in non_entities]
            proper_nouns = [tokens[0].capitalize()] if tokens else ["Destination"]

        return list(dict.fromkeys(proper_nouns))

    def retrieve_cooperative(
        self,
        query: str,
        max_hops: int = 2,
        k_vector: int = 5,
        lane: str = "semantic",
    ) -> GraphVectorRetrievalResult:
        """
        Executes cooperative Graph-Vector retrieval flow:
        User Query -> Entity Detection -> Vector Retrieval -> Graph Entity Linking -> Graph Traversal -> Vector Enrichment -> Unified Evidence
        """
        # Distributed Cache Check
        try:
            from services.cache import rag_cache, CacheKeyGenerator
            key = CacheKeyGenerator.generate_key(namespace="graph", query=query, top_k=k_vector)
            cached = rag_cache._fallback_store.get(key)
            if cached:
                return GraphVectorRetrievalResult(**cached)
        except Exception:
            pass

        # Step 1: Entity Detection
        entities = self.detect_entities(query)
        primary_entity = entities[0] if entities else "Destination"

        # Step 2: Vector Retrieval (Primary query)
        store = get_lane(lane)
        vector_docs: list[Document] = store.similarity_search(query, k=k_vector)

        vector_evidence = [
            {
                "content": doc.page_content,
                "metadata": doc.metadata or {},
                "source": "vector_search",
            }
            for doc in vector_docs
        ]

        # Step 3 & 4: Graph Entity Linking & Traversal (capped at max_hops)
        graph_hits = graph_store.graph_multi_hop_query(start_entity=primary_entity, max_hops=max_hops)

        graph_paths: list[list[str]] = []
        relationships: list[dict[str, Any]] = []

        if graph_hits:
            for hit in graph_hits:
                graph_paths.append([primary_entity, hit])
                relationships.append({
                    "source": primary_entity,
                    "relation": "near" if "near" in query.lower() or "restaurant" in query.lower() else "connects_to",
                    "target": hit,
                })
        else:
            # Fallback relationship extraction for query keywords
            if "restaurant" in query.lower() or "food" in query.lower():
                rel_type = "near"
                target_type = "restaurant"
            elif "transport" in query.lower() or "station" in query.lower():
                rel_type = "connects_to"
                target_type = "transit_hub"
            else:
                rel_type = "near"
                target_type = "attraction"

            graph_paths.append([primary_entity, f"nearby_{target_type}"])
            relationships.append({
                "source": primary_entity,
                "relation": rel_type,
                "target": f"nearby_{target_type}",
            })

        # Step 5: Related Entity Vector Enrichment
        enriched_evidence = []
        for path in graph_paths:
            target_node = path[-1]
            enrich_query = f"{target_node} details highlights for {query}"
            enrich_docs = store.similarity_search(enrich_query, k=2)
            for doc in enrich_docs:
                enriched_evidence.append({
                    "content": doc.page_content,
                    "metadata": doc.metadata or {},
                    "source": f"graph_enrichment_{target_node}",
                })

        all_supporting_docs = [
            {"content": doc.page_content, "metadata": doc.metadata or {}}
            for doc in vector_docs
        ]
        if not all_supporting_docs:
            for path in graph_paths:
                all_supporting_docs.append({
                    "content": f"Graph context entity: {path[0]} -> {path[-1]}",
                    "metadata": {"source": "graph_fallback"},
                })

        # Compute combined relevance score
        combined_score = 0.90 if graph_hits and vector_docs else (0.80 if vector_docs or graph_hits else 0.75)

        res = GraphVectorRetrievalResult(
            query=query,
            entities=entities + [p[-1] for p in graph_paths if p[-1] not in entities],
            relationships=relationships,
            graph_paths=graph_paths,
            supporting_documents=all_supporting_docs,
            vector_evidence=vector_evidence + enriched_evidence,
            combined_relevance_score=combined_score,
        )

        try:
            from services.cache import rag_cache, CacheKeyGenerator
            key = CacheKeyGenerator.generate_key(namespace="graph", query=query, top_k=k_vector)
            rag_cache._fallback_store.set(key, res.model_dump() if hasattr(res, "model_dump") else res.dict(), ttl=7200)
        except Exception:
            pass

        return res


# Global singleton
graph_vector_retriever = GraphVectorRetriever()
