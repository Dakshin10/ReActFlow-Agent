from langgraph.graph import StateGraph, END
from langgraph.constants import Send
from typing import TypedDict, Annotated
import operator
import re

from agents.planner_agent import planner_agent
from agents.orchestrator_agent import orchestrator_agent
from agents.research_agent import run_research
from agents.summarizer_agent import summarizer_agent
from agents.supervisor_agent import supervisor_agent
from agents.itinerary_agent import itinerary_agent
from agents.profile_agent import profile_agent
from agents.critic_agent import critic_agent

from memory.rag_memory import (
    save_memory,
    retrieve_memory
)

from memory.profile_memory import (
    load_profile,
    save_profile
)

# ---------------------------------------------------
# STATE DEFINITIONS
# ---------------------------------------------------

class GraphState(TypedDict):
    user_query: str
    tasks: list
    # operator.add reducers — safe parallel merge across Send() branches
    research_results: Annotated[list, operator.add]
    sources: Annotated[list, operator.add]
    retrieved_memories: list
    supervisor_feedback: str
    retry_count: int
    decision: str
    itinerary: str
    user_profile: dict
    agent_logs: Annotated[list, operator.add]
    final_response: str

    # --- New fields (Phase 1 upgrade) ---
    # Plain scalars — NOT parallel-write targets, so no Annotated needed.
    complexity: str                 # "simple" | "standard" | "complex"
    skip_agents: list               # agents to skip (set by orchestrator)
    extra_research_passes: int      # remaining extra passes for COMPLEX queries
    replan_context: str             # injected finding text when replanning
    replan_used: bool               # caps replanning at 1 per run
    critic_feedback: list           # missing_elements from CriticDecision
    critic_revision_used: bool      # caps critic revision at 1 per run


class ResearchState(TypedDict):
    task: str

# ---------------------------------------------------
# PLANNER NODE
# ---------------------------------------------------

def planner_node(state):
    result = planner_agent.invoke({
        "user_query": state["user_query"]
    })

    # Cap tasks at 3 to prevent parallel TPM saturation on Groq free tier
    tasks = result.tasks[:3]

    # Inject replan context into the query if replanning is active
    replan_ctx = state.get("replan_context", "")
    log_note = "🧠 Planner created {n} research tasks.".format(n=len(tasks))
    if replan_ctx:
        log_note += f" (RE-PLAN triggered: {replan_ctx[:80]}…)"

    return {
        "tasks": tasks,
        "retry_count": 0,
        "agent_logs": [log_note],
    }

# ---------------------------------------------------
# ORCHESTRATOR NODE
# ---------------------------------------------------

def orchestrator_node(state):
    """
    Classifies query complexity and decides which agents to skip and how many
    extra research passes are needed. Runs immediately after the Planner node.
    """
    decision = orchestrator_agent.invoke({
        "user_query": state["user_query"]
    })

    return {
        "complexity": decision.complexity,
        "skip_agents": decision.skip_agents,
        "extra_research_passes": decision.extra_research_passes,
        # Reset loop guards on every fresh orchestration
        "replan_used": state.get("replan_used", False),
        "critic_revision_used": state.get("critic_revision_used", False),
        "critic_feedback": state.get("critic_feedback", []),
        "agent_logs": [
            f"🎯 Orchestrator classified query as [{decision.complexity.upper()}]. "
            f"Skip: {decision.skip_agents or 'none'}. "
            f"Extra passes: {decision.extra_research_passes}. "
            f"Reason: {decision.reasoning}"
        ],
    }

# ---------------------------------------------------
# ORCHESTRATOR ROUTER
# ---------------------------------------------------

def orchestrator_router(state):
    """
    Routes after orchestrator based on complexity:
      SIMPLE   → memory (then simple_research, bypasses profile + parallel fan-out)
      STANDARD → memory (then full pipeline)
      COMPLEX  → memory (then full pipeline, extra passes tracked in state)
    """
    complexity = state.get("complexity", "standard")
    if complexity == "simple":
        return "memory_simple"
    # Both standard and complex follow the same initial path
    return "memory"

# ---------------------------------------------------
# MEMORY NODE (shared by STANDARD + COMPLEX)
# ---------------------------------------------------

def memory_node(state):
    memories = retrieve_memory(state["user_query"])

    formatted_memories = []
    for memory in memories:
        formatted_memories.append(memory.page_content)

    return {
        "retrieved_memories": formatted_memories,
        "agent_logs": [
            "🧠 Memory Agent retrieved relevant memories."
        ]
    }

# ---------------------------------------------------
# MEMORY NODE — SIMPLE path variant
# (identical logic, separate node so routing is unambiguous)
# ---------------------------------------------------

def memory_simple_node(state):
    memories = retrieve_memory(state["user_query"])

    formatted_memories = []
    for memory in memories:
        formatted_memories.append(memory.page_content)

    return {
        "retrieved_memories": formatted_memories,
        "agent_logs": [
            "🧠 Memory Agent (SIMPLE) retrieved relevant memories."
        ]
    }

# ---------------------------------------------------
# PROFILE NODE
# ---------------------------------------------------

def profile_node(state):
    # Load existing profile
    existing_profile = load_profile()

    # Extract profile data
    extracted_profile = profile_agent.invoke({
        "user_query": state["user_query"]
    })

    # Update profile fields
    if extracted_profile.budget_style:
        existing_profile.budget_style = extracted_profile.budget_style

    if extracted_profile.preferred_transport:
        existing_profile.preferred_transport = extracted_profile.preferred_transport

    if extracted_profile.climate_preference:
        existing_profile.climate_preference = extracted_profile.climate_preference

    if extracted_profile.travel_style:
        existing_profile.travel_style = extracted_profile.travel_style

    # Food preferences
    for food in extracted_profile.food_preferences:
        if food not in existing_profile.food_preferences:
            existing_profile.food_preferences.append(food)

    # Destinations
    for destination in extracted_profile.favorite_destinations:
        if destination not in existing_profile.favorite_destinations:
            existing_profile.favorite_destinations.append(destination)

    # Save profile
    save_profile(existing_profile)

    return {
        "user_profile": existing_profile.dict(),
        "agent_logs": [
            "👤 Profile Agent updated user preferences."
        ]
    }

# ---------------------------------------------------
# PARALLEL RESEARCH ROUTER (STANDARD + COMPLEX)
# ---------------------------------------------------

def parallel_research_router(state):
    return [
        Send(
            "research",
            {
                "task": task
            }
        )
        for task in state["tasks"]
    ]

# ---------------------------------------------------
# RESEARCH NODE (takes ResearchState subclass)
# ---------------------------------------------------

def research_node(state: ResearchState):
    result = run_research(state["task"])

    findings = result.findings
    sources = []

    for source in result.sources:
        sources.append({
            "title": source.title,
            "url": source.url
        })

    return {
        "research_results": findings,
        "sources": sources,
        "agent_logs": [
            f"🌐 Research Agent completed task: {state['task']}"
        ]
    }

# ---------------------------------------------------
# SIMPLE RESEARCH NODE (single call, no Send() fan-out)
# ---------------------------------------------------

def simple_research_node(state):
    """
    For SIMPLE queries: runs a single research call on tasks[0].
    Bypasses the parallel Send() dispatcher to avoid unnecessary overhead.
    The operator.add reducer on research_results still works correctly
    since this is a single sequential write.
    """
    tasks = state.get("tasks", [])
    task = tasks[0] if tasks else state["user_query"]

    result = run_research(task)

    sources = []
    for source in result.sources:
        sources.append({
            "title": source.title,
            "url": source.url
        })

    return {
        "research_results": result.findings,
        "sources": sources,
        "agent_logs": [
            f"🌐 Research Agent (SIMPLE) completed task: {task}"
        ]
    }

# ---------------------------------------------------
# MERGE NODE
# ---------------------------------------------------

def merge_node(state):
    # research_results and sources have operator.add reducers —
    # already combined in state. Do NOT return them here to avoid
    # duplicate appending.
    return {
        "agent_logs": [
            "🔄 Merge Agent combined all research outputs."
        ]
    }

# ---------------------------------------------------
# SUPERVISOR NODE
# ---------------------------------------------------

def supervisor_node(state):
    decision = supervisor_agent.invoke({
        "user_query": state["user_query"],
        "research_results": state["research_results"]
    })

    current_retry = state.get("retry_count", 0)
    actual_decision = decision.decision
    new_retry_count = current_retry

    if actual_decision == "retry":
        if current_retry >= 2:
            # Force complete after max retries
            actual_decision = "approve"
        else:
            new_retry_count = current_retry + 1

    return {
        "supervisor_feedback": decision.feedback,
        "decision": actual_decision,
        "retry_count": new_retry_count,
        "agent_logs": [
            f"🧭 Supervisor Decision: {actual_decision} (Retry Count: {new_retry_count})"
        ]
    }

# ---------------------------------------------------
# SUPERVISOR ROUTER
# ---------------------------------------------------

def supervisor_router(state):
    decision = state["decision"]
    if decision == "approve":
        return "replan_check"
    return "profile"

# ---------------------------------------------------
# REPLAN CHECK NODE
# ---------------------------------------------------

# Scope-changing keywords that warrant a replan check
_REPLAN_KEYWORDS = frozenset([
    "closed", "closure", "strike", "strikes", "cancelled", "cancellation",
    "unavailable", "surge", "price spike", "spike", "sold out",
])

# Pattern to detect large price figures (e.g. "$2500", "₹50000", "2500 USD")
_PRICE_PATTERN = re.compile(
    r"(?:USD|EUR|GBP|INR|JPY|AUD|\$|€|£|₹|¥)?\s*(\d[\d,]*)\s*(?:USD|EUR|GBP|INR|JPY|AUD)?",
    re.IGNORECASE,
)


def _keyword_hit(logs: list[str]) -> str:
    """
    Scans agent_logs for scope-changing keywords.
    Returns the first matching log entry, or empty string if none found.
    """
    logs_text = " ".join(logs).lower()
    for kw in _REPLAN_KEYWORDS:
        if kw in logs_text:
            # Return the full log entry that contains the keyword
            for entry in logs:
                if kw in entry.lower():
                    return entry
    return ""


def _price_spike_hit(logs: list[str], threshold_pct: float = 0.30) -> str:
    """
    Simple numeric check: if "price" appears alongside a number and we can
    detect a >30% variance from a rough baseline, flag it.
    This is a heuristic; the model call in replan_check_node handles confirmation.
    Returns flagged log entry or empty string.
    """
    baseline = None
    flagged = ""
    for entry in logs:
        if "price" in entry.lower() or "cost" in entry.lower() or "budget" in entry.lower():
            numbers = [
                int(m.replace(",", ""))
                for m in _PRICE_PATTERN.findall(entry)
                if m.replace(",", "").isdigit()
            ]
            if numbers:
                if baseline is None:
                    baseline = numbers[0]
                else:
                    for n in numbers:
                        if abs(n - baseline) / max(baseline, 1) > threshold_pct:
                            flagged = entry
                            break
    return flagged


def replan_check_node(state):
    """
    After Supervisor approval:
    1. Keyword-scan agent_logs for scope-changing signals.
    2. Numeric check for price spikes > 30%.
    3. If triggered AND replan not yet used → set replan_context + replan_used = True.
    4. Handle COMPLEX extra_research_passes counter (decrements and re-routes to research).
    5. Otherwise proceed to itinerary.

    Routing is done by the replan_router conditional edge.
    """
    logs = state.get("agent_logs", [])
    replan_used = state.get("replan_used", False)
    extra_passes = state.get("extra_research_passes", 0)

    # --- Check for COMPLEX extra research passes first ---
    if extra_passes > 0:
        return {
            "extra_research_passes": extra_passes - 1,
            "agent_logs": [
                f"🔁 Replan Check: COMPLEX query — triggering extra research pass "
                f"({extra_passes} remaining → {extra_passes - 1})."
            ],
        }

    # --- Keyword + numeric check ---
    flagged_entry = _keyword_hit(logs) or _price_spike_hit(logs)

    if flagged_entry and not replan_used:
        return {
            "replan_context": flagged_entry,
            "replan_used": True,
            "agent_logs": [
                f"🔄 Replan Check: scope-changing signal detected — triggering replan. "
                f"Flagged: '{flagged_entry[:100]}'"
            ],
        }

    if flagged_entry and replan_used:
        return {
            "agent_logs": [
                "⚠️  Replan Check: signal detected but replan cap already used — proceeding to itinerary."
            ]
        }

    return {
        "agent_logs": [
            "✅ Replan Check: no scope-changing signals found — proceeding to itinerary."
        ]
    }


def replan_router(state):
    """
    Routes after replan_check_node:
    - If extra_research_passes was just decremented (we came back from COMPLEX path): research fan-out
    - If replan_context just set (replan triggered): planner
    - Otherwise: itinerary
    """
    # Extra pass case: extra_research_passes was decremented, meaning we need another research round.
    # We detect this by checking if the last log entry mentions "extra research pass".
    logs = state.get("agent_logs", [])
    last_log = logs[-1] if logs else ""
    if "extra research pass" in last_log.lower():
        return "profile"   # re-runs profile → research → merge → supervisor loop

    # Replan case
    if state.get("replan_context") and state.get("replan_used"):
        # Only route to planner on the turn it was just set
        # (replan_context is set and replan_used just flipped to True)
        if "triggering replan" in last_log.lower():
            return "planner"

    return "itinerary"

# ---------------------------------------------------
# ITINERARY NODE
# ---------------------------------------------------

def itinerary_node(state):
    # Collect any critic feedback from a previous revision round
    critic_feedback = state.get("critic_feedback", [])
    critic_context = ""
    if critic_feedback:
        critic_context = (
            "\n\nIMPORTANT — Previous critic review flagged the following missing elements "
            "that MUST be addressed in this revision:\n"
            + "\n".join(f"- {item}" for item in critic_feedback)
        )

    itinerary = itinerary_agent.invoke({
        "user_query": state["user_query"] + critic_context,
        "research_data": state["research_results"]
    })

    log_note = "📅 Itinerary Agent generated travel schedule."
    if critic_context:
        log_note += " (incorporating critic feedback)"

    return {
        "itinerary": itinerary.content,
        "agent_logs": [log_note]
    }

# ---------------------------------------------------
# CRITIC NODE
# ---------------------------------------------------

def critic_node(state):
    """
    Compares the generated itinerary against state["user_profile"] and
    state["research_results"]. Uses llama-3.3-70b-versatile for nuanced evaluation.
    Hard cap: 1 revision per run (critic_revision_used flag).
    """
    decision = critic_agent.invoke({
        "user_query": state["user_query"],
        "user_profile": state.get("user_profile", {}),
        "research_results": state.get("research_results", []),
        "itinerary": state.get("itinerary", ""),
    })

    return {
        "critic_feedback": decision.missing_elements,
        "agent_logs": [
            f"🔍 Critic verdict: [{decision.verdict.upper()}]. "
            f"Satisfies profile: {decision.satisfies_profile}. "
            f"Missing: {decision.missing_elements or 'none'}"
        ],
        # Temporarily store the raw verdict in a helper key via agent_logs
        # (verdict routing is handled purely in critic_router via decision object)
        # We store verdict in feedback list position 0 as a sentinel if needed.
        # Actually we embed verdict info in the log and route based on state flags.
        "decision": state.get("decision", "approve"),  # preserve supervisor decision
    }


def _last_critic_verdict(state) -> str:
    """
    Extracts the critic verdict from the last agent_log entry containing
    'Critic verdict:'.
    """
    for entry in reversed(state.get("agent_logs", [])):
        if "Critic verdict:" in entry:
            if "[REVISE]" in entry:
                return "revise"
            if "[PASS]" in entry:
                return "pass"
    return "pass"


def critic_router(state):
    """
    Routes after critic_node:
    - 'pass' OR critic_revision_used == True → summarizer
    - 'revise' AND critic_revision_used == False → itinerary (for revision)
    """
    verdict = _last_critic_verdict(state)
    revision_used = state.get("critic_revision_used", False)

    if verdict == "revise" and not revision_used:
        return "itinerary_revise"
    return "summarizer"

# ---------------------------------------------------
# ITINERARY REVISION TRANSIT NODE
# Sets critic_revision_used = True then routes to itinerary
# (LangGraph conditional edges go to nodes, not back to same node cleanly,
#  so we use a tiny passthrough to flip the flag before re-entering itinerary)
# ---------------------------------------------------

def itinerary_revision_node(state):
    """Marks critic revision as used, then flows into itinerary_node."""
    return {
        "critic_revision_used": True,
        "agent_logs": [
            "♻️  Critic requested revision — re-running Itinerary Agent with feedback."
        ]
    }

# ---------------------------------------------------
# SUMMARIZER NODE
# ---------------------------------------------------

def summarizer_node(state):
    response = summarizer_agent.invoke({
        "user_query": state["user_query"],
        "research_data": state["research_results"],
        "sources": state["sources"],
        "memories": state["retrieved_memories"],
        "itinerary": state["itinerary"]
    })

    # Save to memory
    save_memory(
        f"""
User Query:
{state["user_query"]}

Final Response:
{response.content}
"""
    )

    return {
        "final_response": response.content,
        "agent_logs": [
            "📝 Summarizer Agent generated final report."
        ]
    }

# ---------------------------------------------------
# GRAPH
# ---------------------------------------------------

graph = StateGraph(GraphState)

# ---------------------------------------------------
# NODES
# ---------------------------------------------------

graph.add_node("planner",              planner_node)
graph.add_node("orchestrator",         orchestrator_node)
graph.add_node("memory",               memory_node)
graph.add_node("memory_simple",        memory_simple_node)
graph.add_node("profile",              profile_node)
graph.add_node("research",             research_node)
graph.add_node("simple_research",      simple_research_node)
graph.add_node("merge",                merge_node)
graph.add_node("supervisor",           supervisor_node)
graph.add_node("replan_check",         replan_check_node)
graph.add_node("itinerary",            itinerary_node)
graph.add_node("itinerary_revise",     itinerary_revision_node)
graph.add_node("critic",               critic_node)
graph.add_node("summarizer",           summarizer_node)

# ---------------------------------------------------
# ENTRY POINT
# ---------------------------------------------------

graph.set_entry_point("planner")

# ---------------------------------------------------
# EDGES
# ---------------------------------------------------

# Planner → Orchestrator
graph.add_edge("planner", "orchestrator")

# Orchestrator → complexity-based routing
graph.add_conditional_edges(
    "orchestrator",
    orchestrator_router,
    {
        "memory":        "memory",         # STANDARD + COMPLEX
        "memory_simple": "memory_simple",  # SIMPLE
    }
)

# ---- STANDARD + COMPLEX path ----

# Memory → Profile
graph.add_edge("memory", "profile")

# Profile → parallel research fan-out
graph.add_conditional_edges(
    "profile",
    parallel_research_router,
    ["research"]
)

# Research → Merge
graph.add_edge("research", "merge")

# Merge → Supervisor
graph.add_edge("merge", "supervisor")

# Supervisor → Replan Check (on approve) or Profile (on retry)
graph.add_conditional_edges(
    "supervisor",
    supervisor_router,
    {
        "replan_check": "replan_check",
        "profile":      "profile",
    }
)

# Replan Check → planner (replan) | profile (extra pass) | itinerary (proceed)
graph.add_conditional_edges(
    "replan_check",
    replan_router,
    {
        "planner":   "planner",
        "profile":   "profile",
        "itinerary": "itinerary",
    }
)

# ---- SIMPLE path ----

# Memory Simple → Simple Research (single call, no fan-out)
graph.add_edge("memory_simple", "simple_research")

# Simple Research → Supervisor (still quality-gates even for simple queries)
graph.add_edge("simple_research", "supervisor")

# ---- Shared downstream path ----

# Itinerary → Critic
graph.add_edge("itinerary", "critic")

# Critic → Summarizer (pass/cap) or Itinerary Revision (revise)
graph.add_conditional_edges(
    "critic",
    critic_router,
    {
        "summarizer":      "summarizer",
        "itinerary_revise": "itinerary_revise",
    }
)

# Itinerary Revision → Itinerary (re-run with critic feedback)
graph.add_edge("itinerary_revise", "itinerary")

# Summarizer → END
graph.add_edge("summarizer", END)

# COMPILE
workflow = graph.compile()