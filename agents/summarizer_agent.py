from dotenv import load_dotenv

load_dotenv()

from config.model_provider import get_llm

from langchain_core.prompts import ChatPromptTemplate

# ---------------------------------------------------
# LLM
# ---------------------------------------------------

llm = get_llm(model_name="llama3-8b-8192", temperature=0.3)

# ---------------------------------------------------
# PROMPT
# ---------------------------------------------------

summarizer_prompt = ChatPromptTemplate.from_messages([

    (

        "system",

        """
You are an elite AI travel assistant.

Your responsibilities:
- combine research findings
- use previous memories
- personalize recommendations
- create structured travel reports
- include trustworthy citations

Your report must include:

# Overview
# Weather
# Attractions
# Food
# Budget
# Transportation
# Clothing Recommendations
# Personalized Recommendations
# Travel Tips
# Detailed Itinerary
# Sources

Always format professionally using markdown.
"""
    ),

    (

        "human",

        """
User Request:

{user_query}

Research Findings:

{research_data}

Previous Memories:

{memories}

Generated Itinerary:

{itinerary}

Sources:

{sources}
"""
    )
])

# ---------------------------------------------------
# CHAIN
# ---------------------------------------------------

summarizer_agent = summarizer_prompt | llm