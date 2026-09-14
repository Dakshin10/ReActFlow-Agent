"""
agents/destination_intelligence/source_quality.py
--------------------------------------------------
Source quality evaluation engine for Destination Intelligence System.
Scores source authority, domain trust, freshness, and relevance.
"""

from __future__ import annotations

import logging
from typing import List
from pydantic import BaseModel, Field

from agents.destination_intelligence.source_discovery import DiscoveredSource
from services.source_authority import evaluate_source_authority
from services.fact_freshness import evaluate_fact_freshness

logger = logging.getLogger("source_quality")

HIGH_TRUST_DOMAINS = {
    "japan-guide.com", "lonelyplanet.com", "tripadvisor.com", "wikitravel.org",
    "wikivoyage.org", "timeout.com", "booking.com", "japan.travel",
    "gotokyo.org", "visitkyoto.travel", "gov.uk", "state.gov", "cdc.gov",
    "jrpass.com", "japanrailpass.net", "official-tourism.org",
}


class ScoredSource(DiscoveredSource):
    authority_score: float = Field(default=0.5, ge=0.0, le=1.0)
    freshness_score: float = Field(default=1.0, ge=0.0, le=1.0)
    relevance_score: float = Field(default=0.8, ge=0.0, le=1.0)
    composite_quality_score: float = Field(default=0.7, ge=0.0, le=1.0)
    is_trusted_domain: bool = Field(default=False)


class SourceQualityScorer:
    """Evaluates source credibility, authority, freshness, and relevance."""

    def score_sources(self, sources: list[DiscoveredSource]) -> list[ScoredSource]:
        scored: list[ScoredSource] = []

        for src in sources:
            domain = src.publisher.lower()
            is_trusted = any(td in domain for td in HIGH_TRUST_DOMAINS)

            # Evaluate authority using services/source_authority.py
            auth_info = evaluate_source_authority(src.url)
            authority = auth_info.get("score", 0.5)
            if is_trusted:
                authority = max(authority, 0.85)

            # Evaluate freshness using services/fact_freshness.py
            freshness_info = evaluate_fact_freshness(retrieved_at=src.retrieved_at)
            freshness = freshness_info.get("score", 1.0)

            # Relevance heuristic based on snippet length and keywords
            rel_score = 0.85 if len(src.snippet) > 50 else 0.60

            # Composite quality score calculation
            composite = round((0.40 * authority) + (0.30 * freshness) + (0.30 * rel_score), 3)

            scored_item = ScoredSource(
                url=src.url,
                title=src.title,
                snippet=src.snippet,
                publisher=src.publisher,
                query_used=src.query_used,
                retrieved_at=src.retrieved_at,
                authority_score=round(authority, 3),
                freshness_score=round(freshness, 3),
                relevance_score=round(rel_score, 3),
                composite_quality_score=composite,
                is_trusted_domain=is_trusted,
            )
            scored.append(scored_item)

        # Sort descending by composite quality score
        scored.sort(key=lambda s: s.composite_quality_score, reverse=True)
        logger.info("[Source Quality] Scored %d sources. Top score: %.2f", len(scored), scored[0].composite_quality_score if scored else 0.0)
        return scored
