from dotenv import load_dotenv

load_dotenv()

from langchain_groq import ChatGroq
from langchain_core.prompts import ChatPromptTemplate
from pydantic import BaseModel, Field

from tools.tavily_search import tavily_search

# ---------------------------------------------------
# LLM
# ---------------------------------------------------

llm = ChatGroq(

    model="llama-3.3-70b-versatile",

    temperature=0
)

# ---------------------------------------------------
# OUTPUT SCHEMA
# ---------------------------------------------------

class ResearchResult(BaseModel):

    findings: list[str] = Field(

        description="""
        Important travel research findings.
        """
    )

# ---------------------------------------------------
# STRUCTURED OUTPUT
# ---------------------------------------------------

structured_llm = llm.with_structured_output(

    ResearchResult
)

# ---------------------------------------------------
# PROMPT
# ---------------------------------------------------

research_prompt = ChatPromptTemplate.from_messages([

    (

        "system",

        """
You are an AI research agent.

Research travel-related information and summarize findings clearly.
"""
    ),

    (

        "human",

        """
Task:

{task}

Search Results:

{search_results}
"""
    )
])

# ---------------------------------------------------
# RESEARCH FUNCTION
# ---------------------------------------------------

def run_research(task: str):

    search_results = tavily_search.invoke({

        "query": task,
        "topic": "general"
    })

    chain = research_prompt | structured_llm

    result = chain.invoke({

        "task": task,

        "search_results": str(search_results)
    })

    return result