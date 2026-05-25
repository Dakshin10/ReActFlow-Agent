from pydantic import BaseModel, Field

# ---------------------------------------------------
# USER PROFILE
# ---------------------------------------------------

class UserProfile(BaseModel):

    budget_style: str = Field(default="", description="The budget style of the traveler (e.g., budget, mid-range, luxury)")

    favorite_destinations: list[str] = Field(default_factory=list, description="List of favorite or target destinations. MUST be an array/list of strings, e.g., ['Japan']")

    food_preferences: list[str] = Field(default_factory=list, description="List of food preferences. MUST be an array/list of strings, e.g., ['local']")

    preferred_transport: str = Field(default="", description="Preferred mode of transport")

    climate_preference: str = Field(default="", description="Climate preference (e.g., hot, cold, temperate)")

    travel_style: str = Field(default="", description="Travel style (e.g., adventure, luxury, backpacker)")