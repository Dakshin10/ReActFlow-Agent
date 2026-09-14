"""
evidence/evidence_store.py
-----------------------
Thread-safe Evidence Store for Vazhikaatti_AI.
Manages storage, deduplication, entity querying, and multi-source claim clustering.
"""

from __future__ import annotations

import threading
import uuid
from typing import Any, Optional

from evidence.models import EvidenceItem, ClaimCluster


class EvidenceStore:
    """Thread-safe store for managing EvidenceItems and multi-source ClaimClusters."""

    def __init__(self):
        self._lock = threading.Lock()
        self._items: dict[str, EvidenceItem] = {}
        self._clusters: dict[str, ClaimCluster] = {}

    def add_evidence(self, item: EvidenceItem) -> str:
        """Adds an EvidenceItem to the store."""
        with self._lock:
            self._items[item.evidence_id] = item
            return item.evidence_id

    def add_evidence_items(self, items: list[EvidenceItem]) -> list[str]:
        """Adds multiple EvidenceItems to the store."""
        added_ids = []
        with self._lock:
            for item in items:
                self._items[item.evidence_id] = item
                added_ids.append(item.evidence_id)
        return added_ids

    def get_evidence(self, evidence_id: str) -> Optional[EvidenceItem]:
        """Retrieves a single EvidenceItem by ID."""
        with self._lock:
            return self._items.get(evidence_id)

    def get_all_evidence(self) -> list[EvidenceItem]:
        """Returns all EvidenceItems in the store."""
        with self._lock:
            return list(self._items.values())

    def clear(self) -> None:
        """Clears all stored evidence and clusters."""
        with self._lock:
            self._items.clear()
            self._clusters.clear()

    def deduplicate_evidence(self) -> list[EvidenceItem]:
        """
        Deduplicates evidence items based on claim content similarity.
        Keeps the item with higher confidence/retrieval score.
        """
        with self._lock:
            deduped: dict[str, EvidenceItem] = {}
            for item in self._items.values():
                key = item.claim.strip().lower()[:150]
                if key not in deduped or item.confidence > deduped[key].confidence:
                    deduped[key] = item

            self._items = {item.evidence_id: item for item in deduped.values()}
            return list(self._items.values())

    def link_multiple_sources_for_claim(self, claim_text: str) -> ClaimCluster:
        """
        Finds all evidence items supporting the given claim_text across different sources
        and groups them into a ClaimCluster.
        """
        claim_norm = claim_text.strip().lower()
        matching_items: list[EvidenceItem] = []

        with self._lock:
            for item in self._items.values():
                if item.claim.strip().lower() in claim_norm or claim_norm in item.claim.strip().lower():
                    matching_items.append(item)

        sources = {item.source for item in matching_items}
        cluster_id = f"cluster-{uuid.uuid4().hex[:8]}"

        # Compute aggregate confidence score
        if matching_items:
            avg_conf = sum(i.confidence for i in matching_items) / len(matching_items)
            boost = min(0.2, 0.05 * (len(sources) - 1))
            final_conf = min(1.0, round(avg_conf + boost, 2))
        else:
            final_conf = 1.0

        cluster = ClaimCluster(
            cluster_id=cluster_id,
            canonical_claim=claim_text,
            evidence_items=matching_items,
            supporting_sources_count=len(sources),
            confidence_score=final_conf,
        )

        with self._lock:
            self._clusters[cluster_id] = cluster

        return cluster

    def query_by_entity(self, entity_name: str) -> list[EvidenceItem]:
        """Returns all EvidenceItems associated with entity_name."""
        ent_low = entity_name.strip().lower()
        results = []
        with self._lock:
            for item in self._items.values():
                if any(ent_low in e.lower() for e in item.entities):
                    results.append(item)
        return results

    def query_by_source(self, source_name: str) -> list[EvidenceItem]:
        """Returns all EvidenceItems from source_name."""
        src_low = source_name.strip().lower()
        results = []
        with self._lock:
            for item in self._items.values():
                if src_low in item.source.lower() or src_low in item.source_type.lower():
                    results.append(item)
        return results


# Global singleton instance
global_evidence_store = EvidenceStore()
