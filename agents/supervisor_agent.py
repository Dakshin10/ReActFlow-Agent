from dotenv import load_dotenv

load_dotenv()

from langchain_groq import ChatGroq

from langchain_core.prompts import ChatPromptTemplate

from pydantic import BaseModel, Field

# ---------------------------------------------------
# LLM
# ---------------------------------------------------

llm = ChatGroq(

    model="llama-3.1-8b-instant",

    temperature=0,

    max_retries=6
)

# ---------------------------------------------------
# OUTPUT SCHEMA
# ---------------------------------------------------

class SupervisorDecision(BaseModel):

    decision: str = Field(

        description="""
        Either:
        - approve
        - retry
        """
    )

    feedback: str = Field(

        description="""
        Explanation of the decision.
        """
    )

# ---------------------------------------------------
# STRUCTURED OUTPUT
# ---------------------------------------------------

structured_llm = llm.with_structured_output(

    SupervisorDecision
)

# ---------------------------------------------------
# PROMPT
# ---------------------------------------------------

supervisor_prompt = ChatPromptTemplate.from_messages([

    (

        "system",

        """
You are a supervisor AI agent.

Your job:
- evaluate research quality
- determine if research is sufficient
- request retries if information is weak
"""
    ),

    (

        "human",

        """
User Query:

{user_query}

Research Findings:

{research_results}
"""
    )
])

# ---------------------------------------------------
# CHAIN
# ---------------------------------------------------

supervisor_agent = supervisor_prompt | structured_llm