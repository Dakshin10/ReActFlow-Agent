from dotenv import load_dotenv

load_dotenv()

import json

from langchain_groq import ChatGroq
from langchain_core.prompts import ChatPromptTemplate

from tools.tavily_search import tavily_search
from tools.serp_search import serp_search

from schemas.research_schema import ResearchResult, Source

# ---------------------------------------------------
# LLM  — must be 70b for reliable nested tool-call output
# ---------------------------------------------------

llm = ChatGroq(
    model="llama-3.3-70b-versatile",
    temperature=0,
    max_retries=6,
)

# ---------------------------------------------------
# STRUCTURED OUTPUT
# ---------------------------------------------------

structured_llm = llm.with_structured_output(ResearchResult)

# ---------------------------------------------------
# PROMPT  — no webpage_content variable (scraping removed)
# ---------------------------------------------------

research_prompt = ChatPromptTemplate.from_messages([
    (
        "system",
        """
You are an elite AI travel research agent.

From the search results provided:
- Extract the most important travel facts
- Identify transport options, attractions, hotels, budget tips
- Return exactly 3-6 concise bullet-point findings
- Include only the sources that were actually cited

IMPORTANT: findings must be a list of strings.
IMPORTANT: sources must be a list of objects with title, url, content.
""",
    ),
    (
        "human",
        """
Research Task: {task}

Tavily Search Results:
{tavily_results}

Google Search Results:
{google_results}
""",
    ),
])

# ---------------------------------------------------
# RESEARCH FUNCTION  — browser scraping removed for speed
# ---------------------------------------------------

def run_research(task: str) -> ResearchResult:

    # ---------------------------------------------------
    # TAVILY SEARCH
    # ---------------------------------------------------

    try:
        tavily_raw = tavily_search.invoke({"query": task, "topic": "general"})
    except Exception:
        tavily_raw = {}

    if isinstance(tavily_raw, str):
        try:
            tavily_raw = json.loads(tavily_raw)
        except Exception:
            tavily_raw = {}

    if not isinstance(tavily_raw, dict):
        tavily_raw = {}

    # ---------------------------------------------------
    # GOOGLE SEARCH
    # ---------------------------------------------------

    try:
        google_raw = serp_search.invoke({"query": task})
    except Exception:
        google_raw = {}

    if isinstance(google_raw, str):
        try:
            google_raw = json.loads(google_raw)
        except Exception:
            google_raw = {}

    if not isinstance(google_raw, dict):
        google_raw = {}

    # ---------------------------------------------------
    # CONDENSE — only title + url + snippet (no full pages)
    # ---------------------------------------------------

    sources: list[Source] = []

    condensed_tavily = []
    for r in tavily_raw.get("results", [])[:5]:
        snippet = (r.get("content") or "")[:300]
        condensed_tavily.append({
            "title": r.get("title", ""),
            "url": r.get("url", ""),
            "snippet": snippet,
        })
        sources.append(Source(
            title=r.get("title", ""),
            url=r.get("url", ""),
            content=snippet,
        ))

    condensed_google = []
    for r in google_raw.get("organic_results", [])[:4]:
        snippet = (r.get("snippet") or "")[:200]
        condensed_google.append({
            "title": r.get("title", ""),
            "link": r.get("link", ""),
            "snippet": snippet,
        })
        sources.append(Source(
            title=r.get("title", ""),
            url=r.get("link", ""),
            content=snippet,
        ))

    # ---------------------------------------------------
    # LLM CHAIN
    # ---------------------------------------------------

    chain = research_prompt | structured_llm

    result: ResearchResult = chain.invoke({
        "task": task,
        "tavily_results": str(condensed_tavily),
        "google_results": str(condensed_google),
    })

    # Attach deduplicated source list collected above
    result.sources = sources

    return result