from langgraph.graph import StateGraph, END
from langgraph.constants import Send
from typing import TypedDict, Annotated
import operator

from agents.planner_agent import planner_agent
from agents.research_agent import run_research
from agents.summarizer_agent import summarizer_agent
from agents.supervisor_agent import supervisor_agent
from agents.itinerary_agent import itinerary_agent
from agents.profile_agent import profile_agent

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
    # Use operator.add reducer to aggregate lists from parallel branches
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

    return {
        "tasks": tasks,
        "retry_count": 0,
        "agent_logs": [
            f"🧠 Planner created {len(tasks)} research tasks."
        ]
    }

# ---------------------------------------------------
# MEMORY NODE
# ---------------------------------------------------

def memory_node(state):
    memories = retrieve_memory(
        state["user_query"]
    )

    formatted_memories = []
    for memory in memories:
        formatted_memories.append(
            memory.page_content
        )

    return {
        "retrieved_memories": formatted_memories,
        "agent_logs": [
            "🧠 Memory Agent retrieved relevant memories."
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
# PARALLEL RESEARCH ROUTER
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
    result = run_research(
        state["task"]
    )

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
# MERGE NODE
# ---------------------------------------------------

def merge_node(state):
    # Since research_results and sources have operator.add reducers,
    # they are already combined in the state. We do NOT return them
    # here to avoid duplicate appending.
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
            # Force complete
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
        return "itinerary"
    return "profile"

# ---------------------------------------------------
# ITINERARY NODE
# ---------------------------------------------------

def itinerary_node(state):
    itinerary = itinerary_agent.invoke({
        "user_query": state["user_query"],
        "research_data": state["research_results"]
    })

    return {
        "itinerary": itinerary.content,
        "agent_logs": [
            "📅 Itinerary Agent generated travel schedule."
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

graph.add_node("planner", planner_node)
graph.add_node("memory", memory_node)
graph.add_node("profile", profile_node)
graph.add_node("research", research_node)
graph.add_node("merge", merge_node)
graph.add_node("supervisor", supervisor_node)
graph.add_node("itinerary", itinerary_node)
graph.add_node("summarizer", summarizer_node)

# ---------------------------------------------------
# ENTRY
# ---------------------------------------------------

graph.set_entry_point("planner")

# ---------------------------------------------------
# EDGES
# ---------------------------------------------------

graph.add_edge("planner", "memory")
graph.add_edge("memory", "profile")

# PARALLEL RESEARCH
graph.add_conditional_edges(
    "profile",
    parallel_research_router,
    ["research"]
)

# RESEARCH → MERGE
graph.add_edge("research", "merge")

# MERGE → SUPERVISOR
graph.add_edge("merge", "supervisor")

# SUPERVISOR ROUTING
graph.add_conditional_edges(
    "supervisor",
    supervisor_router
)

# ITINERARY → SUMMARIZER
graph.add_edge("itinerary", "summarizer")

# END
graph.add_edge("summarizer", END)

# COMPILE
workflow = graph.compile()