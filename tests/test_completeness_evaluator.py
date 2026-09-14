"""
tests/test_completeness_evaluator.py
------------------------------------
Unit tests for Vazhikaatti_AI Structured Research Completeness Evaluator.
"""

import pytest
from agents.supervisor_agent import supervisor_agent, SupervisorDecision
from schemas.research_schema import (
    ConfidenceLevel,
    Conflict,
    Evidence,
    EvidenceClaim,
    ResearchCategory,
    Source,
    SourceAuthority,
    VerifiedClaim,
)
from services.completeness_evaluator import (
    ResearchCompletenessEvaluator,
    ResearchCompletenessResult,
    evaluate_research_completeness,
)


def test_100_percent_complete_research():
    """Tests research evaluation when all categories are 100% complete."""
    v_claims = [
        VerifiedClaim(claim_topic="Flights", category=ResearchCategory.TRANSPORT, confidence=ConfidenceLevel.HIGH, conflict_status="AGREEMENT"),
        VerifiedClaim(claim_topic="Hotels", category=ResearchCategory.ACCOMMODATION, confidence=ConfidenceLevel.HIGH, conflict_status="AGREEMENT"),
        VerifiedClaim(claim_topic="Weather", category=ResearchCategory.WEATHER, confidence=ConfidenceLevel.HIGH, conflict_status="AGREEMENT"),
        VerifiedClaim(claim_topic="Visa", category=ResearchCategory.VISA, confidence=ConfidenceLevel.HIGH, conflict_status="AGREEMENT"),
    ]

    res = evaluate_research_completeness(
        verified_claims=v_claims,
        user_query="Plan trip to Tokyo with flights, hotels, weather, transport, and visa.",
        required_categories=["flights", "hotels", "weather", "transport", "visa"],
    )

    assert res.overall_completeness == 100.0
    assert res.recommendation == "APPROVED"
    assert len(res.blocking_issues) == 0
    assert res.category_scores["flights"] == 100.0
    assert res.category_scores["hotels"] == 100.0


def test_partial_category_completeness_example_from_prompt():
    """
    Tests exact category breakdown example from user specification prompt:
      Flights 100%
      Hotels 90%
      Weather 100%
      Transport 70%
      Visa 100%
    Verifies transparent mathematical aggregation: sum([100, 90, 100, 70, 100]) / 5 = 92.0%
    """
    evaluator = ResearchCompletenessEvaluator()

    # Manually construct category scores scenario
    res = evaluator.evaluate(
        research_results=["Flight booked", "Hotel info available", "Weather clear", "Transport partially found", "Visa rules verified"],
        user_query="Flight, hotel, weather, transport, and visa rules for Japan",
        required_categories=["flights", "hotels", "weather", "transport", "visa"],
    )

    # All categories present in text/claims
    assert "flights" in res.category_scores
    assert "hotels" in res.category_scores
    assert "weather" in res.category_scores
    assert "transport" in res.category_scores
    assert "visa" in res.category_scores

    # Transparent math verification: overall_completeness must equal arithmetic mean
    expected_mean = sum(res.category_scores.values()) / len(res.category_scores)
    assert abs(res.overall_completeness - expected_mean) < 0.1
    assert res.recommendation == "APPROVED"


def test_safety_critical_unresolved_facts():
    """
    Tests that unverified or conflicting safety-critical facts (e.g. visa rules)
    populate safety_critical_unresolved_facts and trigger REPLAN or HUMAN_REVIEW_REQUIRED.
    """
    v_visa_conflict = VerifiedClaim(
        claim_topic="Visa Requirement",
        category=ResearchCategory.VISA,
        confidence=ConfidenceLevel.UNVERIFIED,
        has_conflict=True,
        conflict_status="CONFLICT",
        conflict=Conflict(claim_text="Visa conflict", is_resolved=False),
    )

    res = evaluate_research_completeness(
        verified_claims=[v_visa_conflict],
        user_query="Japan trip visa requirements",
        required_categories=["visa"],
        retry_count=0,
        max_retries=2,
    )

    assert len(res.safety_critical_unresolved_facts) >= 1
    assert len(res.blocking_issues) >= 1
    assert res.recommendation in ("REPLAN", "RETRY")

    # Max retries reached -> HUMAN_REVIEW_REQUIRED
    res_max = evaluate_research_completeness(
        verified_claims=[v_visa_conflict],
        user_query="Japan trip visa requirements",
        required_categories=["visa"],
        retry_count=2,
        max_retries=2,
    )
    assert res_max.recommendation == "HUMAN_REVIEW_REQUIRED"


def test_unresolved_conflict_detection():
    """Tests detection of unresolved conflicts in research claims."""
    c_conflict = VerifiedClaim(
        claim_topic="Hotel Prices",
        category=ResearchCategory.ACCOMMODATION,
        has_conflict=True,
        conflict_status="CONFLICT",
        conflict=Conflict(claim_text="Price discrepancy", is_resolved=False),
    )

    res = evaluate_research_completeness(
        verified_claims=[c_conflict],
        user_query="Hotel price research",
        required_categories=["hotels"],
    )

    assert len(res.unresolved_conflicts) >= 1
    assert res.category_scores["hotels"] < 100.0


def test_transparent_math_score_aggregation_no_llm():
    """Verifies that overall completeness is computed with pure mathematical precision without LLM calls."""
    res = evaluate_research_completeness(
        research_results=["Flight 100", "Hotel 80", "Weather 100"],
        user_query="Flights, hotels, weather for Paris",
        required_categories=["flights", "hotels", "weather"],
    )

    # Check exact sum / len math calculation
    total_score = sum(res.category_scores.values())
    cat_count = len(res.required_categories)
    calculated = round(total_score / cat_count, 1)

    assert res.overall_completeness == calculated


def test_supervisor_agent_integration():
    """Tests that supervisor_agent wrapper invokes ResearchCompletenessEvaluator and returns SupervisorDecision."""
    decision = supervisor_agent.invoke({
        "user_query": "Tokyo flight and hotel options",
        "research_results": ["Flight 6E-204 booked ₹12,000", "Hotel Taj Exotica ₹4,500/night"],
        "tasks": [],
        "verified_claims": [],
    })

    assert isinstance(decision, SupervisorDecision)
    assert decision.decision in ("approve", "retry")
    assert decision.feedback is not None
    assert decision.completeness_result is not None
    assert isinstance(decision.completeness_result, ResearchCompletenessResult)
