from dotenv import load_dotenv

load_dotenv()

from langchain_groq import ChatGroq
from langchain_core.prompts import ChatPromptTemplate

# ---------------------------------------------------
# LLM
# ---------------------------------------------------

llm = ChatGroq(

    model="llama-3.3-70b-versatile",

    temperature=0.3
)

# ---------------------------------------------------
# PROMPT
# ---------------------------------------------------

summarizer_prompt = ChatPromptTemplate.from_messages([

    (

        "system",

        """
You are an expert AI travel assistant.

Create a structured travel report using the research findings.

Include:
- Weather
- Attractions
- Budget
- Food
- Transportation
- Clothing Recommendations
"""
    ),

    (

        "human",

        """
User Request:

{user_query}

Research Findings:

{research_data}
"""
    )
])

# ---------------------------------------------------
# CHAIN
# ---------------------------------------------------

summarizer_agent = summarizer_prompt | llm