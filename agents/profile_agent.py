from dotenv import load_dotenv

load_dotenv()

from langchain_groq import ChatGroq

from langchain_core.prompts import ChatPromptTemplate

from schemas.user_profile import UserProfile

# ---------------------------------------------------
# LLM
# ---------------------------------------------------

llm = ChatGroq(

    model="llama-3.1-8b-instant",

    temperature=0,

    max_retries=6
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