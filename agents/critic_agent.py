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
            "True if the itinerary adequately addresses the user's stated preferences "
            "(travel style, food preferences, budget style, transport preferences, etc.)."
        )
    )

    missing_elements: list[str] = Field(
        default_factory=list,
        description=(
            "List of specific elements missing or inadequately covered in the itinerary, "
            "based on the user profile and research findings. "
            "Example: ['no hiking day despite hiking preference', "
            "'budget not aligned with mid-range style', "
            "'no local food recommendations despite food preference']"
        )
    )

    verdict: Literal["pass", "revise"] = Field(
        description=(
            "'pass'   — itinerary satisfies profile and research quality bar.\n"
            "'revise' — itinerary is missing key elements; revision needed."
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
- Compare the generated itinerary against the user's travel profile and research findings.
- Identify any missing elements, mismatches, or gaps.
- Return a verdict of 'pass' if the itinerary is satisfactory, or 'revise' if improvements are needed.

Be constructive and specific. List concrete missing_elements only if they are clearly important
based on the user's profile (budget style, travel style, food preferences, transport preferences).

If the itinerary is generally good but has minor gaps, return 'pass' with those gaps noted in missing_elements.
Only return 'revise' for significant, impactful omissions.
""",
    ),
    (
        "human",
        """User Travel Query:
{user_query}

User Profile:
{user_profile}

Research Findings:
{research_results}

Generated Itinerary:
{itinerary}

Evaluate the itinerary against the user profile and research findings.
""",
    ),
])

# ---------------------------------------------------
# CHAIN
# ---------------------------------------------------

critic_agent = critic_prompt | structured_llm
