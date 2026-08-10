"""
tests/test_trust_discovery.py
------------------------------
Unit tests for Phase 14 Trust-Based Discovery & Traveler-Context Tag Filtering.

Test 1: Hard accessibility constraint excludes False tag while preserving True and None (unknown);
        soft preference reorders without excluding.
Test 2: Unknown / None tag is NEVER treated as a hard exclusion.
Test 3: Friend recommendations ONLY surface in a genuine group-trip context with prior positive feedback.
"""

from __future__ import annotations

import pytest
from pydantic import BaseModel, Field

from schemas.research_schema import ActivityTags
from schemas.user_profile import UserProfile
from memory.hybrid_retriever import filter_activities
from agents.trust_recommendation_agent import (
    TrustedRecommendation,
    get_trusted_recommendations,
)
from agents.group_agent import TripGroup
from agents.profile_agent import record_feedback


class DummyActivity(BaseModel):
    title: str
    activity_tags: ActivityTags | None = None
    trusted_attribution: str | None = None


# ---------------------------------------------------------------------------
# Test 1 — Hard vs Soft Constraint Filtering & Reordering
# ---------------------------------------------------------------------------

def test_hard_accessibility_excludes_false_preserves_soft_and_unknown():
    """
    Hard accessibility constraint MUST exclude activity with accessibility_friendly=False.
    Must PRESERVE accessibility_friendly=True AND accessibility_friendly=None (unknown).
    Soft preference MUST NOT exclude accessibility_friendly=False, only boost True.
    """
    act_inaccessible = DummyActivity(
        title="Steep Mountain Stair Hike",
        activity_tags=ActivityTags(accessibility_friendly=False, family_friendly=True),
    )
    act_accessible = DummyActivity(
        title="Flat Botanical Garden Walk",
        activity_tags=ActivityTags(accessibility_friendly=True, family_friendly=True),
    )
    act_unknown = DummyActivity(
        title="Historic Temple Precincts",
        activity_tags=ActivityTags(accessibility_friendly=None, family_friendly=None),
    )

    candidates = [act_inaccessible, act_accessible, act_unknown]

    # --- Case A: Hard Constraint ---
    hard_profile = UserProfile(
        hard_constraints={"accessibility": True},
        soft_preferences={},
    )
    filtered_hard = filter_activities(candidates, hard_profile)
    titles_hard = [a.title for a in filtered_hard]

    assert "Flat Botanical Garden Walk" in titles_hard
    assert "Historic Temple Precincts" in titles_hard  # None/unknown preserved!
    assert "Steep Mountain Stair Hike" not in titles_hard  # Explicit False excluded!

    # --- Case B: Soft Preference Only ---
    soft_profile = UserProfile(
        hard_constraints={},
        soft_preferences={"family_friendly": True},
    )
    filtered_soft = filter_activities(candidates, soft_profile)
    titles_soft = [a.title for a in filtered_soft]

    # None excluded in soft mode!
    assert len(filtered_soft) == 3
    assert "Steep Mountain Stair Hike" in titles_soft
    assert "Flat Botanical Garden Walk" in titles_soft
    assert "Historic Temple Precincts" in titles_soft


# ---------------------------------------------------------------------------
# Test 2 — Unknown / None tag is NEVER silently excluded
# ---------------------------------------------------------------------------

def test_unknown_tag_never_excluded():
    """
    A candidate activity with all tags set to None (unknown) MUST NOT be
    excluded by hard constraint checks for accessibility or dietary.
    """
    act_unknown_all = DummyActivity(
        title="Local Neighborhood Flea Market",
        activity_tags=ActivityTags(
            accessibility_friendly=None,
            family_friendly=None,
            lgbtqia_friendly=None,
            work_friendly=None,
            dietary_compatible=[],
        ),
    )

    strict_profile = UserProfile(
        accessibility_needs=["wheelchair"],
        dietary_constraints=["vegan"],
        hard_constraints={"accessibility": True, "dietary": ["vegan"]},
    )

    result = filter_activities([act_unknown_all], strict_profile)
    assert len(result) == 1
    assert result[0].title == "Local Neighborhood Flea Market"


# ---------------------------------------------------------------------------
# Test 3 — Friend recommendation requires group context & prior feedback
# ---------------------------------------------------------------------------

def test_friend_recommendation_requires_group_context_and_prior_feedback():
    """
    source_type='friend' MUST NOT surface unless:
      1. Trip is a group trip (TripGroup provided).
      2. Procedural memory contains recorded positive feedback from a member.
    """
    unique_query = "Unique Friend Hidden Gem Spot 777"

    # --- Case A: Solo trip (no TripGroup) ---
    recs_solo = get_trusted_recommendations(unique_query, trip_group=None)
    friend_recs_solo = [r for r in recs_solo if r.source_type == "friend"]
    assert len(friend_recs_solo) == 0, "Friend recs must be empty for solo trips"

    # --- Case B: Group trip but NO prior positive feedback for this query ---
    empty_group = TripGroup(
        group_id="GRP-101",
        members=["Alice", "Bob"],
        coordinator_session_id="Alice",
    )
    recs_no_feedback = get_trusted_recommendations(unique_query, trip_group=empty_group)
    friend_recs_no_feedback = [r for r in recs_no_feedback if r.source_type == "friend"]
    assert len(friend_recs_no_feedback) == 0, "Friend recs must be empty when no positive feedback in memory"

    # --- Case C: Group trip WITH prior recorded positive feedback ---
    feedback_text = (
        f"Preference Feedback [ACCEPTED 👍] (Session: Alice)\n"
        f"Itinerary Element: {unique_query}\n"
    )
    record_feedback(
        session_id="Alice",
        itinerary_element=unique_query,
        accepted=True,
    )

    recs_with_feedback = get_trusted_recommendations(
        unique_query,
        trip_group=empty_group,
        memory_override=[feedback_text],
    )
    friend_recs = [r for r in recs_with_feedback if r.source_type == "friend"]

    assert len(friend_recs) >= 1, f"Friend rec must surface when group trip + positive feedback exist. Got: {recs_with_feedback}"
    assert friend_recs[0].source_type == "friend"
    assert friend_recs[0].source_name in ["Alice", "Bob"]
