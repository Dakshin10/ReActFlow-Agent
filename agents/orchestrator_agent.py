from dotenv import load_dotenv

load_dotenv()

from langchain_groq import ChatGroq
from langchain_core.prompts import ChatPromptTemplate

from pydantic import BaseModel, Field
from typing import Literal

# ---------------------------------------------------
# OUTPUT SCHEMA
# ---------------------------------------------------

class OrchestratorDecision(BaseModel):
    """Decision made by the orchestrator about query complexity and routing."""

    complexity: Literal["simple", "standard", "complex"] = Field(
        description=(
            "Query complexity level:\n"
            "- 'simple'  : single city, less than 5 days, no special budget constraints\n"
            "- 'standard': default — 7-agent pipeline (up to 10 days, single country)\n"
            "- 'complex' : multi-country, more than 10 days, OR explicit budget constraints "
            "requiring extra research passes"
        )
    )

    skip_agents: list[str] = Field(
        default_factory=list,
        description=(
            "Names of agents to skip for this query. "
            "For SIMPLE queries, include 'profile_agent'. "
            "For STANDARD and COMPLEX queries, leave empty."
        )
    )

    extra_research_passes: int = Field(
        default=0,
        description=(
            "Number of extra research passes to run after the first supervisor approval. "
            "0 for SIMPLE and STANDARD. 1 or 2 for COMPLEX queries."
        )
    )

    reasoning: str = Field(
        description="Brief reasoning for the complexity classification."
    )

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

structured_llm = llm.with_structured_output(OrchestratorDecision)

# ---------------------------------------------------
# PROMPT
# ---------------------------------------------------

orchestrator_prompt = ChatPromptTemplate.from_messages([
    (
        "system",
        """You are a travel planning orchestrator AI.

Your job is to classify the complexity of a travel query to route it through the correct pipeline.

Classification rules:

SIMPLE  → single city destination, trip duration < 5 days, no special budget analysis needed.
          Skip the profile agent. Use a single research worker.

STANDARD → default pipeline. Single country, up to 10 days, OR when complexity is unclear.
           Run all agents. No extra research passes.

COMPLEX  → multi-country itinerary, OR trip duration > 10 days, OR query explicitly mentions
           tight budget constraints / cost optimization requiring deeper research.
           Run all agents. Set extra_research_passes to 1 (or 2 for very complex queries).

When in doubt, classify as STANDARD.
""",
    ),
    (
        "human",
        "Travel Query: {user_query}",
    ),
])

# ---------------------------------------------------
# CHAIN
# ---------------------------------------------------

orchestrator_agent = orchestrator_prompt | structured_llm
