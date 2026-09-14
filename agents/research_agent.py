"""
agents/research_agent.py
------------------------
Research Agent with MCP client integration, multi-query decomposition,
and confidence tagging for safety-critical facts.
"""

from __future__ import annotations

import json
import logging
import time
from datetime import datetime, timezone
from typing import Any

from dotenv import load_dotenv
load_dotenv()

from config.model_provider import get_llm
from langchain_core.prompts import ChatPromptTemplate
from pydantic import BaseModel, Field

from schemas.research_schema import ResearchResult, Source, FindingConfidence
from config.hitl_config import CONFIDENCE_THRESHOLD, CRITICAL_CATEGORIES
from mcp_server.client import mcp_client

logger = logging.getLogger("research_agent")

# ---------------------------------------------------
# LLM CONFIG
# ---------------------------------------------------

decomp_llm = get_llm(model_name="llama3-8b-8192", temperature=0.2)

synthesis_llm = get_llm(model_name="llama3-8b-8192", temperature=0)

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
# SYNTHESIS PROMPT & CONFIDENCE CALCULATION
# ---------------------------------------------------

structured_synthesis_llm = synthesis_llm.with_structured_output(ResearchResult)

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

For EACH finding, provide a confidence_score item:
- finding: exact finding text
- category: classify into 'visa', 'medical', 'border', 'budget_critical', or 'general'
- source_count: how many distinct sources support this exact finding (1, 2, 3+)
- has_contradictions: set to true if sources contradict or disagree on this fact, else false

Categories:
- 'visa': visa requirements, entry permits, passport rules
- 'medical': vaccinations, altitude sickness, health warnings, insurance
- 'border': land border status, checkpoint closures, transit permits
- 'budget_critical': price spikes, major budget figures (>30% variance or high impact)
- 'general': general sights, food, weather, history, tips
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


def compute_finding_confidence(fc: FindingConfidence, sources: list[Source] | None = None) -> FindingConfidence:
    """
    Computes confidence score and human review flag based on multi-signal calculation:
      - Source Authority: evaluated across supporting sources when provided
      - Agreement: penalized if contradictions exist (0.4 vs 1.0)
      - Source Count: 1 source (0.5), 2 sources (0.75), 3+ sources (0.9)
      - Composite formula via services.source_authority.calculate_composite_confidence
      - requires_human_review: True if category != 'general' AND confidence < CONFIDENCE_THRESHOLD
    """
    from services.source_authority import evaluate_source_authority, calculate_composite_confidence, AUTHORITY_SCORES

    if sources is not None and len(sources) > 0:
        agreement_score = 0.4 if fc.has_contradictions else 1.0
        auth_scores = [
            evaluate_source_authority(s.url)["score"] if getattr(s, "url", "") else AUTHORITY_SCORES.get(getattr(s, "authority", SourceAuthority.UNKNOWN), 0.5)
            for s in sources
        ]
        avg_authority = sum(auth_scores) / max(len(auth_scores), 1)

        count_score = 0.9 if fc.source_count >= 3 else 0.75 if fc.source_count == 2 else 0.5

        confidence = calculate_composite_confidence(
            authority_score=avg_authority,
            relevance_score=1.0,
            freshness_score=1.0,
            agreement_score=agreement_score,
            completeness_score=count_score,
        )
    else:
        if fc.has_contradictions:
            confidence = 0.4
        elif fc.source_count >= 3:
            confidence = 0.9
        elif fc.source_count == 2:
            confidence = 0.75
        else:
            confidence = 0.5

    requires_review = (fc.category in CRITICAL_CATEGORIES or fc.category != "general") and (confidence < CONFIDENCE_THRESHOLD)

    fc.confidence = confidence
    fc.requires_human_review = requires_review
    return fc


# ---------------------------------------------------
# HELPER: CALL TOOL VIA MCP OR FALLBACK
# ---------------------------------------------------

def _execute_mcp_tool(tool_name: str, arguments: dict[str, Any]) -> tuple[Any, dict[str, Any]]:
    t0 = time.time()
    try:
        res = mcp_client.call_tool_sync(tool_name, arguments)
    except Exception as exc:
        logger.warning("[Research Agent] MCP call to '%s' failed (%s); attempting fallback.", tool_name, exc)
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


import asyncio

# ---------------------------------------------------
# MAIN RESEARCH FUNCTIONS (ASYNC & SYNC)
# ---------------------------------------------------

async def run_research_async(task: str | ResearchTask) -> ResearchResult:
    """
    Decomposes research task into query variants asynchronously, calls search tools via MCP/provider interface,
    merges + deduplicates normalized results, and synthesizes into ResearchResult with confidence tags.
    """
    from services.search_provider import deduplicate_search_results
    from schemas.research_schema import ResearchTask, SearchResult

    if isinstance(task, ResearchTask):
        task_str = task.task_name or task.objective or "Research Task"
        predefined_queries = task.search_queries
    else:
        task_str = str(task)
        predefined_queries = []

    # 1. Multi-query decomposition
    variants: list[str] = []
    if predefined_queries:
        variants = [q.strip() for q in predefined_queries if q.strip()]

    if not variants:
        try:
            decomp_res: QueryVariants = await asyncio.to_thread(decomp_chain.invoke, {"task": task_str})
            variants = [v.strip() for v in decomp_res.variants if v.strip()]
            if not variants:
                variants = [task_str]
        except Exception as exc:
            logger.warning("[Research Agent] Query decomposition failed (%s); using original task.", exc)
            variants = [task_str]

    variants = variants[:3]
    logger.info("[Research Agent] Query variants for task '%s': %s", task_str, variants)

    # 2. Execute MCP calls via transport boundary
    all_tavily_raw: list[dict] = []
    all_google_raw: list[dict] = []

    for var in variants:
        t_res, _ = await asyncio.to_thread(_execute_mcp_tool, "tavily_search", {"query": var, "topic": "general"})
        if isinstance(t_res, str):
            try: t_res = json.loads(t_res)
            except Exception: t_res = {}
        if isinstance(t_res, dict): all_tavily_raw.append(t_res)

        g_res, _ = await asyncio.to_thread(_execute_mcp_tool, "serp_search", {"query": var})
        if isinstance(g_res, str):
            try: g_res = json.loads(g_res)
            except Exception: g_res = {}
        if isinstance(g_res, dict): all_google_raw.append(g_res)

    # 3. Deduplicate and normalize search results via Result Normalization Pipeline
    from services.result_normalizer import normalize_raw_result, normalize_and_deduplicate_results

    all_raw_items: list[dict] = []
    for t_data in all_tavily_raw:
        raw_items = t_data.get("results", [])
        if isinstance(raw_items, list):
            for item in raw_items[:4]:
                if isinstance(item, dict):
                    all_raw_items.append(item)

    for g_data in all_google_raw:
        organic_items = g_data.get("organic_results", [])
        if isinstance(organic_items, list):
            for item in organic_items[:3]:
                if isinstance(item, dict):
                    all_raw_items.append(item)

    unique_search_results = normalize_and_deduplicate_results(all_raw_items)
    sources: list[Source] = [sr.source for sr in unique_search_results if sr.source]

    condensed_tavily = [
        {"title": sr.source.title, "url": sr.source.url, "snippet": sr.snippet}
        for sr in unique_search_results if "serpapi" not in sr.source.url.lower()
    ]
    condensed_google = [
        {"title": sr.source.title, "url": sr.source.url, "snippet": sr.snippet}
        for sr in unique_search_results if "serpapi" in sr.source.url.lower() or sr not in unique_search_results[:len(condensed_tavily)]
    ]

    # 4. LLM Synthesis with robust fallback
    try:
        synthesis_chain = research_prompt | structured_synthesis_llm
        result: ResearchResult = await asyncio.to_thread(
            synthesis_chain.invoke,
            {
                "task": task_str,
                "tavily_results": str(condensed_tavily[:8]),
                "google_results": str(condensed_google[:6]),
            }
        )
    except Exception as exc:
        logger.warning("[Research Agent] LLM Synthesis failed (%s); building fallback findings.", exc)
        fallback_findings = [f"Summary for {task_str}: {sr.snippet[:150]}" for sr in unique_search_results[:4]]
        if not fallback_findings:
            fallback_findings = [f"Direct research output for task: {task_str}"]
        result = ResearchResult(findings=fallback_findings, sources=sources)

    result.sources = sources

    processed_scores: list[FindingConfidence] = []
    for fc in result.confidence_scores:
        fc = compute_finding_confidence(fc, sources)
        processed_scores.append(fc)
    result.confidence_scores = processed_scores

    # 5. Evidence Extraction Engine Execution
    from services.evidence_extractor import extract_evidence_claims
    extracted_claims = extract_evidence_claims(
        search_results=unique_search_results,
        provenance=task_str,
    )
    logger.info("[Research Agent] Extracted %d evidence claims with anti-hallucination checks.", len(extracted_claims))

    # 6. Cross-Source Claim Verification
    from services.claim_verifier import verify_claims
    verified_claims = verify_claims(claims=extracted_claims)
    logger.info("[Research Agent] Verified %d claims across independent sources.", len(verified_claims))

    # 6. Entity Resolution & Linking
    from services.entity_resolution import resolve_and_deduplicate_entities
    from schemas.research_schema import Entity

    candidate_entities: list[Entity] = []
    for sr in unique_search_results:
        if sr.source and sr.source.title:
            cand = Entity(
                name=sr.source.title,
                canonical_name=sr.source.title,
                official_url=sr.source.url,
                address=sr.source.publisher_domain,
            )
            candidate_entities.append(cand)

    if candidate_entities:
        resolved_entities = resolve_and_deduplicate_entities(candidate_entities)
        # Link entity IDs back to findings
        entity_id_list = [e.entity_id for e in resolved_entities]
        for fc in result.confidence_scores:
            if hasattr(fc, "entity_ids"):
                fc.entity_ids = entity_id_list

    return result


def run_research(task: str | ResearchTask) -> ResearchResult:
    """Synchronous wrapper for run_research_async maintaining full backward compatibility."""
    try:
        loop = asyncio.get_event_loop()
    except RuntimeError:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)

    if loop.is_running():
        import nest_asyncio
        nest_asyncio.apply()
        return loop.run_until_complete(run_research_async(task))
    else:
        return loop.run_until_complete(run_research_async(task))