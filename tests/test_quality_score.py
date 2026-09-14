"""
tests/test_quality_score.py
-----------------------------
Automated unit tests for TravelResearchQualityScore Engine.
"""

import pytest
from services.quality_score import evaluate_travel_research_quality, TravelResearchQualityScore


def test_evaluate_travel_research_quality_high_quality():
    findings = [
        {
            "finding_id": "F1",
            "entity_id": "E1",
            "verified_claim": {
                "confidence": 0.95,
                "authority_tier": "official",
                "freshness_status": "FRESH",
                "primary_evidence": {"source": "https://official.gov/attraction"},
            },
            "raw_evidence": {"source": "https://official.gov/attraction"},
        }
    ]
    tasks = [{"task_id": "T1", "status": "COMPLETED"}]
    itinerary_items = [{"title": "Day 1", "time_budget_exceeded": False}]
    conflicts = []

    res = evaluate_travel_research_quality(findings, tasks, itinerary_items, conflicts)
    assert isinstance(res, TravelResearchQualityScore)
    assert res.composite_score >= 0.85
    assert res.grade in ("A+", "A")
    assert res.breakdown.factual_correctness == 1.0
    assert res.breakdown.source_authority == 1.0


def test_evaluate_travel_research_quality_low_quality():
    findings = [{"finding_id": "F1"}]  # Missing entity, verified claim, source
    tasks = [{"task_id": "T1", "status": "FAILED"}]
    itinerary_items = [{"title": "Day 1", "time_budget_exceeded": True}]
    conflicts = [{"conflict_id": "C1"}]  # Unresolved conflict

    res = evaluate_travel_research_quality(findings, tasks, itinerary_items, conflicts)
    assert res.composite_score < 0.50
    assert res.grade == "C"
