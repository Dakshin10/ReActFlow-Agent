"""
schemas/state.py
----------------
Shared state type definitions for the Vazhikaatti_AI agent graph.
"""

from typing import TypedDict, Annotated, Literal

from langgraph.graph.message import add_messages


# ---------------------------------------------------------------------------
# Legacy agent state (used by react_agent.py / MemorySaver)
# ---------------------------------------------------------------------------

class AgentState(TypedDict):
    messages: Annotated[list, add_messages]


# ---------------------------------------------------------------------------
# Retrieval annotation — carried alongside research_results for
# citation / debugging / downstream weighting.
# ---------------------------------------------------------------------------

class RetrievalAnnotation(TypedDict):
    """
    Optional rich wrapper for a single retrieved fact.

    research_results in GraphState stores plain strings for backward
    compatibility. Future phases can migrate to List[RetrievalAnnotation]
    for richer provenance tracking.

    Fields:
        text:             The retrieved fact / finding text.
        retrieval_method: How this fact was retrieved.
                          "hybrid"        — BM25+dense+rerank pipeline
                          "graph"         — NetworkX multi-hop query
                          "memory_lane:X" — direct lane retrieval (X = lane name)
                          "dense"         — legacy dense-only fallback
        lane:             Memory lane the document came from
                          ("episodic" | "semantic" | "procedural" | "web").
        source_date:      Optional ISO-8601 date of the original source.
        retrieved_at:     ISO-8601 timestamp when the document was ingested.
    """
    text: str
    retrieval_method: Literal["hybrid", "graph", "memory_lane", "dense"]
    lane: str
    source_date: str
    retrieved_at: str