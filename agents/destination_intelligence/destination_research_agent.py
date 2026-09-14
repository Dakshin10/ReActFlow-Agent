"""
agents/destination_intelligence/destination_research_agent.py
--------------------------------------------------------------
Production-Grade Autonomous Destination Intelligence Agent for Vazhikaatti_AI.
Executes targeted, incremental research workflows with budget limits, quality scoring,
entity resolution, atomic claim extraction, contradiction detection, claim verification,
and memory updates.
"""

from __future__ import annotations

import logging
import time
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field

from agents.destination_intelligence.research_planner import (
    DestinationResearchPlanner,
    DestinationResearchPlan,
    ResearchBudget,
    ResearchDepth,
)
from agents.destination_intelligence.source_discovery import SourceDiscoveryEngine, DiscoveredSource
from agents.destination_intelligence.source_quality import SourceQualityScorer, ScoredSource
from agents.destination_intelligence.entity_extractor import DestinationEntityExtractor, ExtractedEntity
from agents.destination_intelligence.claim_extractor import DestinationClaimExtractor, AtomicFact
from agents.destination_intelligence.research_scheduler import DestinationResearchScheduler

from services.contradiction_detector import ContradictionDetector, ContradictionItem
from services.claim_verifier import verify_claims

logger = logging.getLogger("destination_research_agent")


class DestinationResearchResult(BaseModel):
    destination: str
    depth: ResearchDepth
    budget: ResearchBudget
    plan: DestinationResearchPlan
    sources: list[ScoredSource] = Field(default_factory=list)
    entities: list[ExtractedEntity] = Field(default_factory=list)
    facts: list[AtomicFact] = Field(default_factory=list)
    contradictions: list[dict[str, Any]] = Field(default_factory=list)
    verified_claims: list[dict[str, Any]] = Field(default_factory=list)
    vector_docs_added: int = 0
    graph_entities_added: int = 0
    execution_time_seconds: float = 0.0


class DestinationResearchAgent:
    """Production-grade autonomous research agent for destination intelligence."""

    def __init__(self):
        self.planner = DestinationResearchPlanner()
        self.discovery = SourceDiscoveryEngine()
        self.quality_scorer = SourceQualityScorer()
        self.entity_extractor = DestinationEntityExtractor()
        self.claim_extractor = DestinationClaimExtractor()
        self.scheduler = DestinationResearchScheduler()
        self.contradiction_detector = ContradictionDetector()

    def research_destination(
        self,
        destination: str,
        depth: ResearchDepth = ResearchDepth.NORMAL,
        budget: Optional[ResearchBudget] = None,
        existing_knowledge: Optional[Dict[str, Any]] = None,
    ) -> DestinationResearchResult:
        t0 = time.time()
        dest_clean = destination.strip()
        effective_budget = budget or ResearchBudget.default_for_depth(depth)

        logger.info("[Destination Agent] Starting %s research for '%s' (budget: %d searches, %d sources).", depth.value, dest_clean, effective_budget.max_searches, effective_budget.max_sources)

        # Step 1 & 2: Create Research Plan & Generate Targeted Queries
        plan = self.planner.create_plan(
            destination=dest_clean,
            depth=depth,
            budget=effective_budget,
            existing_knowledge=existing_knowledge,
        )

        # Step 3: Execute Searches in Parallel
        discovered_sources: list[DiscoveredSource] = self.discovery.discover_sources(
            queries=plan.targeted_queries,
            budget=effective_budget,
        )

        # Step 4 & 5: Score Source Quality & Deduplicate
        scored_sources: list[ScoredSource] = self.quality_scorer.score_sources(discovered_sources)

        # Step 6: Extract Entities
        combined_text = "\n".join([f"{s.title}: {s.snippet}" for s in scored_sources])
        entities: list[ExtractedEntity] = self.entity_extractor.extract_entities(
            text_content=combined_text,
            destination=dest_clean,
        )

        # Step 7, 8, 9: Extract Atomic Claims with Provenance & Freshness
        raw_facts: list[AtomicFact] = self.claim_extractor.extract_atomic_claims(
            sources=scored_sources,
            entities=entities,
            destination=dest_clean,
        )

        # Step 10: Detect Contradictions
        from evidence.models import EvidenceItem
        evidence_items = [
            EvidenceItem(
                evidence_id=f"fact_{i}",
                claim=f.claim,
                source=f.source,
                entities=[f.entity],
                freshness_score=f.freshness,
                confidence=f.confidence,
            )
            for i, f in enumerate(raw_facts)
        ]
        contradictions_raw = self.contradiction_detector.detect_contradictions(
            evidence_items=evidence_items
        )
        contradiction_dicts = [
            c.model_dump() if hasattr(c, "model_dump") else c.dict()
            for c in contradictions_raw
        ]

        # Step 11: Verify Important Claims
        from schemas.research_schema import EvidenceClaim
        claims_for_verifier = [
            EvidenceClaim(
                claim_id=f"fact_{i}",
                claim_text=f.claim,
                entity_id=f.entity,
                entity_ids=[f.entity],
                source_url=f.source,
                retrieved_at=f.retrieved_at,
            )
            for i, f in enumerate(raw_facts)
        ]
        verified_raw = verify_claims(claims=claims_for_verifier)
        verified_dicts = [
            v.model_dump() if hasattr(v, "model_dump") else (v.dict() if hasattr(v, "dict") else str(v))
            for v in verified_raw
        ]

        # Step 14: Discard Low-Value / Low-Confidence Information
        valuable_facts: list[AtomicFact] = self.scheduler.prune_low_value_information(
            facts=raw_facts,
            min_confidence=0.5,
        )

        # Step 12 & 13: Update Vector & Graph Memory
        sync_stats = self.scheduler.sync_memory(
            destination=dest_clean,
            entities=entities,
            facts=valuable_facts,
        )

        elapsed = round(time.time() - t0, 2)
        logger.info("[Destination Agent] Research complete for '%s' in %.2fs. (%d facts, %d vector docs, %d graph nodes).", dest_clean, elapsed, len(valuable_facts), sync_stats["vector_docs_added"], sync_stats["graph_entities_added"])

        return DestinationResearchResult(
            destination=dest_clean,
            depth=depth,
            budget=effective_budget,
            plan=plan,
            sources=scored_sources,
            entities=entities,
            facts=valuable_facts,
            contradictions=contradiction_dicts,
            verified_claims=verified_dicts,
            vector_docs_added=sync_stats["vector_docs_added"],
            graph_entities_added=sync_stats["graph_entities_added"],
            execution_time_seconds=elapsed,
        )
