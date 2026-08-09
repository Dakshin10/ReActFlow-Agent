"""
agents/intake_agent.py
----------------------
Constraint Extraction & Intake Agent for Vazhikaatti_AI.

Analyzes raw user travel queries and extracts structured TripConstraints using
Groq Llama-3.3-70B-Versatile. Distinguishes hard constraints from soft preferences
and flags ambiguous or missing critical fields.
"""

from __future__ import annotations

import logging
from typing import Literal

from dotenv import load_dotenv
load_dotenv()

from langchain_groq import ChatGroq
from langchain_core.prompts import ChatPromptTemplate
from pydantic import BaseModel, Field

logger = logging.getLogger("intake_agent")

# Initialize Intake LLM (Groq Llama-3.3-70B-Versatile)
intake_llm = ChatGroq(
    model="llama-3.3-70b-versatile",
    temperature=0.1,
    max_retries=6,
)


class TripConstraints(BaseModel):
    origin: str | None = Field(default=None, description="Departure city or airport")
    destination: str | None = Field(default=None, description="Target destination city, country, or region")
    start_date: str | None = Field(default=None, description="ISO format start date (e.g. 2026-12-01) or month name")
    end_date: str | None = Field(default=None, description="ISO format end date or None")
    duration_days: int | None = Field(default=None, description="Total trip duration in days")
    num_travelers: int = Field(default=1, description="Number of travelers")
    traveler_ages: list[int] = Field(default_factory=list, description="List of traveler ages if specified")
    passport_country: str | None = Field(default=None, description="Passport issuing country for visa analysis")
    visa_status_known: bool = Field(default=False, description="True if visa status or visa-free entry is confirmed")
    budget_amount: float | None = Field(default=None, description="Numeric total budget amount")
    budget_currency: str = Field(default="INR", description="Currency code (e.g. INR, USD, EUR)")
    cabin_class: str | None = Field(default=None, description="Flight cabin class (e.g. economy, business)")
    baggage_requirements: str | None = Field(default=None, description="Baggage allowances or constraints")
    accommodation_prefs: list[str] = Field(default_factory=list, description="Hotel/lodging preferences")
    loyalty_programs: list[str] = Field(default_factory=list, description="Airline/hotel loyalty program numbers or names")
    transport_mode_prefs: list[str] = Field(default_factory=list, description="Transport preferences (e.g. ['train', 'avoid_flight'])")
    activity_interests: list[str] = Field(default_factory=list, description="Activities or sights interested in")
    dietary_constraints: list[str] = Field(default_factory=list, description="Strict dietary constraints (e.g. ['vegetarian', 'jain', 'halal', 'vegan'])")
    accessibility_needs: list[str] = Field(default_factory=list, description="Accessibility requirements")
    pace_preference: Literal["relaxed", "moderate", "packed"] | None = Field(default=None, description="Trip pacing style")
    hard_constraints: list[str] = Field(
        default_factory=list,
        description="Non-negotiable constraints that MUST hold (e.g. 'no red-eye flights', 'vegetarian food only', 'max budget 100000 INR')"
    )
    soft_preferences: list[str] = Field(
        default_factory=list,
        description="Nice-to-have preferences (e.g. 'prefer boutique hotels', 'window seat')"
    )
    ambiguous_fields: list[str] = Field(
        default_factory=list,
        description="List of critical fields that were missing or ambiguous in the query (e.g. ['destination', 'start_date', 'num_travelers', 'budget_amount'])"
    )


intake_prompt = ChatPromptTemplate.from_messages([
    (
        "system",
        """
You are an expert travel intake specialist. Analyze the user's travel request and extract structured trip constraints.

Key Instructions:
1. Identify explicit fields: origin, destination, dates, duration, num_travelers, budget, dietary, etc.
2. Separate hard_constraints (non-negotiables) from soft_preferences (nice-to-haves).
3. Identify ambiguous_fields: If any of [destination, start_date, num_travelers, budget_amount] are NOT specified or are unclear, add their field names to ambiguous_fields!
   - Example: If user query is "Plan a 7-day trip for 2 people in December", destination and budget_amount are missing. Add ["destination", "budget_amount"] to ambiguous_fields.
   - Example: If user query is "Plan a trip to Japan with 100000 INR budget", start_date and num_travelers (default 1) may be ambiguous.
""",
    ),
    ("human", "{user_query}"),
])

intake_chain = intake_prompt | intake_llm.with_structured_output(TripConstraints)


def run_intake_agent(user_query: str) -> TripConstraints:
    """
    Extracts structured TripConstraints from raw user query.
    """
    if not user_query:
        return TripConstraints(ambiguous_fields=["destination", "start_date", "num_travelers", "budget_amount"])

    try:
        constraints: TripConstraints = intake_chain.invoke({"user_query": user_query})

        # Heuristic double-check for critical fields
        missing_critical = []
        if not constraints.destination:
            missing_critical.append("destination")
        if not constraints.start_date and not constraints.duration_days:
            missing_critical.append("start_date")
        if constraints.budget_amount is None:
            missing_critical.append("budget_amount")

        for field in missing_critical:
            if field not in constraints.ambiguous_fields:
                constraints.ambiguous_fields.append(field)

        logger.info("[Intake Agent] Extracted constraints (ambiguous: %s)", constraints.ambiguous_fields)
        return constraints
    except Exception as exc:
        logger.warning("[Intake Agent] Extraction failed (%s); returning default with ambiguous fields.", exc)
        return TripConstraints(ambiguous_fields=["destination", "start_date", "budget_amount"])
