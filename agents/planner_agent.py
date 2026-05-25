from dotenv import load_dotenv

load_dotenv()

from langchain_groq import ChatGroq
from langchain_core.prompts import ChatPromptTemplate
from pydantic import BaseModel, Field

# ---------------------------------------------------
# LLM
# ---------------------------------------------------

llm = ChatGroq(

    model="llama-3.3-70b-versatile",

    temperature=0
)

# ---------------------------------------------------
# STRUCTURED OUTPUT
# ---------------------------------------------------

class TravelPlan(BaseModel):

    tasks: list[str] = Field(

        description="""
        List of travel planning tasks.
        """
    )

# ---------------------------------------------------
# STRUCTURED LLM
# ---------------------------------------------------

structured_llm = llm.with_structured_output(

    TravelPlan
)

# ---------------------------------------------------
# PROMPT
# ---------------------------------------------------

planner_prompt = ChatPromptTemplate.from_messages([

    (

        "system",

        """
You are an expert AI planning agent.

Break the travel request into smaller tasks.

Only generate task lists.
"""
    ),

    (

        "human",

        "{user_query}"
    )
])

# ---------------------------------------------------
# CHAIN
# ---------------------------------------------------

planner_agent = planner_prompt | structured_llm