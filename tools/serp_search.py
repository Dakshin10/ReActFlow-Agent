from serpapi import GoogleSearch

import os

from dotenv import load_dotenv

from langchain.tools import tool

load_dotenv()

# ---------------------------------------------------
# SERP SEARCH TOOL
# ---------------------------------------------------

@tool
def serp_search(

    query: str
):

    """
    Search Google using SerpAPI.
    """

    params = {

        "engine": "google",

        "q": query,

        "api_key": os.getenv(

            "SERPAPI_API_KEY"
        )
    }

    search = GoogleSearch(

        params
    )

    results = search.get_dict()

    return results