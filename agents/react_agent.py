from dotenv import load_dotenv

load_dotenv()

from langchain_groq import ChatGroq

from langgraph.prebuilt import create_react_agent

from tools.tavily_search import tavily_search
from tools.weather_tool import weather_tool
from tools.budget_tool import budget_tool
from tools.clothing_tool import clothing_tool

from prompts.system_prompt import SYSTEM_PROMPT

from memory.memory_manager import memory

# ---------------------------------------------------
# LLM
# ---------------------------------------------------

llm = ChatGroq(

    model="llama-3.3-70b-versatile",

    temperature=0
)

# ---------------------------------------------------
# TOOLS
# ---------------------------------------------------

tools = [

    tavily_search,
    weather_tool,
    clothing_tool,
    budget_tool
]

# ---------------------------------------------------
# REACT AGENT
# ---------------------------------------------------

react_agent = create_react_agent(

    model=llm,

    tools=tools,

    prompt=SYSTEM_PROMPT,

    checkpointer=memory
)