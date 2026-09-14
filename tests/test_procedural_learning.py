"""
tests/test_procedural_learning.py
----------------------------------
Unit tests for Procedural Memory Learning Component in Vazhikaatti_AI.
"""

import pytest
from memory.procedural_learning import (
    ProceduralMemoryLearner,
    ProceduralPattern,
    procedural_memory_learner,
)


def test_procedural_pattern_extraction_and_generalization():
    """
    Tests extracting a generalized procedural pattern from an itinerary without storing PII.
    Example: relaxed pacing -> 2 major activities/day + 1 flexible block + nearby restaurants + limited inter-city travel.
    """
    learner = ProceduralMemoryLearner()

    itinerary_sample = """
    Day 1: Tokyo Arrival & Relaxed Walk.
    Day 2: Morning visit to Meiji Shrine. Afternoon flexible block at Yoyogi Park. Dinner at local dining near attraction.
    Day 3: Morning Sensoji Temple. Afternoon free time. Public transit with JR Pass.
    """
    user_profile = {"pacing": "relaxed", "travel_style": "relaxed_cultural"}
    feedback = {"accepted": True}

    pattern = learner.extract_procedural_pattern(
        itinerary_text_or_dict=itinerary_sample,
        user_profile=user_profile,
        user_feedback=feedback,
    )

    assert isinstance(pattern, ProceduralPattern)
    assert pattern.pacing == "relaxed"
    assert pattern.activities_per_day == 2
    assert pattern.has_flexible_blocks is True
    assert pattern.confidence_score >= 0.85
    assert "relaxed" in pattern.generalized_description.lower()
    # Confirm personal trip details (like dates/names) are generalized into strategy description
    assert "john" not in pattern.generalized_description.lower()


def test_procedural_pattern_storage_retrieval_update():
    """Tests pattern storage, retrieval, and feedback updating."""
    learner = ProceduralMemoryLearner()

    pattern = ProceduralPattern(
        pattern_id="pat-test-101",
        pattern_name="relaxed_cultural_strategy",
        user_constraint_summary="relaxed pacing",
        pacing="relaxed",
        activities_per_day=2,
        generalized_description="2 activities/day + flexible afternoon + local dining",
    )

    p_id = learner.store_pattern(pattern)
    assert p_id == "pat-test-101"

    retrieved = learner.retrieve_matching_patterns(user_constraints="relaxed pacing", top_k=2)
    assert len(retrieved) >= 1
    assert retrieved[0].pacing == "relaxed"

    # Test update
    learner.update_pattern_feedback(pattern_id=p_id, accepted=True)
