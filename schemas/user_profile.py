"""
schemas/user_profile.py
-----------------------
Schema models for User Traveler Profile, including explicit and inferred sources,
and hard constraints vs soft preferences split.
"""

from typing import Any, Literal
from pydantic import BaseModel, Field


class UserProfile(BaseModel):
    budget_style: str = Field(
        default="",
        description="The budget style of the traveler (e.g. budget, mid-range, luxury)"
    )

    favorite_destinations: list[str] = Field(
        default_factory=list,
        description="List of favorite or target destinations, e.g. ['Japan']"
    )

    food_preferences: list[str] = Field(
        default_factory=list,
        description="List of food preferences, e.g. ['local', 'sushi']"
    )

    preferred_transport: str = Field(
        default="",
        description="Preferred mode of transport (e.g. train, flight, car)"
    )

    climate_preference: str = Field(
        default="",
        description="Climate preference (e.g. hot, cold, temperate, tropical)"
    )

    travel_style: str = Field(
        default="",
        description="Travel style (e.g. adventure, luxury, backpacker)"
    )

    # Phase 6 Multimodal additions
    aesthetic_tags: list[str] = Field(
        default_factory=list,
        description="Extracted visual and aesthetic preference tags (e.g. minimalist, coastal, urban nightlife, alpine)"
    )

    profile_source: dict[str, Literal["explicit", "inferred"]] = Field(
        default_factory=dict,
        description="Tracks whether each profile field was explicitly stated by user text or inferred from reference photos"
    )

    # Phase 8 Hard vs Soft Constraints Split
    hard_constraints: dict[str, Any] = Field(
        default_factory=dict,
        description="Non-negotiable hard constraints (e.g. {'max_budget': 100000, 'dietary': ['vegetarian'], 'banned_transport': ['flight']})"
    )

    soft_preferences: dict[str, Any] = Field(
        default_factory=dict,
        description="Nice-to-have soft preferences (e.g. {'pace': 'relaxed', 'hotel_style': 'boutique'})"
    )

    # Phase 12 India-First Localization additions
    notification_channel_pref: str = Field(
        default="whatsapp",
        description="Notification channel preference ('whatsapp', 'email', 'in_app_only')"
    )

    # Phase 14 Context & Trust Tag additions
    accessibility_needs: list[str] = Field(
        default_factory=list,
        description="Explicit accessibility requirements e.g. ['wheelchair', 'step_free']"
    )

    dietary_constraints: list[str] = Field(
        default_factory=list,
        description="Explicit dietary requirements e.g. ['vegan', 'halal', 'kosher', 'vegetarian', 'gluten_free']"
    )

    output_language: str = Field(
        default="en",
        description="Output language for final reports ('en', 'ta', 'hi')"
    )