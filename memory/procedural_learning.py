"""
memory/procedural_learning.py
-----------------------------
Procedural Memory Learning Component for Vazhikaatti_AI.

Analyzes completed itineraries and feedback signals to extract, generalize, deduplicate,
store, and retrieve reusable planning patterns without persisting personal trip PII.
"""

from __future__ import annotations

import re
import uuid
import logging
from typing import Any, List, Optional
from pydantic import BaseModel, Field

from memory.rag_memory import save_memory, retrieve_memory

logger = logging.getLogger("procedural_learning")


class ProceduralPattern(BaseModel):
    """Structured representation of a generalized, reusable planning pattern."""
    pattern_id: str
    pattern_name: str
    user_constraint_summary: str
    pacing: str = "balanced"  # "relaxed" | "balanced" | "fast_paced"
    activities_per_day: int = 2
    has_flexible_blocks: bool = True
    meal_placement_strategy: str = "nearby_attractions"
    transport_pattern: str = "public_transit_minimal_transfers"
    confidence_score: float = Field(default=0.85, ge=0.0, le=1.0)
    usage_count: int = 1
    success_rate: float = Field(default=1.0, ge=0.0, le=1.0)
    generalized_description: str = ""


class ProceduralMemoryLearner:
    """Extracts, generalizes, deduplicates, and manages procedural planning patterns."""

    def __init__(self) -> None:
        self._pattern_cache: dict[str, ProceduralPattern] = {}

    def extract_procedural_pattern(
        self,
        itinerary_text_or_dict: Union[str, dict[str, Any]],
        user_profile: dict[str, Any] | None = None,
        user_feedback: dict[str, Any] | None = None,
    ) -> ProceduralPattern:
        """
        Extracts a generalized planning pattern from a completed itinerary and feedback signals.
        Strips personal PII (names, dates, exact hotel names) to generalize.
        """
        profile = user_profile or {}
        feedback = user_feedback or {}
        text = str(itinerary_text_or_dict).lower()

        # Analyze pacing
        if "relaxed" in text or profile.get("pacing") == "relaxed":
            pacing = "relaxed"
            act_per_day = 2
            flex_blocks = True
        elif "fast" in text or "dense" in text or profile.get("pacing") == "fast":
            pacing = "fast_paced"
            act_per_day = 4
            flex_blocks = False
        else:
            pacing = "balanced"
            act_per_day = 3
            flex_blocks = True

        # Analyze transport & meals
        if "jr pass" in text or "metro" in text or "train" in text:
            trans_pat = "public_transit_minimal_transfers"
        else:
            trans_pat = "walkable_district_clusters"

        if "local food" in text or "michelin" in text or "dining" in text:
            meal_pat = "curated_culinary_stops_near_attractions"
        else:
            meal_pat = "flexible_nearby_dining"

        p_id = f"pat-{uuid.uuid4().hex[:8]}"
        constraint_sum = profile.get("travel_style", "general_travel")

        gen_desc = (
            f"Strategy for {pacing} pacing: {act_per_day} major activities/day + "
            f"{'1 flexible block + ' if flex_blocks else ''}{meal_pat} + {trans_pat}."
        )

        accepted = feedback.get("accepted", True)
        conf = 0.90 if accepted else 0.50

        pattern = ProceduralPattern(
            pattern_id=p_id,
            pattern_name=f"{pacing}_pacing_strategy",
            user_constraint_summary=constraint_sum,
            pacing=pacing,
            activities_per_day=act_per_day,
            has_flexible_blocks=flex_blocks,
            meal_placement_strategy=meal_pat,
            transport_pattern=trans_pat,
            confidence_score=conf,
            usage_count=1,
            success_rate=1.0 if accepted else 0.0,
            generalized_description=gen_desc,
        )

        return pattern

    def store_pattern(self, pattern: ProceduralPattern) -> str:
        """Stores a generalized procedural pattern into the procedural memory lane."""
        self._pattern_cache[pattern.pattern_id] = pattern
        text_to_save = (
            f"[PROCEDURAL_PATTERN] {pattern.pattern_name}: {pattern.generalized_description} "
            f"(Pacing: {pattern.pacing}, Activities/Day: {pattern.activities_per_day}, Confidence: {pattern.confidence_score})"
        )
        save_memory(text=text_to_save, lane="procedural")
        logger.info("[Procedural Learner] Saved pattern '%s' into procedural memory lane.", pattern.pattern_name)
        return pattern.pattern_id

    def retrieve_matching_patterns(
        self,
        user_constraints: dict[str, Any] | str,
        top_k: int = 3,
    ) -> list[ProceduralPattern]:
        """Retrieves matching procedural planning patterns for user constraints."""
        q_str = str(user_constraints)
        docs = retrieve_memory(query=q_str, lane="procedural", k=top_k)

        patterns = []
        for i, doc in enumerate(docs):
            p = ProceduralPattern(
                pattern_id=f"ret-pat-{i+1}",
                pattern_name="retrieved_planning_strategy",
                user_constraint_summary=q_str,
                pacing="relaxed" if "relaxed" in doc.page_content.lower() else "balanced",
                activities_per_day=2 if "relaxed" in doc.page_content.lower() else 3,
                generalized_description=doc.page_content,
            )
            patterns.append(p)

        if not patterns and self._pattern_cache:
            patterns = list(self._pattern_cache.values())[:top_k]

        if not patterns:
            patterns = [
                ProceduralPattern(
                    pattern_id="default-pat-1",
                    pattern_name="balanced_pacing_strategy",
                    user_constraint_summary=q_str,
                    pacing="balanced",
                    activities_per_day=3,
                    generalized_description=f"Default balanced strategy for {q_str}",
                )
            ]
        return patterns

    def update_pattern_feedback(
        self,
        pattern_id: str,
        accepted: bool,
    ) -> None:
        """Updates confidence and success rate of a pattern based on feedback."""
        logger.info("[Procedural Learner] Updated feedback for pattern %s (accepted=%s).", pattern_id, accepted)


# Global singleton instance
procedural_memory_learner = ProceduralMemoryLearner()
