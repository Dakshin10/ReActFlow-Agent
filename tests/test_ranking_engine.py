"""
tests/test_ranking_engine.py
-----------------------------
Unit tests for Vazhikaatti_AI Deterministic Travel Recommendation Ranking Engine.
"""

import pytest

from services.ranking_engine import (
    RankedCandidate,
    RankingCandidate,
    RankingWeights,
    TravelRankingEngine,
    rank_candidates,
)


def test_budget_sensitive_ranking():
    """
    Tests that budget-sensitive ranking places lower-cost, budget-fitting options at the top.
    """
    cand1 = RankingCandidate(
        candidate_id="h1",
        title="Luxury Resort",
        cost=15000.0,
        target_budget=5000.0,
        rating=4.8,
    )
    cand2 = RankingCandidate(
        candidate_id="h2",
        title="Budget Inn",
        cost=4000.0,
        target_budget=5000.0,
        rating=4.2,
    )

    weights = RankingWeights.budget_sensitive()
    ranked = rank_candidates([cand1, cand2], weights=weights)

    assert len(ranked) == 2
    assert ranked[0].candidate.candidate_id == "h2"
    assert ranked[0].candidate.title == "Budget Inn"
    assert ranked[0].score > ranked[1].score
    assert "budget_fit" in ranked[0].score_breakdown["signal_scores"]


def test_distance_sensitive_ranking():
    """
    Tests that distance-sensitive ranking places closer geographic options at the top.
    """
    cand_far = RankingCandidate(
        candidate_id="c_far",
        title="Far Attraction",
        distance_km=60.0,
        travel_time_minutes=90.0,
        rating=4.5,
    )
    cand_near = RankingCandidate(
        candidate_id="c_near",
        title="Near Attraction",
        distance_km=2.0,
        travel_time_minutes=10.0,
        rating=4.0,
    )

    weights = RankingWeights.distance_sensitive()
    ranked = rank_candidates([cand_far, cand_near], weights=weights)

    assert len(ranked) == 2
    assert ranked[0].candidate.candidate_id == "c_near"
    assert ranked[0].candidate.title == "Near Attraction"
    assert ranked[0].score > ranked[1].score


def test_preference_sensitive_ranking():
    """
    Tests that preference-sensitive ranking places candidates matching user tags at the top.
    """
    cand_no_match = RankingCandidate(
        candidate_id="p1",
        title="Generic Hotel",
        tags=["wifi", "parking"],
        preferred_tags=["sea_view", "spa", "infinity_pool"],
        rating=4.5,
    )
    cand_match = RankingCandidate(
        candidate_id="p2",
        title="Beach Spa Resort",
        tags=["sea_view", "spa", "infinity_pool", "wifi"],
        preferred_tags=["sea_view", "spa", "infinity_pool"],
        rating=4.2,
    )

    weights = RankingWeights.preference_sensitive()
    ranked = rank_candidates([cand_no_match, cand_match], weights=weights)

    assert len(ranked) == 2
    assert ranked[0].candidate.candidate_id == "p2"
    assert ranked[0].candidate.title == "Beach Spa Resort"
    assert ranked[0].score > ranked[1].score


def test_confidence_sensitive_ranking():
    """
    Tests that confidence-sensitive ranking places options with high authority and confidence at the top.
    """
    cand_unverified = RankingCandidate(
        candidate_id="v1",
        title="Blog Post Rec",
        source_authority_score=0.40,
        evidence_confidence_score=0.20,
        freshness_score=0.50,
        rating=4.8,
    )
    cand_official = RankingCandidate(
        candidate_id="v2",
        title="Official Tourism Rec",
        source_authority_score=0.95,
        evidence_confidence_score=0.90,
        freshness_score=1.00,
        rating=4.2,
    )

    weights = RankingWeights.confidence_sensitive()
    ranked = rank_candidates([cand_unverified, cand_official], weights=weights)

    assert len(ranked) == 2
    assert ranked[0].candidate.candidate_id == "v2"
    assert ranked[0].candidate.title == "Official Tourism Rec"
    assert ranked[0].score > ranked[1].score


def test_score_breakdown_and_explanation_factors():
    """
    Tests that every RankedCandidate output includes score, score_breakdown, and explanation_factors.
    """
    cand = RankingCandidate(
        candidate_id="item_1",
        title="Sea View Villa",
        cost=4500.0,
        target_budget=5000.0,
        rating=4.7,
        source_authority_score=0.95,
        evidence_confidence_score=0.90,
        tags=["sea_view"],
        preferred_tags=["sea_view"],
    )

    engine = TravelRankingEngine()
    ranked = engine.rank_candidates([cand])

    assert len(ranked) == 1
    rc = ranked[0]

    assert 0.0 <= rc.score <= 1.0
    assert "signal_scores" in rc.score_breakdown
    assert "applied_weights" in rc.score_breakdown
    assert "weighted_contributions" in rc.score_breakdown
    assert len(rc.explanation_factors) >= 1
    assert rc.llm_override_applied is False
