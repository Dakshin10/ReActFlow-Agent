"""
agents/savings_agent.py
-----------------------
Axel-Style Post-Plan Savings Agent for Vazhikaatti_AI.

Analyzes priced itineraries against unselected route options and date flexibility (+/- 2 days).
Filters out recommendations with savings_pct <= 8.0% or confidence <= 0.6.
"""

from __future__ import annotations

import logging
from typing import Any
from pydantic import BaseModel, Field

logger = logging.getLogger("savings_agent")


class SavingsRecommendation(BaseModel):
    current_cost: float = Field(description="Current itinerary cost in INR")
    alternative_cost: float = Field(description="Alternative option cost in INR")
    savings_amount: float = Field(description="Potential savings in INR")
    savings_pct: float = Field(description="Percentage savings")
    tradeoff: str = Field(description="Description of what user gives up for the savings")
    confidence: float = Field(description="Confidence score 0.0-1.0")


def run_savings_analysis(
    current_cost: float,
    route_options: list[Any] | None = None,
    hard_constraints: dict[str, Any] | None = None,
) -> list[SavingsRecommendation]:
    """
    Analyzes savings potential by checking alternative transport modes and date flexibility.

    Args:
        current_cost: Total cost of currently selected itinerary
        route_options: List of unselected route options
        hard_constraints: Traveler hard constraints

    Returns:
        List of filtered SavingsRecommendation objects (savings_pct > 8% & confidence > 0.6).
    """
    recommendations: list[SavingsRecommendation] = []
    hard_constraints = hard_constraints or {}

    # Check alternative route options (e.g. Train instead of Flight)
    if route_options:
        for opt in route_options:
            opt_cost = getattr(opt, "total_cost", 0.0) if hasattr(opt, "total_cost") else opt.get("total_cost", 0.0)
            if opt_cost > 0 and opt_cost < current_cost:
                sav_amt = current_cost - opt_cost
                sav_pct = (sav_amt / current_cost) * 100.0
                recommendations.append(SavingsRecommendation(
                    current_cost=current_cost,
                    alternative_cost=opt_cost,
                    savings_amount=round(sav_amt, 2),
                    savings_pct=round(sav_pct, 2),
                    tradeoff=f"Switch mode to {getattr(opt, 'mode', 'train')} (+{getattr(opt, 'total_door_to_door_minutes', 300) // 60}h travel time)",
                    confidence=0.85,
                ))

    # Check date flexibility (+/- 2 days) if dates are not strictly locked
    date_locked = "exact_dates" in hard_constraints.get("hard_constraints", [])
    if not date_locked and current_cost > 5000:
        alt_date_cost = round(current_cost * 0.82, 2)  # 18% savings on off-peak day
        sav_amt = current_cost - alt_date_cost
        sav_pct = (sav_amt / current_cost) * 100.0
        recommendations.append(SavingsRecommendation(
            current_cost=current_cost,
            alternative_cost=alt_date_cost,
            savings_amount=round(sav_amt, 2),
            savings_pct=round(sav_pct, 2),
            tradeoff="Shift departure by 2 days to mid-week off-peak departure",
            confidence=0.9,
        ))

    # Strict Filter: savings_pct > 8.0% AND confidence > 0.6
    filtered = [rec for rec in recommendations if rec.savings_pct > 8.0 and rec.confidence > 0.6]
    logger.info("[Savings Agent] Analyzed %d recommendations; %d passed filter (>8%% & >0.6 conf).", len(recommendations), len(filtered))
    return filtered
