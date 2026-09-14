from langchain_tavily import TavilySearch

from langchain_core.tools import tool

# ---------------------------------------------------
# TAVILY TOOL
# ---------------------------------------------------

tavily = TavilySearch(

    max_results=5
)

# ---------------------------------------------------
# SEARCH TOOL
# ---------------------------------------------------

@tool
def tavily_search(

    query: str,

    topic: str = "general"
):

    """
    Search the web using Tavily.
    """

    results = tavily.invoke({

        "query": query,

        "topic": topic
    })

    return results