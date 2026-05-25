from langchain_tavily import TavilySearch
from langchain.tools import tool

tavily = TavilySearch(
    max_results=5
)

@tool
def tavily_search(query: str, topic: str = "general"):
    """
    Search the web using Tavily Search API.
    Useful for:
    - travel research
    - weather
    - tourist attractions
    - current information
    """

    results = tavily.invoke({

        "query": query,
        "topic": topic
    })

    return results