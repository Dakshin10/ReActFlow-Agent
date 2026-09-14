"""
agents/destination_intelligence/claim_extractor.py
---------------------------------------------------
Atomic claim extraction engine for Destination Intelligence System.
Extracts atomic facts with mandatory metadata: source, retrieved_at, source_date,
freshness, confidence, provenance, entity, and claim.
"""

from __future__ import annotations

import logging
import re
from datetime import datetime, timezone
from typing import List, Optional
from pydantic import BaseModel, Field

from agents.destination_intelligence.source_quality import ScoredSource
from agents.destination_intelligence.entity_extractor import ExtractedEntity

logger = logging.getLogger("claim_extractor")


class AtomicFact(BaseModel):
    source: str = Field(description="Source URL or publisher domain")
    retrieved_at: str = Field(description="ISO timestamp when fact was retrieved")
    source_date: Optional[str] = Field(default=None, description="Publication date of source if available")
    freshness: float = Field(default=1.0, ge=0.0, le=1.0)
    confidence: float = Field(default=0.75, ge=0.0, le=1.0)
    provenance: str = Field(description="Search task or query provenance")
    entity: str = Field(description="Associated entity name or canonical ID")
    claim: str = Field(description="Atomic fact statement")
    category: str = Field(default="general", description="Travel category")


class DestinationClaimExtractor:
    """Deconstructs research text into structured atomic claims with provenance."""

    def extract_atomic_claims(
        self,
        sources: list[ScoredSource],
        entities: list[ExtractedEntity],
        destination: str,
    ) -> list[AtomicFact]:
        if not sources:
            return []

        dest_clean = destination.strip()
        atomic_facts: list[AtomicFact] = []
        seen_claims: set[str] = set()

        entity_names = [e.canonical_name for e in entities] if entities else [dest_clean]

        for src in sources:
            snippet = src.snippet.strip()
            if not snippet:
                continue

            # Split snippet into sentence-like clauses
            sentences = [s.strip() for s in re.split(r"[.!?;\n]+", snippet) if len(s.strip()) > 15]

            for sent in sentences:
                clean_sent = re.sub(r"\s+", " ", sent)
                lower_sent = clean_sent.lower()

                if lower_sent in seen_claims:
                    continue
                seen_claims.add(lower_sent)

                # Match sentence to closest entity or fallback to destination
                matched_entity = dest_clean
                for ent_name in entity_names:
                    if ent_name.lower() in lower_sent:
                        matched_entity = ent_name
                        break

                # Infer category from sentence keywords
                category = "general"
                if any(w in lower_sent for w in ["price", "cost", "yen", "dollar", "ticket", "fee", "budget"]):
                    category = "prices"
                elif any(w in lower_sent for w in ["train", "metro", "bus", "pass", "transit", "subway"]):
                    category = "transportation"
                elif any(w in lower_sent for w in ["food", "ramen", "sushi", "dining", "restaurant", "eat"]):
                    category = "restaurants"
                elif any(w in lower_sent for w in ["closed", "renovation", "maintenance", "restriction"]):
                    category = "closures"
                elif any(w in lower_sent for w in ["weather", "temp", "rain", "season", "snow", "sun"]):
                    category = "weather"
                elif any(w in lower_sent for w in ["safe", "advisory", "crime", "avoid", "caution"]):
                    category = "safety_advisories"

                # Calculate confidence incorporating source composite quality
                claim_confidence = round(min(1.0, src.composite_quality_score * 1.05), 3)

                fact = AtomicFact(
                    source=src.url,
                    retrieved_at=src.retrieved_at,
                    source_date=datetime.now(tz=timezone.utc).strftime("%Y-%m-%d"),
                    freshness=src.freshness_score,
                    confidence=claim_confidence,
                    provenance=f"Query: {src.query_used or 'Destination Research'}",
                    entity=matched_entity,
                    claim=clean_sent,
                    category=category,
                )
                atomic_facts.append(fact)

                if len(atomic_facts) >= 30:
                    break

            if len(atomic_facts) >= 30:
                break

        logger.info("[Claim Extractor] Extracted %d atomic facts across %d sources.", len(atomic_facts), len(sources))
        return atomic_facts
