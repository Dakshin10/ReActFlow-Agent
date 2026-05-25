from dotenv import load_dotenv

load_dotenv()

from langchain_groq import ChatGroq

from langchain_core.prompts import ChatPromptTemplate

# ---------------------------------------------------
# LLM
# ---------------------------------------------------

llm = ChatGroq(

    model="llama-3.3-70b-versatile",

    temperature=0.4,

    max_retries=6
)

# ---------------------------------------------------
# PROMPT
# ---------------------------------------------------

itinerary_prompt = ChatPromptTemplate.from_messages([

    (

        "system",

        """
You are an elite AI itinerary planner.

Your job:
- create detailed day-by-day itineraries
- optimize travel schedules
- balance sightseeing and rest
- include transportation suggestions
- include food recommendations
- include estimated daily budgets

Format output beautifully using markdown.

Each day must include:

- Morning
- Afternoon
- Evening
- Food
- Transport
- Budget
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

itinerary_agent = itinerary_prompt | llm