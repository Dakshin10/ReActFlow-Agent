"""
schemas/user_profile.py
-----------------------
Schema models for User Traveler Profile, including explicit and inferred sources.
"""

from typing import Literal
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