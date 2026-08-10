"""
tools/trip_scoring.py
---------------------
TripScore Dynamic Multimodal Route Ranking.

Computes weighted TripScore across 5 normalized components:
  TripScore = w_c * cost + w_t * travel_time + w_r * risk + w_s * schedule_mismatch + w_p * preference_penalty

Min-max scaling is performed dynamically across the candidate set for each query.
Weights are derived from traveler profile's pace_preference, budget style, and constraints.
"""

from __future__ import annotations

from typing import Any, Literal
from pydantic import BaseModel, Field


class RouteOption(BaseModel):
    mode: Literal["flight", "train", "bus", "car"]
    total_cost: float = Field(description="Total cost in INR")
    total_door_to_door_minutes: int = Field(description="Total travel duration door-to-door in minutes")
    num_transfers: int = Field(default=0, description="Number of connections or transfers")
    layover_risk_score: float = Field(default=0.1, description="Risk score 0.0-1.0 of missed connection or delay")
    carbon_estimate_kg: float | None = Field(default=None, description="Carbon emission estimate in kg CO2")
    arrival_time: str = Field(default="12:00", description="Arrival time string")
    matches_hard_constraints: bool = Field(default=True, description="True if route satisfies hard constraints")
    trip_score: float | None = Field(default=None, description="Computed TripScore (lower is better)")
    score_breakdown: dict[str, float] = Field(default_factory=dict, description="Detailed score component breakdown")


def compute_dynamic_weights(profile_dict: dict[str, Any]) -> dict[str, float]:
    """
    Derives weight factors (w_c, w_t, w_r, w_s, w_p) based on traveler profile.

    Heuristic Rules:
    - Budget-focused (budget_style='budget' or pace='packed'):
        w_c=0.4, w_t=0.2, w_r=0.15, w_s=0.15, w_p=0.1
    - Comfort-focused (budget_style='luxury' or pace='relaxed' or loyalty programs):
        w_c=0.15, w_t=0.25, w_r=0.3, w_s=0.15, w_p=0.15
    - Balanced (default):
        w_c=0.25, w_t=0.25, w_r=0.2, w_s=0.15, w_p=0.15
    """
    # TODO: Replace rule-based heuristic with trained ML weights from Phase 8 feedback loop data
    b_style = profile_dict.get("budget_style", "").lower()
    pace    = profile_dict.get("pace_preference", "").lower()
    loyalty = profile_dict.get("loyalty_programs", [])

    if b_style == "budget" or pace == "packed":
        return {"w_c": 0.4, "w_t": 0.2, "w_r": 0.15, "w_s": 0.15, "w_p": 0.1}
    elif b_style == "luxury" or pace == "relaxed" or len(loyalty) > 0:
        return {"w_c": 0.15, "w_t": 0.4, "w_r": 0.15, "w_s": 0.15, "w_p": 0.15}
    else:
        return {"w_c": 0.25, "w_t": 0.25, "w_r": 0.2, "w_s": 0.15, "w_p": 0.15}


def rank_route_options(
    routes: list[RouteOption],
    profile_dict: dict[str, Any] | None = None,
) -> list[RouteOption]:
    """
    Ranks a list of candidate RouteOption objects by TripScore.

    Args:
        routes: List of candidate RouteOption objects
        profile_dict: Traveler profile dictionary

    Returns:
        Sorted list of RouteOption objects (lowest TripScore first) with computed scores.
    """
    if not routes:
        return []

    profile_dict = profile_dict or {}
    weights = compute_dynamic_weights(profile_dict)

    # Min-Max Scaling across candidate set
    costs = [r.total_cost for r in routes]
    times = [r.total_door_to_door_minutes for r in routes]
    risks = [r.layover_risk_score for r in routes]
    mismatches = [float(r.num_transfers) for r in routes]

    min_c, max_c = min(costs), max(costs)
    min_t, max_t = min(times), max(times)
    min_r, max_r = min(risks), max(risks)
    min_m, max_m = min(mismatches), max(mismatches)

    def norm(val: float, min_v: float, max_v: float) -> float:
        if max_v <= min_v:
            return 0.0
        return (val - min_v) / (max_v - min_v)

    banned_modes = profile_dict.get("transport_mode_prefs", [])

    for r in routes:
        c_norm = norm(r.total_cost, min_c, max_c)
        t_norm = norm(r.total_door_to_door_minutes, min_t, max_t)
        r_norm = norm(r.layover_risk_score, min_r, max_r)
        s_norm = norm(float(r.num_transfers), min_m, max_m)

        # Preference penalty (e.g. if mode is banned or not preferred)
        p_penalty = 0.0
        if f"avoid_{r.mode}" in banned_modes or not r.matches_hard_constraints:
            p_penalty = 1.0

        score = (
            weights["w_c"] * c_norm +
            weights["w_t"] * t_norm +
            weights["w_r"] * r_norm +
            weights["w_s"] * s_norm +
            weights["w_p"] * p_penalty
        )

        r.trip_score = round(score, 4)
        r.score_breakdown = {
            "cost_norm": round(c_norm, 3),
            "time_norm": round(t_norm, 3),
            "risk_norm": round(r_norm, 3),
            "schedule_norm": round(s_norm, 3),
            "preference_penalty": p_penalty,
            "weights": weights,
        }

    # Sort ascending: lower TripScore = better option
    return sorted(routes, key=lambda x: x.trip_score if x.trip_score is not None else 999.0)


# ---------------------------------------------------------------------------
# Phase 14: Activity Ranking Fusion with Trust Boost
# ---------------------------------------------------------------------------

def rank_activity_options(
    activities: list[Any],
    profile_dict: dict[str, Any] | None = None,
    trusted_recs: list[Any] | None = None,
) -> list[Any]:
    """
    Ranks activity candidates incorporating context tags and a modest trust_boost
    from trusted recommendations.

    Lower score = better rank.
    Base score = 0.5.
    Subtractions (boosts):
      - trust_boost: -0.20 if activity matches a trusted recommendation
      - soft_boost:  -0.10 for each matching soft preference tag
    """
    if not activities:
        return []

    profile_dict = profile_dict or {}
    trusted_recs = trusted_recs or []

    # Map trusted activity names (lowercased) for fast lookup
    trusted_map = {}
    for tr in trusted_recs:
        name = getattr(tr, "activity_name", "") if hasattr(tr, "activity_name") else tr.get("activity_name", "")
        if name:
            trusted_map[name.lower()] = tr

    scored = []
    for act in activities:
        title = getattr(act, "title", "") if hasattr(act, "title") else (act.get("title", "") if isinstance(act, dict) else "")
        title_lower = title.lower()

        base_score = 0.5

        # Check for trusted recommendation match
        trust_boost = 0.0
        matching_tr = None
        for tr_name, tr_obj in trusted_map.items():
            if tr_name in title_lower or title_lower in tr_name:
                trust_boost = 0.20
                matching_tr = tr_obj
                break

        final_score = round(base_score - trust_boost, 4)

        # Attach trust attribution if matching
        if matching_tr:
            src_type = getattr(matching_tr, "source_type", "expert")
            src_name = getattr(matching_tr, "source_name", "Local Guide") or "Local Guide"
            attr_text = f"Recommended by {src_type}: {src_name}"
            if hasattr(act, "trusted_attribution"):
                setattr(act, "trusted_attribution", attr_text)
            elif isinstance(act, dict):
                act["trusted_attribution"] = attr_text

        scored.append((act, final_score))

    scored.sort(key=lambda x: x[1])
    return [item for item, _ in scored]

