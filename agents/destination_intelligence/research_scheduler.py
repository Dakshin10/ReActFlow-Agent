"""
agents/destination_intelligence/research_scheduler.py
------------------------------------------------------
Incremental research scheduler, memory synchronization, and low-value information pruner
for Destination Intelligence System.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field

from langchain_core.documents import Document

from agents.destination_intelligence.claim_extractor import AtomicFact
from agents.destination_intelligence.entity_extractor import ExtractedEntity
from memory.vector_store import get_lane
from memory.graph_store import graph_store

logger = logging.getLogger("research_scheduler")


class DestinationKnowledgeState(BaseModel):
    destination: str
    last_researched_at: str = Field(default_factory=lambda: datetime.now(tz=timezone.utc).isoformat())
    known_facts_count: int = 0
    categories_covered: list[str] = Field(default_factory=list)
    stale_categories: list[str] = Field(default_factory=list)


class DestinationResearchScheduler:
    """Manages incremental knowledge state, memory synchronization, and fact pruning."""

    def prune_low_value_information(
        self,
        facts: list[AtomicFact],
        min_confidence: float = 0.5,
    ) -> list[AtomicFact]:
        """Discards low-confidence (<min_confidence) or trivial/uninformative facts."""
        valuable_facts: list[AtomicFact] = []

        for fact in facts:
            # Filter low confidence
            if fact.confidence < min_confidence:
                logger.debug("[Research Scheduler] Pruning low-confidence fact: '%s' (conf: %.2f)", fact.claim[:40], fact.confidence)
                continue

            # Filter trivial or uninformative claims
            claim_text = fact.claim.strip().lower()
            if len(claim_text) < 10 or claim_text in ("n/a", "no information available", "click here for more"):
                continue

            valuable_facts.append(fact)

        logger.info("[Research Scheduler] Retained %d/%d valuable facts after pruning.", len(valuable_facts), len(facts))
        return valuable_facts

    def sync_memory(
        self,
        destination: str,
        entities: list[ExtractedEntity],
        facts: list[AtomicFact],
    ) -> dict[str, int]:
        """
        Synchronizes verified, valuable facts and entities into Vector Memory (Chroma)
        and Graph Memory (NetworkX/Neo4j Graph Repository).
        """
        dest_clean = destination.strip()
        vector_docs_added = 0
        graph_entities_added = 0

        # 1. Sync to Vector Store
        try:
            store = get_lane("semantic")
            docs_to_add: list[Document] = []
            for fact in facts:
                doc = Document(
                    page_content=f"{fact.entity}: {fact.claim}",
                    metadata={
                        "destination": dest_clean,
                        "entity": fact.entity,
                        "category": fact.category,
                        "source": fact.source,
                        "retrieved_at": fact.retrieved_at,
                        "freshness": fact.freshness,
                        "confidence": fact.confidence,
                        "provenance": fact.provenance,
                    },
                )
                docs_to_add.append(doc)

            if docs_to_add:
                store.add_documents(docs_to_add)
                vector_docs_added = len(docs_to_add)
                logger.info("[Research Scheduler] Added %d facts to Vector Memory.", vector_docs_added)
        except Exception as exc:
            logger.warning("[Research Scheduler] Failed to sync to Vector Memory: %s", exc)

        # 2. Sync to Graph Repository
        try:
            graph_entities = [
                {
                    "entity_id": ent.entity_id,
                    "label": ent.canonical_name,
                    "properties": {
                        "destination": dest_clean,
                        "type": ent.entity_type,
                    },
                }
                for ent in entities
            ]

            graph_relationships = []
            for ent in entities:
                if ent.canonical_name.lower() != dest_clean.lower():
                    rel_type = "near"
                    if ent.entity_type == "transport_hub":
                        rel_type = "connects_to"
                    elif ent.entity_type == "neighborhood":
                        rel_type = "same_city"

                    graph_relationships.append({
                        "source": dest_clean,
                        "target": ent.canonical_name,
                        "relation": rel_type,
                    })

            if graph_entities or graph_relationships:
                graph_store.repo.batch_ingest(
                    entities=graph_entities,
                    relationships=graph_relationships,
                )
                graph_entities_added = len(graph_entities)
                logger.info("[Research Scheduler] Batch ingested %d entities and %d relations into Graph Memory.", len(graph_entities), len(graph_relationships))
        except Exception as exc:
            logger.warning("[Research Scheduler] Failed to sync to Graph Memory: %s", exc)

        return {
            "vector_docs_added": vector_docs_added,
            "graph_entities_added": graph_entities_added,
        }
