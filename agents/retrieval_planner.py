"""
agents/retrieval_planner.py
---------------------------
Agentic Retrieval Planner for Vazhikaatti_AI.
Decomposes user travel goals and constraints into goal-directed, multi-source retrieval plans.
Does NOT retrieve documents itself.
"""

from __future__ import annotations

import logging
import re
from typing import Any
from dotenv import load_dotenv

load_dotenv()

from config.model_provider import get_llm
from langchain_core.prompts import ChatPromptTemplate
from schemas.state import RetrievalPlan, RetrievalTask

logger = logging.getLogger("retrieval_planner")

llm = get_llm(model_name="llama-3.1-8b-instant", temperature=0)
structured_llm = llm.with_structured_output(RetrievalPlan)

planner_prompt = ChatPromptTemplate.from_messages([
    (
        "system",
        """You are an elite Agentic Retrieval Planner for Vazhikaatti_AI travel platform.

Your responsibility is to convert the user's travel goal and constraints into a structured RetrievalPlan.
You MUST NOT retrieve documents yourself.

Possible Retrieval Source Options:
- "semantic"   : Long-term destination knowledge & user travel preferences (vector/semantic memory)
- "episodic"   : Within-session context & past user interactions (episodic memory)
- "procedural" : Travel rules, booking procedures & policies (procedural memory)
- "vector"     : Dense similarity search in vector store
- "bm25"       : Keyword sparse search
- "hybrid"     : Hybrid vector + BM25 search
- "graph"      : Multi-hop graph relationships (attractions near X, city networks)
- "web"        : Real-time web search (sights, pricing, general info)
- "news"       : Current news, seasonal events, & closures
- "maps"       : Geographic locations, routes, distances & transit links
- "weather"    : Real-time weather forecasts & seasonal climate info

Rules:
1. Decompose the user query into 3 to 8 specific RetrievalTasks covering relevant categories:
   - destination_knowledge
   - weather_information
   - food_recommendations
   - anime_related_locations (or special interest)
   - hidden_local_attractions
   - transportation
   - user_relevant_memories
   - current_events_or_closures
2. Set preferred_sources and fallback_sources for each task.
3. Intelligently set flags: requires_graph, requires_memory, requires_live_data.
4. Set information_type, query, priority (1=highest, 3=lowest), required_freshness, and expected_evidence.
""",
    ),
    (
        "human",
        "User Query: {user_query}\nConstraints: {user_constraints}\nProfile: {user_profile}",
    ),
])

plan_chain = planner_prompt | structured_llm


def _build_deterministic_plan(
    user_query: str,
    user_constraints: dict[str, Any] | None = None,
    user_profile: dict[str, Any] | None = None,
) -> RetrievalPlan:
    """
    Constructs a detailed, multi-task deterministic RetrievalPlan for fallback or offline execution.
    """
    q_lower = user_query.lower()
    tasks: list[RetrievalTask] = []

    # 1. Destination knowledge
    tasks.append(
        RetrievalTask(
            task_id="task-01-destination",
            question=f"Overview, culture, and itinerary structure for {user_query}",
            query=f"Overview and itinerary guide for {user_query}",
            information_type="destination_knowledge",
            priority=1,
            required_freshness="static",
            preferred_sources=["semantic", "web"],
            fallback_sources=["vector", "bm25"],
            requires_graph=False,
            requires_memory=False,
            requires_live_data=False,
            expected_evidence="General travel overview, top highlights, and region context",
            max_results=5,
            status="pending",
        )
    )

    # 2. Weather information
    tasks.append(
        RetrievalTask(
            task_id="task-02-weather",
            question=f"Weather forecast and seasonal climate for {user_query}",
            query=f"Weather conditions and temperature for {user_query}",
            information_type="weather_information",
            priority=1,
            required_freshness="realtime",
            preferred_sources=["weather", "web"],
            fallback_sources=["web"],
            requires_graph=False,
            requires_memory=False,
            requires_live_data=True,
            expected_evidence="Temperature ranges, rainfall, and clothing recommendations",
            max_results=3,
            status="pending",
        )
    )

    # 3. Food recommendations
    if any(w in q_lower for w in ["food", "dining", "cuisine", "restaurant", "eat", "japan", "trip"]):
        tasks.append(
            RetrievalTask(
                task_id="task-03-food",
                question=f"Food recommendations and culinary highlights for {user_query}",
                query=f"Best food local cuisine and dining spots in {user_query}",
                information_type="food_recommendations",
                priority=2,
                required_freshness="recent",
                preferred_sources=["web", "graph"],
                fallback_sources=["semantic"],
                requires_graph=True,
                requires_memory=False,
                requires_live_data=True,
                expected_evidence="Local specialties, dining areas, and food recommendations",
                max_results=5,
                status="pending",
            )
        )

    # 4. Special interest (anime / pop culture / interest)
    if any(w in q_lower for w in ["anime", "manga", "otaku", "japan", "shopping", "culture"]):
        tasks.append(
            RetrievalTask(
                task_id="task-04-anime",
                question=f"Anime-related locations, shops, and pop culture spots for {user_query}",
                query=f"Anime attractions pop culture hubs Akihabara Ghibli in {user_query}",
                information_type="anime_related_locations",
                priority=2,
                required_freshness="recent",
                preferred_sources=["semantic", "web"],
                fallback_sources=["bm25"],
                requires_graph=False,
                requires_memory=False,
                requires_live_data=False,
                expected_evidence="Anime districts, themed cafes, and museum locations",
                max_results=5,
                status="pending",
            )
        )

    # 5. Hidden / local attractions
    if any(w in q_lower for w in ["hidden", "local", "unrushed", "offbeat", "secret", "japan", "trip"]):
        tasks.append(
            RetrievalTask(
                task_id="task-05-hidden-gems",
                question=f"Hidden gems and unhurried local attractions for {user_query}",
                query=f"Hidden places off the beaten path scenic spots in {user_query}",
                information_type="hidden_local_attractions",
                priority=2,
                required_freshness="recent",
                preferred_sources=["graph", "web"],
                fallback_sources=["semantic"],
                requires_graph=True,
                requires_memory=False,
                requires_live_data=False,
                expected_evidence="Quiet temples, non-touristy neighborhoods, and hidden spots",
                max_results=5,
                status="pending",
            )
        )

    # 6. Transportation
    tasks.append(
        RetrievalTask(
            task_id="task-06-transport",
            question=f"Transportation options, transit passes, and connectivity for {user_query}",
            query=f"Train metro transit passes travel options for {user_query}",
            information_type="transportation",
            priority=2,
            required_freshness="recent",
            preferred_sources=["maps", "web"],
            fallback_sources=["web"],
            requires_graph=False,
            requires_memory=False,
            requires_live_data=True,
            expected_evidence="JR Pass / IC cards, main transit lines, and travel times",
            max_results=5,
            status="pending",
        )
    )

    # 7. User memories
    tasks.append(
        RetrievalTask(
            task_id="task-07-memory",
            question=f"User's relevant past preferences and memories for {user_query}",
            query=f"User preferences travel style past feedback for {user_query}",
            information_type="user_relevant_memories",
            priority=3,
            required_freshness="any",
            preferred_sources=["episodic", "semantic"],
            fallback_sources=["procedural"],
            requires_graph=False,
            requires_memory=True,
            requires_live_data=False,
            expected_evidence="Saved user preferences and dietary/pacing limits",
            max_results=3,
            status="pending",
        )
    )

    # 8. Current events / closures
    tasks.append(
        RetrievalTask(
            task_id="task-08-events",
            question=f"Current events, seasonal festivals, or closures for {user_query}",
            query=f"Events festivals closures in {user_query}",
            information_type="current_events_or_closures",
            priority=3,
            required_freshness="realtime",
            preferred_sources=["news", "web"],
            fallback_sources=["web"],
            requires_graph=False,
            requires_memory=False,
            requires_live_data=True,
            expected_evidence="Autumn illuminations, holiday closures, and local festivals",
            max_results=3,
            status="pending",
        )
    )

    return RetrievalPlan(
        goal=user_query,
        sub_tasks=tasks,
        reasoning="Structured goal-directed multi-source retrieval plan",
    )


def create_retrieval_plan(
    user_query: str,
    user_constraints: dict[str, Any] | None = None,
    user_profile: dict[str, Any] | None = None,
) -> RetrievalPlan:
    """
    Converts user_query into a structured RetrievalPlan containing targeted RetrievalTasks.
    Validates output structure and falls back gracefully to a deterministic multi-task plan.
    """
    user_constraints = user_constraints or {}
    user_profile = user_profile or {}

    try:
        plan = plan_chain.invoke({
            "user_query": user_query,
            "user_constraints": str(user_constraints),
            "user_profile": str(user_profile),
        })
        if isinstance(plan, RetrievalPlan) and len(plan.sub_tasks) > 0:
            # Ensure post_init normalization on each task
            for t in plan.sub_tasks:
                if not t.query:
                    t.query = t.question
                if t.preferred_sources and not t.target_sources:
                    t.target_sources = list(t.preferred_sources)
            return plan
    except Exception as exc:
        logger.warning("[Retrieval Planner] LLM plan generation failed (%s); using deterministic plan.", exc)

    return _build_deterministic_plan(
        user_query=user_query,
        user_constraints=user_constraints,
        user_profile=user_profile,
    )

