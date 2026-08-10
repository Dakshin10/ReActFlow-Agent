"""
agents/itinerary_agent.py
-------------------------
Itinerary Agent generating multi-variant travel itineraries (budget, balanced, comfort,
and interest_focused) for Vazhikaatti_AI.
"""

from __future__ import annotations

from typing import Any
from dotenv import load_dotenv
load_dotenv()

from langchain_groq import ChatGroq
from langchain_core.prompts import ChatPromptTemplate
from pydantic import BaseModel, Field


class DayPlan(BaseModel):
    day: int = Field(description="Day number")
    theme: str = Field(description="Main theme of the day")
    morning: str = Field(description="Morning activities")
    afternoon: str = Field(description="Afternoon activities")
    evening: str = Field(description="Evening activities")
    food_recommendations: list[str] = Field(default_factory=list, description="Food & dining spots")
    transport_mode: str = Field(default="train", description="Mode of transport used")
    estimated_daily_cost: float = Field(default=0.0, description="Estimated daily cost in INR")


class ItineraryVariant(BaseModel):
    variant_type: str = Field(description="Variant style: 'budget', 'balanced', 'comfort', or 'interest_focused'")
    days: list[DayPlan] = Field(default_factory=list)
    total_cost: float = Field(default=0.0, description="Total estimated variant cost in INR")
    tradeoffs_summary: str = Field(default="", description="1-2 sentences on what this variant optimizes for")


class MultiItineraryOutput(BaseModel):
    variants: list[ItineraryVariant] = Field(default_factory=list, description="List of generated itinerary variants")


llm = ChatGroq(
    model="llama-3.3-70b-versatile",
    temperature=0.3,
    max_retries=6,
)

structured_llm = llm.with_structured_output(MultiItineraryOutput)

itinerary_prompt = ChatPromptTemplate.from_messages([
    (
        "system",
        """
You are an elite AI travel itinerary planner.

Generate 3 to 4 distinct itinerary variants per run:
1. 'budget'   — Optimizes for minimum total cost, uses budget transport/hostels.
2. 'balanced' — Balances comfort, time efficiency, and mid-range pricing.
3. 'comfort'  — Premium transport/hotels with relaxed pace and private transfers.
4. (Optional) 'interest_focused' — e.g. 'food_focused' or 'adventure_focused' if user request emphasizes specific interests.

For each variant, provide day-by-day plans, total cost estimate in INR, and a 1-2 sentence tradeoffs_summary.
""",
    ),
    (
        "human",
        """
User Query: {user_query}
Research Data: {research_data}
User Profile: {user_profile}
Candidate Routes: {route_options}
""",
    ),
])

itinerary_variant_chain = itinerary_prompt | structured_llm
itinerary_agent = itinerary_variant_chain


def run_itinerary_generator(
    user_query: str,
    research_data: str,
    user_profile: dict[str, Any] | None = None,
    route_options: list[Any] | None = None,
) -> MultiItineraryOutput:
    """Generates 3-4 itinerary variants."""
    try:
        res = itinerary_variant_chain.invoke({
            "user_query": user_query,
            "research_data": research_data[:3000],
            "user_profile": str(user_profile or {}),
            "route_options": str(route_options or []),
        })
        if isinstance(res, MultiItineraryOutput) and len(res.variants) >= 3:
            return res
    except Exception:
        pass

    # Fallback multi-variant output
    return MultiItineraryOutput(
        variants=[
            ItineraryVariant(
                variant_type="budget",
                total_cost=15000.0,
                tradeoffs_summary="Optimized for budget travelers with train transport and budget stays.",
                days=[
                    DayPlan(
                        day=1,
                        theme="City Exploration",
                        morning="Arrive & visit public monuments",
                        afternoon="Local market walking tour",
                        evening="Street food dining",
                        food_recommendations=["Local Veg Thali"],
                        transport_mode="train",
                        estimated_daily_cost=2500.0,
                    )
                ],
            ),
            ItineraryVariant(
                variant_type="balanced",
                total_cost=28000.0,
                tradeoffs_summary="Balanced comfort and sightseeing efficiency with 3-star stays.",
                days=[
                    DayPlan(
                        day=1,
                        theme="Highlights & Culture",
                        morning="Guided museum & heritage walk",
                        afternoon="Central cafe lunch & park stroll",
                        evening="Fine casual dining",
                        food_recommendations=["Heritage Restaurant"],
                        transport_mode="flight",
                        estimated_daily_cost=4500.0,
                    )
                ],
            ),
            ItineraryVariant(
                variant_type="comfort",
                total_cost=55000.0,
                tradeoffs_summary="Luxury experience with private transfers and 5-star hotel stays.",
                days=[
                    DayPlan(
                        day=1,
                        theme="Luxury & Spa",
                        morning="Private airport transfer & resort check-in",
                        afternoon="Private villa lunch & spa treatment",
                        evening="Fine dining tasting menu",
                        food_recommendations=["Chef Special Tasting Menu"],
                        transport_mode="flight",
                        estimated_daily_cost=12000.0,
                    )
                ],
            ),
        ]
    )