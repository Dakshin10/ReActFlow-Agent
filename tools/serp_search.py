"""
tools/serp_search.py
--------------------
Search Google using SerpAPI via direct HTTP interface.
"""

from __future__ import annotations

import os
import httpx
from dotenv import load_dotenv
from langchain_core.tools import tool

load_dotenv()


@tool
def serp_search(query: str):
    """
    Search Google using SerpAPI.
    """
    api_key = os.getenv("SERPAPI_API_KEY")
    if not api_key:
        return {"error": "SERPAPI_API_KEY not configured"}

    try:
        resp = httpx.get(
            "https://serpapi.com/search.json",
            params={"engine": "google", "q": query, "api_key": api_key},
            timeout=15,
        )
        resp.raise_for_status()
        return resp.json()
    except Exception as exc:
        return {"error": f"SerpAPI search failed: {exc}"}