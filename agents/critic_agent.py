from dotenv import load_dotenv

load_dotenv()

from langchain_groq import ChatGroq
from langchain_core.prompts import ChatPromptTemplate

from pydantic import BaseModel, Field
from typing import Literal

# ---------------------------------------------------
# OUTPUT SCHEMA
# ---------------------------------------------------

class CriticDecision(BaseModel):
    """Critic evaluation of the generated itinerary against user profile and research."""

    satisfies_profile: bool = Field(
        description=(
            "True if the itinerary adequately addresses the user's hard constraints and soft preferences."
        )
    )

    missing_elements: list[str] = Field(
        default_factory=list,
        description=(
            "List of specific elements missing or inadequately covered in the itinerary, "
            "categorized by hard constraint violations vs soft preference misses."
        )
    )

    verdict: Literal["pass", "revise"] = Field(
        description=(
            "'pass'   — all hard constraints met; minor soft preference misses allowed.\n"
            "'revise' — ANY hard constraint is violated (e.g. dietary violation, budget breach, banned transport)."
        )
    )

# ---------------------------------------------------
# LLM — 70b for nuanced profile-vs-itinerary comparison
# ---------------------------------------------------

llm = ChatGroq(
    model="llama-3.3-70b-versatile",
    temperature=0,
    max_retries=6,
)

# ---------------------------------------------------
# STRUCTURED OUTPUT
# ---------------------------------------------------

structured_llm = llm.with_structured_output(CriticDecision)

# ---------------------------------------------------
# PROMPT
# ---------------------------------------------------

critic_prompt = ChatPromptTemplate.from_messages([
    (
        "system",
        """You are an elite AI travel critic and quality reviewer.

Your job:
- Compare the generated itinerary against the user's hard_constraints (non-negotiables) and soft_preferences (nice-to-haves).
- STRICT RULE FOR VERDICT:
  - If ANY hard_constraint is violated (e.g. dietary restriction ignored, max budget breached, banned transport used, destination missed): verdict MUST be 'revise'.
  - If hard_constraints are ALL satisfied, but some soft_preferences are missed: verdict SHOULD BE 'pass', and list the missed soft preferences in missing_elements.
""",
    ),
    (
        "human",
        """User Travel Query:
{user_query}

User Profile (including hard_constraints & soft_preferences):
{user_profile}

Research Findings:
{research_results}

Generated Itinerary:
{itinerary}

Evaluate the itinerary against hard constraints and soft preferences.
""",
    ),
])

# ---------------------------------------------------
# CHAIN
# ---------------------------------------------------

critic_agent = critic_prompt | structured_llm
