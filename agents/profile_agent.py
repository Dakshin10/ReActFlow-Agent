from dotenv import load_dotenv

load_dotenv()

from langchain_groq import ChatGroq
from langchain_core.prompts import ChatPromptTemplate

from schemas.user_profile import UserProfile
from memory.profile_memory import load_profile
from memory.rag_memory import save_memory

# ---------------------------------------------------
# LLM
# ---------------------------------------------------

llm = ChatGroq(
    model="llama-3.1-8b-instant",
    temperature=0,
    max_retries=6,
)

# ---------------------------------------------------
# STRUCTURED OUTPUT
# ---------------------------------------------------

structured_llm = llm.with_structured_output(
    UserProfile
)

# ---------------------------------------------------
# PROMPT
# ---------------------------------------------------

profile_prompt = ChatPromptTemplate.from_messages([
    (
        "system",
        """
You are a user profile extraction AI.

Analyze the user's travel request and extract profile fields.

CRITICAL INSTRUCTIONS:
- favorite_destinations MUST be a JSON array/list of strings, e.g., ["Tokyo", "Kyoto"]. NEVER output it as a single string.
- food_preferences MUST be a JSON array/list of strings, e.g., ["local", "sushi"]. NEVER output it as a single string.
- Extract any explicit hard_constraints (e.g. dietary restrictions, budget limits) or soft_preferences (e.g. boutique lodging).
- Only extract information if clearly implied. If not implied, leave empty or default.
"""
    ),
    (
        "human",
        """
User Query:

{user_query}
"""
    )
])

# ---------------------------------------------------
# CHAIN
# ---------------------------------------------------

profile_agent = profile_prompt | structured_llm


# ---------------------------------------------------
# PREFERENCE LEARNING LOOP
# ---------------------------------------------------

def record_feedback(session_id: str, itinerary_element: str, accepted: bool) -> str:
    """
    Records user feedback (accepted/rejected) on an itinerary element into
    procedural RAG memory along with the traveler profile snapshot.
    """
    try:
        profile = load_profile()
        status_label = "ACCEPTED 👍" if accepted else "REJECTED 👎"
        pattern_text = (
            f"Preference Feedback [{status_label}] (Session: {session_id})\n"
            f"Itinerary Element: {itinerary_element}\n"
            f"Traveler Profile Snapshot:\n"
            f"  Travel Style: {profile.travel_style}\n"
            f"  Climate Pref: {profile.climate_preference}\n"
            f"  Food Prefs: {profile.food_preferences}\n"
            f"  Aesthetics: {profile.aesthetic_tags}\n"
            f"  Hard Constraints: {profile.hard_constraints}\n"
            f"  Soft Preferences: {profile.soft_preferences}\n"
        )
        save_memory(pattern_text, lane="procedural")
        return f"Recorded feedback '{status_label}' for element."
    except Exception as exc:
        return f"Failed to record feedback: {exc}"