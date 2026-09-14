"""
agents/destination_intelligence/entity_extractor.py
---------------------------------------------------
Travel entity extraction and resolution engine for Destination Intelligence System.
Extracts attractions, restaurants, neighborhoods, transport hubs, and events.
"""

from __future__ import annotations

import logging
import re
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field

from services.entity_resolution import resolve_and_deduplicate_entities

logger = logging.getLogger("entity_extractor")


class ExtractedEntity(BaseModel):
    entity_id: str
    name: str
    canonical_name: str
    entity_type: str = Field(description="attraction | restaurant | neighborhood | transport_hub | event | city")
    destination: str
    properties: dict[str, Any] = Field(default_factory=dict)


class DestinationEntityExtractor:
    """Extracts named travel entities from research snippets."""

    def extract_entities(
        self,
        text_content: str,
        destination: str,
    ) -> list[ExtractedEntity]:
        if not text_content:
            return []

        dest_clean = destination.strip()
        entities: list[ExtractedEntity] = []
        seen_names: set[str] = set()

        # 1. Regex heuristic entity extraction for proper nouns & travel terms
        # Match capitalized noun phrases (e.g. "Senso-ji Temple", "Tokyo Station", "Shinjuku District")
        pattern = r"\b([A-Z][a-zA-Z0-9\'-]+(?:\s+[A-Z][a-zA-Z0-9\'-]+){0,3})\b"
        matches = re.findall(pattern, text_content)

        ignore_terms = {
            "The", "A", "An", "In", "On", "At", "To", "For", "With", "By", "From",
            "Tokyo", "Kyoto", "Osaka", "Japan", "Travel", "Guide", "Best", "Top",
            "Overview", "High", "Low", "Many", "Some", "Official", "Info", "Contact"
        }

        for match in matches:
            clean = match.strip()
            if len(clean) < 3 or clean in ignore_terms:
                continue

            lower_name = clean.lower()
            if lower_name in seen_names:
                continue

            # Classify entity type
            entity_type = "attraction"
            if any(w in lower_name for w in ["station", "airport", "subway", "terminal", "express", "line"]):
                entity_type = "transport_hub"
            elif any(w in lower_name for w in ["restaurant", "ramen", "cafe", "bistro", "izakaya", "dining", "bar", "sushi"]):
                entity_type = "restaurant"
            elif any(w in lower_name for w in ["district", "area", "neighborhood", "quarter", "ward", "street"]):
                entity_type = "neighborhood"
            elif any(w in lower_name for w in ["festival", "event", "parade", "marathon", "exhibition", "show"]):
                entity_type = "event"
            elif any(w in lower_name for w in ["temple", "shrine", "park", "museum", "castle", "tower", "garden", "market"]):
                entity_type = "attraction"

            seen_names.add(lower_name)
            eid = f"{dest_clean.lower()}_{entity_type}_{re.sub(r'[^a-z0-9]', '_', lower_name)}"
            
            entities.append(
                ExtractedEntity(
                    entity_id=eid,
                    name=clean,
                    canonical_name=clean,
                    entity_type=entity_type,
                    destination=dest_clean,
                    properties={"extracted_from": text_content[:100]},
                )
            )

            if len(entities) >= 15:
                break

        # Fallback if no entities extracted: create destination city entity
        if not entities:
            eid = f"{dest_clean.lower()}_city_{dest_clean.lower()}"
            entities.append(
                ExtractedEntity(
                    entity_id=eid,
                    name=dest_clean,
                    canonical_name=dest_clean,
                    entity_type="city",
                    destination=dest_clean,
                    properties={},
                )
            )

        logger.info("[Entity Extractor] Extracted %d entities for '%s'.", len(entities), dest_clean)
        return entities
