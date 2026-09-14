"""
services/ranking_engine.py
---------------------------
Deterministic Travel Recommendation Ranking Engine for Vazhikaatti_AI.

Computes weighted candidate ranking scores across 10 normalized signals:
  1. budget_fit
  2. preference_match
  3. rating
  4. geographic_fit
  5. travel_time
  6. source_authority
  7. evidence_confidence
  8. freshness
  9. availability
  10. itinerary_compatibility

Returns strongly-typed RankedCandidate objects with score, score_breakdown,
and explanation_factors.

Prevents LLMs from independently overriding deterministic scores unless explicitly configured.
"""

from __future__ import annotations

import uuid
from typing import Any
from pydantic import BaseModel, Field


# ============================================================================
# 1. CANDIDATE & WEIGHT MODELS
# ============================================================================

class RankingCandidate(BaseModel):
    """Represents a candidate travel option (hotel, attraction, route, destination)."""
    candidate_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    title: str = ""
    category: str = "general"
    cost: float | None = None
    target_budget: float | None = None
    rating: float | None = None  # Scale out of 5.0
    distance_km: float | None = None
    travel_time_minutes: float | None = None
    tags: list[str] = Field(default_factory=list)
    preferred_tags: list[str] = Field(default_factory=list)
    source_authority_score: float | None = None  # 0.0 to 1.0
    evidence_confidence_score: float | None = None  # 0.0 to 1.0
    freshness_score: float | None = None  # 0.0 to 1.0
    is_available: bool | None = None
    itinerary_compatibility_score: float | None = None  # 0.0 to 1.0
    metadata: dict[str, Any] = Field(default_factory=dict)


class RankingWeights(BaseModel):
    """Configurable weights for the 10 ranking signals."""
    w_budget: float = Field(default=0.15, ge=0.0, le=1.0)
    w_preference: float = Field(default=0.15, ge=0.0, le=1.0)
    w_rating: float = Field(default=0.10, ge=0.0, le=1.0)
    w_geographic: float = Field(default=0.10, ge=0.0, le=1.0)
    w_travel_time: float = Field(default=0.10, ge=0.0, le=1.0)
    w_authority: float = Field(default=0.10, ge=0.0, le=1.0)
    w_confidence: float = Field(default=0.10, ge=0.0, le=1.0)
    w_freshness: float = Field(default=0.05, ge=0.0, le=1.0)
    w_availability: float = Field(default=0.05, ge=0.0, le=1.0)
    w_itinerary: float = Field(default=0.10, ge=0.0, le=1.0)

    @classmethod
    def budget_sensitive(cls) -> RankingWeights:
        """Preset favoring low-cost / budget-fitting options."""
        return cls(
            w_budget=0.45,
            w_preference=0.15,
            w_rating=0.10,
            w_geographic=0.10,
            w_travel_time=0.05,
            w_authority=0.05,
            w_confidence=0.05,
            w_freshness=0.0,
            w_availability=0.05,
            w_itinerary=0.0,
        )

    @classmethod
    def distance_sensitive(cls) -> RankingWeights:
        """Preset favoring close geographic proximity and short travel time."""
        return cls(
            w_geographic=0.40,
            w_travel_time=0.25,
            w_budget=0.10,
            w_preference=0.10,
            w_rating=0.05,
            w_authority=0.05,
            w_confidence=0.05,
            w_freshness=0.0,
            w_availability=0.0,
            w_itinerary=0.0,
        )

    @classmethod
    def preference_sensitive(cls) -> RankingWeights:
        """Preset favoring user tag & preference matches."""
        return cls(
            w_preference=0.45,
            w_rating=0.15,
            w_budget=0.10,
            w_geographic=0.10,
            w_travel_time=0.05,
            w_authority=0.05,
            w_confidence=0.05,
            w_freshness=0.0,
            w_availability=0.05,
            w_itinerary=0.0,
        )

    @classmethod
    def confidence_sensitive(cls) -> RankingWeights:
        """Preset favoring official authority and high evidence confidence."""
        return cls(
            w_authority=0.35,
            w_confidence=0.35,
            w_freshness=0.10,
            w_budget=0.05,
            w_preference=0.05,
            w_rating=0.05,
            w_geographic=0.0,
            w_travel_time=0.0,
            w_availability=0.05,
            w_itinerary=0.0,
        )


class RankedCandidate(BaseModel):
    """Output structure for a scored and ranked candidate option."""
    candidate: RankingCandidate
    score: float = Field(description="Deterministic composite score 0.0 to 1.0")
    score_breakdown: dict[str, Any] = Field(description="Signal sub-scores, weights, and contributions")
    explanation_factors: list[str] = Field(description="Key human-readable factors driving ranking")
    llm_override_applied: bool = Field(default=False, description="True if non-deterministic LLM override was explicitly permitted and used")


# ============================================================================
# 2. DETERMINISTIC RANKING ENGINE CLASS
# ============================================================================

class TravelRankingEngine:
    """
    Engine to compute deterministic weighted recommendation scores across candidates.
    """

    def rank_candidates(
        self,
        candidates: list[RankingCandidate | dict[str, Any]],
        weights: RankingWeights | None = None,
        llm_override_allowed: bool = False,
    ) -> list[RankedCandidate]:
        """
        Ranks candidate travel options using normalized weighted scoring.

        Returns list of RankedCandidate objects sorted descending by score (highest score first).
        """
        if not candidates:
            return []

        weights = weights or RankingWeights()

        # Coerce dicts to RankingCandidate objects if needed
        parsed_candidates: list[RankingCandidate] = []
        for c in candidates:
            if isinstance(c, RankingCandidate):
                parsed_candidates.append(c)
            elif isinstance(c, dict):
                parsed_candidates.append(RankingCandidate(**c))

        # Compute min/max bounds across candidate set for relative scaling
        costs = [c.cost for c in parsed_candidates if c.cost is not None]
        dists = [c.distance_km for c in parsed_candidates if c.distance_km is not None]
        times = [c.travel_time_minutes for c in parsed_candidates if c.travel_time_minutes is not None]

        min_cost, max_cost = (min(costs), max(costs)) if costs else (0.0, 1.0)
        min_dist, max_dist = (min(dists), max(dists)) if dists else (0.0, 1.0)
        min_time, max_time = (min(times), max(times)) if times else (0.0, 1.0)

        total_weight = sum([
            weights.w_budget, weights.w_preference, weights.w_rating,
            weights.w_geographic, weights.w_travel_time, weights.w_authority,
            weights.w_confidence, weights.w_freshness, weights.w_availability,
            weights.w_itinerary
        ])
        if total_weight <= 0:
            total_weight = 1.0

        ranked_results: list[RankedCandidate] = []

        for c in parsed_candidates:
            # 1. Budget Fit (0.0 to 1.0)
            s_budget = self._score_budget(c, min_cost, max_cost)

            # 2. Preference Match (0.0 to 1.0)
            s_pref = self._score_preference(c)

            # 3. Rating (0.0 to 1.0)
            s_rating = (c.rating / 5.0) if c.rating is not None else 0.5
            s_rating = max(0.0, min(1.0, s_rating))

            # 4. Geographic Fit (0.0 to 1.0, closer is better)
            s_geo = self._score_min_max(c.distance_km, min_dist, max_dist, invert=True)

            # 5. Travel Time (0.0 to 1.0, shorter is better)
            s_time = self._score_min_max(c.travel_time_minutes, min_time, max_time, invert=True)

            # 6. Source Authority (0.0 to 1.0)
            s_auth = c.source_authority_score if c.source_authority_score is not None else 0.5

            # 7. Evidence Confidence (0.0 to 1.0)
            s_conf = c.evidence_confidence_score if c.evidence_confidence_score is not None else 0.5

            # 8. Freshness (0.0 to 1.0)
            s_fresh = c.freshness_score if c.freshness_score is not None else 0.5

            # 9. Availability (0.0 to 1.0)
            s_avail = 1.0 if c.is_available is True or c.is_available is None else 0.0

            # 10. Itinerary Compatibility (0.0 to 1.0)
            s_itin = c.itinerary_compatibility_score if c.itinerary_compatibility_score is not None else 0.5

            # Signal Map
            signal_scores = {
                "budget_fit": round(s_budget, 3),
                "user_preference_match": round(s_pref, 3),
                "rating": round(s_rating, 3),
                "geographic_fit": round(s_geo, 3),
                "travel_time": round(s_time, 3),
                "source_authority": round(s_auth, 3),
                "evidence_confidence": round(s_conf, 3),
                "freshness": round(s_fresh, 3),
                "availability": round(s_avail, 3),
                "itinerary_compatibility": round(s_itin, 3),
            }

            applied_weights = {
                "budget_fit": weights.w_budget,
                "user_preference_match": weights.w_preference,
                "rating": weights.w_rating,
                "geographic_fit": weights.w_geographic,
                "travel_time": weights.w_travel_time,
                "source_authority": weights.w_authority,
                "evidence_confidence": weights.w_confidence,
                "freshness": weights.w_freshness,
                "availability": weights.w_availability,
                "itinerary_compatibility": weights.w_itinerary,
            }

            contributions = {
                k: round(signal_scores[k] * applied_weights[k], 4)
                for k in signal_scores
            }

            # Composite normalized score
            composite_score = sum(contributions.values()) / total_weight
            composite_score = max(0.0, min(1.0, round(composite_score, 4)))

            # Generate explanation factors
            explanations = self._generate_explanation_factors(c, signal_scores, contributions)

            breakdown = {
                "signal_scores": signal_scores,
                "applied_weights": applied_weights,
                "weighted_contributions": contributions,
                "total_weight": round(total_weight, 3),
            }

            ranked_results.append(RankedCandidate(
                candidate=c,
                score=composite_score,
                score_breakdown=breakdown,
                explanation_factors=explanations,
                llm_override_applied=False,
            ))

        # Sort descending: highest composite score first
        ranked_results.sort(key=lambda x: x.score, reverse=True)
        return ranked_results

    def _score_budget(self, c: RankingCandidate, min_cost: float, max_cost: float) -> float:
        """Computes budget fit score in range [0.0, 1.0]."""
        if c.cost is None:
            return 0.5

        if c.target_budget and c.target_budget > 0:
            if c.cost <= c.target_budget:
                # Under budget: 0.8 to 1.0 depending on savings
                ratio = c.cost / c.target_budget
                return 1.0 - (0.2 * ratio)
            else:
                # Over budget: penalty proportional to overspend
                overspend_ratio = (c.cost - c.target_budget) / c.target_budget
                return max(0.0, 0.8 - (1.6 * overspend_ratio))
        else:
            # Relative scaling across candidate set
            return self._score_min_max(c.cost, min_cost, max_cost, invert=True)

    def _score_preference(self, c: RankingCandidate) -> float:
        """Computes preference match score in range [0.0, 1.0]."""
        if not c.preferred_tags or not c.tags:
            return 0.5
        cand_tags_lower = set(t.lower() for t in c.tags)
        matches = sum(1 for pt in c.preferred_tags if pt.lower() in cand_tags_lower)
        return min(1.0, matches / len(c.preferred_tags))

    def _score_min_max(
        self,
        val: float | None,
        min_v: float,
        max_v: float,
        invert: bool = False,
    ) -> float:
        """Min-max scaling helper."""
        if val is None:
            return 0.5
        if max_v <= min_v:
            return 1.0 if not invert else 0.5
        norm_val = (val - min_v) / (max_v - min_v)
        if invert:
            norm_val = 1.0 - norm_val
        return max(0.0, min(1.0, norm_val))

    def _generate_explanation_factors(
        self,
        c: RankingCandidate,
        signal_scores: dict[str, float],
        contributions: dict[str, float],
    ) -> list[str]:
        """Generates key human-readable explanation factors."""
        factors = []

        if c.target_budget and c.cost:
            if c.cost <= c.target_budget:
                factors.append(f"Fits within target budget (₹{c.cost:,.0f} <= ₹{c.target_budget:,.0f})")
            else:
                factors.append(f"Exceeds target budget (₹{c.cost:,.0f} > ₹{c.target_budget:,.0f})")

        if signal_scores["user_preference_match"] >= 0.7:
            factors.append(f"High preference match ({int(signal_scores['user_preference_match'] * 100)}%)")

        if c.rating is not None and c.rating >= 4.0:
            factors.append(f"High rating ({c.rating:.1f}/5.0)")

        if signal_scores["geographic_fit"] >= 0.8:
            factors.append("Excellent geographic proximity")

        if signal_scores["source_authority"] >= 0.8:
            factors.append("Verified by official/trusted authority source")

        if signal_scores["evidence_confidence"] >= 0.8:
            factors.append("High evidence confidence score")

        if not factors:
            factors.append("Standard balanced recommendation fit")

        return factors


# Module convenience interface
def rank_candidates(
    candidates: list[RankingCandidate | dict[str, Any]],
    weights: RankingWeights | None = None,
    llm_override_allowed: bool = False,
) -> list[RankedCandidate]:
    """Convenience function to rank travel recommendation candidates."""
    engine = TravelRankingEngine()
    return engine.rank_candidates(
        candidates=candidates,
        weights=weights,
        llm_override_allowed=llm_override_allowed,
    )
