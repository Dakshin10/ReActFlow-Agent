"""
tests/test_destination_intelligence.py
---------------------------------------
Comprehensive unit and integration test suite for Autonomous Destination Intelligence System.
"""

from __future__ import annotations

import tempfile
from unittest.mock import MagicMock, patch

import pytest

from agents.destination_intelligence import (
    AtomicFact,
    DestinationClaimExtractor,
    DestinationEntityExtractor,
    DestinationKnowledgeState,
    DestinationResearchAgent,
    DestinationResearchPlan,
    DestinationResearchPlanner,
    DestinationResearchResult,
    DestinationResearchScheduler,
    DiscoveredSource,
    ExtractedEntity,
    ResearchBudget,
    ResearchCategory,
    ResearchDepth,
    ScoredSource,
    SourceDiscoveryEngine,
    SourceQualityScorer,
)
from memory.graph.networkx_repository import NetworkXGraphRepository
from memory.graph_store import TravelGraphStore


def test_research_planner_depth_budgets_and_gap_analysis():
    planner = DestinationResearchPlanner()

    # Test Light Depth Defaults
    plan_light = planner.create_plan("Tokyo", depth=ResearchDepth.LIGHT)
    assert plan_light.depth == ResearchDepth.LIGHT
    assert plan_light.budget.max_sources == 3
    assert len(plan_light.targeted_queries) <= 3
    assert len(plan_light.missing_categories) > 0

    # Test Deep Depth Defaults
    plan_deep = planner.create_plan("Kyoto", depth=ResearchDepth.DEEP)
    assert plan_deep.depth == ResearchDepth.DEEP
    assert plan_deep.budget.max_sources == 20
    assert len(plan_deep.targeted_queries) <= 15

    # Test Incremental Gap Analysis with existing knowledge
    existing_k = {
        "attractions": {"updated_at": "2026-09-12T10:00:00Z"},
        "weather": {"updated_at": "2025-01-01T10:00:00Z"}, # stale
    }
    plan_gap = planner.create_plan("Osaka", depth=ResearchDepth.NORMAL, existing_knowledge=existing_k)
    assert "attractions: up to date" in plan_gap.already_known
    assert "weather" in plan_gap.stale_categories
    assert "restaurants" in plan_gap.missing_categories


def test_source_discovery_normalization_and_deduplication():
    engine = SourceDiscoveryEngine()

    raw_sources = [
        DiscoveredSource(
            url="https://www.japan-guide.com/e/e2164.html?utm_source=test&ref=123",
            title="Tokyo Travel Guide",
            snippet="Tokyo is Japan's bustling capital.",
            publisher="japan-guide.com",
            query_used="Tokyo attractions",
        ),
        DiscoveredSource(
            url="https://www.japan-guide.com/e/e2164.html/",
            title="Tokyo Travel Guide Duplicate",
            snippet="Tokyo travel tips.",
            publisher="japan-guide.com",
            query_used="Tokyo attractions",
        ),
    ]

    with patch.object(engine, "_execute_single_query", return_value=raw_sources):
        budget = ResearchBudget(max_sources=5, max_searches=1)
        discovered = engine.discover_sources(["Tokyo attractions"], budget=budget)
        
        # Verify deduplication & URL normalization
        assert len(discovered) == 1
        assert "utm_source" not in discovered[0].url
        assert discovered[0].url.endswith("e2164.html")


def test_source_quality_scorer():
    scorer = SourceQualityScorer()

    sources = [
        DiscoveredSource(
            url="https://www.gotokyo.org/en/index.html",
            title="Official Tokyo Tourism",
            snippet="Official travel guide to Tokyo sights, hotels, and subway passes.",
            publisher="gotokyo.org",
        ),
        DiscoveredSource(
            url="https://randomblog12345.com/post",
            title="My Random Blog",
            snippet="Short blog snippet.",
            publisher="randomblog12345.com",
        ),
    ]

    scored = scorer.score_sources(sources)
    assert len(scored) == 2
    assert scored[0].is_trusted_domain is True
    assert scored[0].composite_quality_score > scored[1].composite_quality_score


def test_entity_extractor():
    extractor = DestinationEntityExtractor()

    sample_text = (
        "Senso-ji Temple is a famous ancient Buddhist temple located in Asakusa District, Tokyo. "
        "Take the Tokyo Metro Ginza Line to Asakusa Station. Enjoy ramen at Ichiran Ramen."
    )

    entities = extractor.extract_entities(sample_text, destination="Tokyo")
    assert len(entities) > 0

    entity_names = [e.canonical_name for e in entities]
    assert any("Senso-ji" in name or "Asakusa" in name for name in entity_names)

    types = [e.entity_type for e in entities]
    assert "attraction" in types or "neighborhood" in types or "transport_hub" in types or "restaurant" in types


def test_claim_extractor_metadata_schema():
    extractor = DestinationClaimExtractor()

    source = ScoredSource(
        url="https://www.japan-guide.com/e/e2164.html",
        title="Tokyo Guide",
        snippet="Senso-ji Temple opens daily at 6:00 AM with free admission. The Tokyo Metro daily pass costs 800 yen.",
        publisher="japan-guide.com",
        query_used="Tokyo attractions prices",
        composite_quality_score=0.92,
        freshness_score=0.95,
    )

    entities = [
        ExtractedEntity(
            entity_id="tokyo_attraction_sensoji",
            name="Senso-ji Temple",
            canonical_name="Senso-ji Temple",
            entity_type="attraction",
            destination="Tokyo",
        )
    ]

    facts = extractor.extract_atomic_claims([source], entities, destination="Tokyo")
    assert len(facts) > 0

    fact = facts[0]
    # Verify strict AtomicFact metadata schema
    assert hasattr(fact, "source") and fact.source == "https://www.japan-guide.com/e/e2164.html"
    assert hasattr(fact, "retrieved_at") and isinstance(fact.retrieved_at, str)
    assert hasattr(fact, "source_date")
    assert hasattr(fact, "freshness") and fact.freshness == 0.95
    assert hasattr(fact, "confidence") and fact.confidence > 0.5
    assert hasattr(fact, "provenance")
    assert hasattr(fact, "entity")
    assert hasattr(fact, "claim") and len(fact.claim) > 5


def test_research_scheduler_pruning_and_memory_sync():
    scheduler = DestinationResearchScheduler()

    facts = [
        AtomicFact(
            source="https://trusted.org",
            retrieved_at="2026-09-13T12:00:00Z",
            freshness=0.9,
            confidence=0.85,
            provenance="Query: Tokyo",
            entity="Tokyo Tower",
            claim="Tokyo Tower is an observation and communications tower in Shibakoen district.",
            category="attractions",
        ),
        AtomicFact(
            source="https://untrusted.com",
            retrieved_at="2026-09-13T12:00:00Z",
            freshness=0.1,
            confidence=0.30, # Low confidence
            provenance="Query: Tokyo",
            entity="Unknown",
            claim="N/A", # Low value
            category="general",
        ),
    ]

    pruned = scheduler.prune_low_value_information(facts, min_confidence=0.5)
    assert len(pruned) == 1
    assert pruned[0].entity == "Tokyo Tower"

    with tempfile.TemporaryDirectory() as tmp_dir:
        repo = NetworkXGraphRepository(persist_path=f"{tmp_dir}/graph.json")
        store_inst = TravelGraphStore(repository=repo)

        mock_vector_lane = MagicMock()

        entities = [
            ExtractedEntity(
                entity_id="tokyo_attraction_tokyotower",
                name="Tokyo Tower",
                canonical_name="Tokyo Tower",
                entity_type="attraction",
                destination="Tokyo",
            )
        ]

        with patch("agents.destination_intelligence.research_scheduler.graph_store", store_inst), \
             patch("agents.destination_intelligence.research_scheduler.get_lane", return_value=mock_vector_lane):

            stats = scheduler.sync_memory("Tokyo", entities, pruned)
            assert stats["vector_docs_added"] == 1
            assert stats["graph_entities_added"] == 1
            assert repo.entity_lookup("tokyo_attraction_tokyotower") is not None


def test_destination_research_agent_end_to_end():
    agent = DestinationResearchAgent()

    # Mock discovery engine to return rich sources without external API calls
    mock_sources = [
        DiscoveredSource(
            url="https://www.gotokyo.org/en/sights/sensoji",
            title="Senso-ji Temple Overview",
            snippet="Senso-ji is Tokyo's oldest temple located in Asakusa. The Tokyo Metro Ginza Line connects directly.",
            publisher="gotokyo.org",
            query_used="Tokyo attractions",
        ),
        DiscoveredSource(
            url="https://www.japan-guide.com/e/e3001.html",
            title="Tokyo Food Guide",
            snippet="Tsukiji Outer Market features fresh sushi and street food stalls. Prices start around 1500 yen.",
            publisher="japan-guide.com",
            query_used="Tokyo food restaurants",
        ),
    ]

    with patch.object(agent.discovery, "discover_sources", return_value=mock_sources), \
         patch("memory.vector_store.get_lane"):

        result: DestinationResearchResult = agent.research_destination(
            destination="Tokyo",
            depth=ResearchDepth.NORMAL,
            budget=ResearchBudget(max_sources=4, max_searches=2),
        )

        assert result.destination == "Tokyo"
        assert result.depth == ResearchDepth.NORMAL
        assert len(result.sources) == 2
        assert len(result.entities) > 0
        assert len(result.facts) > 0
        assert result.execution_time_seconds >= 0.0

        fact = result.facts[0]
        assert fact.source != ""
        assert fact.retrieved_at != ""
        assert fact.provenance != ""
