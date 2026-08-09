"""
agents/research_agent.py
------------------------
Research Agent with MCP client integration and multi-query decomposition.

Features:
1. Multi-query decomposition via Groq 8B (llama-3.1-8b-instant): rewrites sub-task
   into 2-3 search query variants.
2. Calls search tools via MCP client (mcp_server.client.mcp_client) over HTTP.
   Falls back gracefully to direct tool invocation if the MCP server is unreachable.
3. Merges + deduplicates results from all query variants before LLM synthesis.
4. Uses llama-3.3-70b-versatile for structured output synthesis into ResearchResult.
"""

from __future__ import annotations

import json
import logging
import time
from datetime import datetime, timezone
from typing import Any

from dotenv import load_dotenv
load_dotenv()

from langchain_groq import ChatGroq
from langchain_core.prompts import ChatPromptTemplate
from pydantic import BaseModel, Field

from schemas.research_schema import ResearchResult, Source
from mcp_server.client import mcp_client

logger = logging.getLogger("research_agent")

# ---------------------------------------------------
# LLM CONFIG
# ---------------------------------------------------

# Cheap Groq 8B model for query decomposition
decomp_llm = ChatGroq(
    model="llama-3.1-8b-instant",
    temperature=0.2,
    max_retries=6,
)

# 70B model for high-precision structured synthesis
synthesis_llm = ChatGroq(
    model="llama-3.3-70b-versatile",
    temperature=0,
    max_retries=6,
)

# ---------------------------------------------------
# QUERY DECOMPOSITION SCHEMA & CHAIN
# ---------------------------------------------------

class QueryVariants(BaseModel):
    variants: list[str] = Field(
        description="2 to 3 distinct search query variants optimized for travel research engines"
    )


decomp_prompt = ChatPromptTemplate.from_messages([
    (
        "system",
        "You are an expert search query expansion assistant. "
        "Given a travel research task, rewrite it into 2 to 3 distinct, concise search query variants "
        "to maximize search retrieval coverage (e.g. key sights, transport options, budget tips)."
    ),
    ("human", "Task: {task}"),
])

decomp_chain = decomp_prompt | decomp_llm.with_structured_output(QueryVariants)

# ---------------------------------------------------
# SYNTHESIS PROMPT
# ---------------------------------------------------

structured_synthesis_llm = synthesis_llm.with_structured_output(ResearchResult)

research_prompt = ChatPromptTemplate.from_messages([
    (
        "system",
        """
You are an elite AI travel research agent.

From the search results provided from multiple search query variants:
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
# HELPER: CALL TOOL VIA MCP OR FALLBACK
# ---------------------------------------------------

def _execute_mcp_tool(tool_name: str, arguments: dict[str, Any]) -> tuple[Any, dict[str, Any]]:
    """
    Attempts to call `tool_name` via MCP client. If MCP server is unavailable,
    falls back gracefully to direct local import.
    Returns (result, audit_log_dict).
    """
    t0 = time.time()
    try:
        res = mcp_client.call_tool_sync(tool_name, arguments)
    except Exception as exc:
        logger.warning("[Research Agent] MCP call to '%s' failed (%s); attempting fallback.", tool_name, exc)
        # Direct fallback
        try:
            if tool_name == "tavily_search":
                from tools.tavily_search import tavily_search
                res = tavily_search.invoke(arguments) if hasattr(tavily_search, "invoke") else tavily_search(**arguments)
            elif tool_name == "serp_search":
                from tools.serp_search import serp_search
                res = serp_search.invoke(arguments) if hasattr(serp_search, "invoke") else serp_search(**arguments)
            else:
                res = {}
        except Exception as fallback_exc:
            logger.error("[Research Agent] Fallback failed for '%s': %s", tool_name, fallback_exc)
            res = {}

    latency_ms = round((time.time() - t0) * 1000, 2)
    audit = {
        "tool_name": tool_name,
        "input": arguments,
        "timestamp": datetime.now(tz=timezone.utc).isoformat(),
        "latency_ms": latency_ms,
    }
    return res, audit


# ---------------------------------------------------
# MAIN RESEARCH FUNCTION
# ---------------------------------------------------

def run_research(task: str) -> ResearchResult:
    """
    Decomposes research task into 2-3 query variants, calls search tools via MCP,
    merges + deduplicates results, and synthesizes into ResearchResult.
    """
    # 1. Multi-query decomposition
    try:
        decomp_res: QueryVariants = decomp_chain.invoke({"task": task})
        variants = [v.strip() for v in decomp_res.variants if v.strip()]
        if not variants:
            variants = [task]
    except Exception as exc:
        logger.warning("[Research Agent] Query decomposition failed (%s); using original task.", exc)
        variants = [task]

    # Limit to 3 variants max to control rate limits
    variants = variants[:3]
    logger.info("[Research Agent] Query variants for task '%s': %s", task, variants)

    # 2. Execute MCP calls for all variants
    all_tavily_raw: list[dict] = []
    all_google_raw: list[dict] = []
    audit_logs: list[dict] = []

    for var in variants:
        # Tavily call
        t_res, t_audit = _execute_mcp_tool("tavily_search", {"query": var, "topic": "general"})
        audit_logs.append(t_audit)
        if isinstance(t_res, str):
            try:
                t_res = json.loads(t_res)
            except Exception:
                t_res = {}
        if isinstance(t_res, dict):
            all_tavily_raw.append(t_res)

        # Google call
        g_res, g_audit = _execute_mcp_tool("serp_search", {"query": var})
        audit_logs.append(g_audit)
        if isinstance(g_res, str):
            try:
                g_res = json.loads(g_res)
            except Exception:
                g_res = {}
        if isinstance(g_res, dict):
            all_google_raw.append(g_res)

    # 3. Deduplicate and condense sources
    sources: list[Source] = []
    seen_urls: set[str] = set()

    condensed_tavily = []
    for t_data in all_tavily_raw:
        for r in t_data.get("results", [])[:4]:
            url = r.get("url", "")
            if url and url in seen_urls:
                continue
            if url:
                seen_urls.add(url)

            snippet = (r.get("content") or "")[:300]
            title = r.get("title", "")
            condensed_tavily.append({"title": title, "url": url, "snippet": snippet})
            sources.append(Source(title=title, url=url, content=snippet))

    condensed_google = []
    for g_data in all_google_raw:
        for r in g_data.get("organic_results", [])[:3]:
            url = r.get("link", "")
            if url and url in seen_urls:
                continue
            if url:
                seen_urls.add(url)

            snippet = (r.get("snippet") or "")[:200]
            title = r.get("title", "")
            condensed_google.append({"title": title, "link": url, "snippet": snippet})
            sources.append(Source(title=title, url=url, content=snippet))

    # 4. LLM Synthesis
    synthesis_chain = research_prompt | structured_synthesis_llm

    result: ResearchResult = synthesis_chain.invoke({
        "task": task,
        "tavily_results": str(condensed_tavily[:8]),
        "google_results": str(condensed_google[:6]),
    })

    # Attach deduplicated source list
    result.sources = sources
    return result