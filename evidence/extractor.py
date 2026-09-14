"""
evidence/extractor.py
---------------------
Evidence Extraction Component for Vazhikaatti_AI.
Converts raw retrieved documents into grounded, atomic EvidenceItem claims.
"""

from __future__ import annotations

import re
import uuid
from datetime import datetime, timezone
from typing import Any, Sequence

from evidence.models import EvidenceItem
from services.evidence_extractor import (
    extract_all_structured_values,
    verify_claim_against_snippet,
)


class EvidenceExtractor:
    """
    Extracts atomic factual claims from raw document texts, chunks, or search results.
    Strictly enforces anti-hallucination grounding so every claim retains supporting text.
    """

    def __init__(self, strict_grounding: bool = True):
        self.strict_grounding = strict_grounding

    def extract_from_text(
        self,
        text: str,
        source: str = "unknown_source",
        source_type: str = "document",
        source_url: str | None = None,
        document_id: str = "doc-01",
        source_date: str | None = None,
        retrieval_score: float = 1.0,
        metadata: dict[str, Any] | None = None,
    ) -> list[EvidenceItem]:
        """Extracts grounded EvidenceItems from a single document or chunk text."""
        if not text or not text.strip():
            return []

        meta = metadata or {}
        now_iso = datetime.now(tz=timezone.utc).isoformat()
        retrieved_at = meta.get("retrieved_at") or now_iso

        # Split text into atomic sentence units
        sentences = [s.strip() for s in re.split(r"[.\n;]+", text) if len(s.strip()) > 8]
        if not sentences:
            sentences = [text.strip()]

        evidence_items: list[EvidenceItem] = []

        for sentence in sentences:
            structured = extract_all_structured_values(sentence)
            is_verified, reason = verify_claim_against_snippet(sentence, structured, text)

            if not is_verified and self.strict_grounding:
                # Skip unverified sentences that fail grounding against document text
                continue

            # Extract proper nouns for entities
            proper_nouns = [
                w.strip() for w in re.findall(r"\b[A-Z][a-zA-Z0-9_-]{2,}\b", sentence)
                if w.lower() not in {"this", "that", "the", "from", "with", "when", "where", "what"}
            ]
            entities = list(dict.fromkeys(proper_nouns))

            # Build relationships if entities > 1
            relationships = []
            if len(entities) >= 2:
                relationships.append({
                    "subject": entities[0],
                    "relation": "associated_with",
                    "object": entities[1],
                })

            ev_id = f"ev-{uuid.uuid4().hex[:8]}"
            item = EvidenceItem(
                evidence_id=ev_id,
                claim=sentence,
                supporting_text=sentence,
                source=source,
                source_type=source_type,
                source_url=source_url or meta.get("url"),
                document_id=document_id,
                retrieved_at=retrieved_at,
                source_date=source_date or meta.get("source_date"),
                freshness_score=float(meta.get("freshness_score", 1.0)),
                retrieval_score=retrieval_score,
                confidence=0.95 if is_verified else 0.70,
                entities=entities,
                relationships=relationships,
                temporal_validity="current",
                citation_metadata={
                    "source_title": source,
                    "url": source_url or meta.get("url", ""),
                    "reasoning": reason,
                    "extracted_values": structured,
                },
            )
            evidence_items.append(item)

        return evidence_items

    def extract_from_documents(
        self,
        documents: Sequence[Any],
        source_type: str = "document",
    ) -> list[EvidenceItem]:
        """Extracts EvidenceItems across a collection of retrieved Document or RetrievedChunk objects."""
        all_items: list[EvidenceItem] = []

        for i, doc in enumerate(documents):
            if hasattr(doc, "page_content"):
                text = doc.page_content
                meta = doc.metadata or {}
                doc_id = str(meta.get("document_id") or meta.get("source_id") or f"doc-{i+1}")
                src = str(meta.get("source") or meta.get("title") or "vector_store")
                src_url = meta.get("url")
                score = float(meta.get("score", 1.0))
            elif hasattr(doc, "content"):  # RetrievedChunk or dict
                text = getattr(doc, "content")
                doc_id = getattr(doc, "document_id", f"doc-{i+1}")
                src = getattr(doc, "source", "retrieved_chunk")
                src_url = getattr(doc, "source_url", None)
                score = getattr(doc, "final_score", getattr(doc, "score", 1.0))
                meta = getattr(doc, "metadata", {}) or {}
            elif isinstance(doc, dict):
                text = doc.get("content") or doc.get("snippet") or ""
                doc_id = str(doc.get("document_id") or doc.get("source_id") or f"doc-{i+1}")
                src = str(doc.get("source") or doc.get("source_type") or "dict_source")
                src_url = doc.get("source_url") or doc.get("url")
                score = float(doc.get("score", 1.0))
                meta = doc.get("metadata") or {}
            else:
                continue

            extracted = self.extract_from_text(
                text=text,
                source=src,
                source_type=source_type,
                source_url=src_url,
                document_id=doc_id,
                retrieval_score=score,
                metadata=meta,
            )
            all_items.extend(extracted)

        return all_items


def extract_evidence_items(
    documents: Sequence[Any],
    source_type: str = "document",
    strict_grounding: bool = True,
) -> list[EvidenceItem]:
    """Convenience function for evidence item extraction."""
    extractor = EvidenceExtractor(strict_grounding=strict_grounding)
    return extractor.extract_from_documents(documents=documents, source_type=source_type)
