import json

import os

from schemas.user_profile import UserProfile

# ---------------------------------------------------
# PROFILE FILE
# ---------------------------------------------------

PROFILE_PATH = "memory/user_profile.json"

# ---------------------------------------------------
# LOAD PROFILE
# ---------------------------------------------------

def load_profile():
    if not os.path.exists(PROFILE_PATH):
        return UserProfile()
    try:
        with open(PROFILE_PATH, "r") as f:
            data = json.load(f)
        return UserProfile(**data)
    except Exception:
        return UserProfile()

# ---------------------------------------------------
# SAVE PROFILE
# ---------------------------------------------------

def save_profile(profile: UserProfile):

    with open(

        PROFILE_PATH,

        "w"
    ) as f:

        json.dump(

            profile.dict(),

            f,

            indent=4
        )


# ---------------------------------------------------
# LIGHTWEIGHT PREFERENCE RETRIEVAL
# ---------------------------------------------------

DEEP_MEMORY_TRIGGERS = [
    "past trip",
    "previous trip",
    "previous itinerary",
    "history",
    "what did i",
    "where did i go",
    "remember when",
    "my past",
    "my previous",
    "procedural",
    "trip log",
    "last summer",
    "last winter",
    "last year",
    "previous hotel",
]


def should_trigger_deep_memory(query: str = "", state: dict | None = None) -> bool:
    """
    Determines whether full 3-lane vector memory retrieval (episodic/semantic/procedural ChromaDB)
    is materially required for the query.

    Returns False for ordinary travel queries, routing them to fast lightweight preference retrieval.
    """
    if state and state.get("force_deep_memory"):
        return True

    q_lower = (query or "").lower()
    return any(trigger in q_lower for trigger in DEEP_MEMORY_TRIGGERS)


def get_lightweight_preferences(profile: UserProfile | None = None) -> list[str]:
    """
    Extract structured lightweight preferences from UserProfile without querying
    heavy 3-lane ChromaDB vector stores.

    Target categories extracted:
    - Budget preferences
    - Transport preferences
    - Climate preferences
    - Accommodation style
    - Food & dietary preferences
    - Accessibility & explicit constraints

    Preserves explicit user preferences over inferred vision preferences.
    """
    if profile is None:
        profile = load_profile()

    memories = []
    sources = profile.profile_source or {}

    # 1. Budget Preferences
    budget_source = sources.get("budget_style", "explicit" if profile.budget_style else "unknown")
    budget_parts = []
    if profile.budget_style:
        budget_parts.append(f"Style: {profile.budget_style}")
    max_b = profile.hard_constraints.get("max_budget")
    if max_b is not None:
        budget_parts.append(f"Max Budget: ₹{max_b:,}" if isinstance(max_b, (int, float)) else f"Max Budget: {max_b}")
    if budget_parts:
        memories.append(f"💰 Budget Preference ({budget_source}): {', '.join(budget_parts)}")

    # 2. Transport Preferences
    transport_source = sources.get("preferred_transport", "explicit" if profile.preferred_transport else "unknown")
    transport_parts = []
    if profile.preferred_transport:
        transport_parts.append(f"Preferred: {profile.preferred_transport}")
    banned_tr = profile.hard_constraints.get("banned_transport")
    if banned_tr:
        banned_str = ", ".join(banned_tr) if isinstance(banned_tr, list) else str(banned_tr)
        transport_parts.append(f"Banned: {banned_str}")
    if transport_parts:
        memories.append(f"🚆 Transport Preference ({transport_source}): {', '.join(transport_parts)}")

    # 3. Climate Preferences
    climate_source = sources.get("climate_preference", "explicit" if profile.climate_preference else "unknown")
    if profile.climate_preference:
        memories.append(f"☀️ Climate Preference ({climate_source}): {profile.climate_preference}")

    # 4. Accommodation & Travel Style
    acc_source = sources.get("travel_style", "explicit" if profile.travel_style else "unknown")
    acc_parts = []
    if profile.travel_style:
        acc_parts.append(f"Travel Style: {profile.travel_style}")
    hotel_style = profile.soft_preferences.get("hotel_style")
    if hotel_style:
        acc_parts.append(f"Hotel Style: {hotel_style}")
    if profile.aesthetic_tags:
        aesthetic_source = sources.get("aesthetic_tags", "inferred")
        acc_parts.append(f"Visual Aesthetics ({aesthetic_source}): {', '.join(profile.aesthetic_tags)}")
    if acc_parts:
        memories.append(f"🏨 Accommodation & Style ({acc_source}): {', '.join(acc_parts)}")

    # 5. Food & Dietary Preferences
    food_parts = []
    if profile.dietary_constraints:
        food_parts.append(f"Dietary Constraints (explicit): {', '.join(profile.dietary_constraints)}")
    if profile.food_preferences:
        food_source = sources.get("food_preferences", "explicit")
        food_parts.append(f"Preferences ({food_source}): {', '.join(profile.food_preferences)}")
    if food_parts:
        memories.append(f"🍲 Food & Dietary: {'; '.join(food_parts)}")

    # 6. Accessibility & Explicit User Constraints
    explicit_parts = []
    if profile.accessibility_needs:
        explicit_parts.append(f"Accessibility Needs (explicit): {', '.join(profile.accessibility_needs)}")

    other_hard = {k: v for k, v in profile.hard_constraints.items() if k not in ("max_budget", "banned_transport", "dietary")}
    if other_hard:
        explicit_parts.append(f"Hard Constraints (explicit): {other_hard}")

    other_soft = {k: v for k, v in profile.soft_preferences.items() if k not in ("hotel_style",)}
    if other_soft:
        explicit_parts.append(f"Soft Preferences (explicit): {other_soft}")

    if explicit_parts:
        memories.append(f"♿ Accessibility & Explicit Rules: {'; '.join(explicit_parts)}")

    if not memories:
        memories.append("👤 Traveler Profile: Default profile active (no explicit or inferred preferences set).")

    return memories