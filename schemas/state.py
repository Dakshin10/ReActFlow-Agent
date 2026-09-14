"""
schemas/state.py
----------------
Shared state type definitions and Agentic RAG models for Vazhikaatti_AI.
"""

from __future__ import annotations

import operator
from typing import Annotated, Any, Literal, Optional, TypedDict
from pydantic import BaseModel, Field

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
    Rich wrapper for a single retrieved fact with provenance tracking.
    """
    text: str
    retrieval_method: Literal["hybrid", "graph", "memory_lane", "dense"]
    lane: str
    source_date: str
    retrieved_at: str


# ---------------------------------------------------------------------------
# Agentic RAG Structured Models
# ---------------------------------------------------------------------------

class RetrievalTask(BaseModel):
    task_id: str
    question: str
    query: str = ""
    information_type: str = "general"
    priority: int = 1
    required_freshness: str = "any"
    preferred_sources: list[str] = Field(default_factory=list)
    fallback_sources: list[str] = Field(default_factory=list)
    requires_graph: bool = False
    requires_memory: bool = False
    requires_live_data: bool = False
    expected_evidence: str = ""
    max_results: int = 5
    status: str = "pending"
    target_sources: list[str] = Field(default_factory=lambda: ["semantic", "web"])

    def model_post_init(self, __context: Any) -> None:
        if not self.query:
            self.query = self.question
        if self.preferred_sources and (not self.target_sources or self.target_sources == ["semantic", "web"]):
            self.target_sources = list(self.preferred_sources)
        elif self.target_sources and not self.preferred_sources:
            self.preferred_sources = list(self.target_sources)


class RetrievalPlan(BaseModel):
    goal: str
    sub_tasks: list[RetrievalTask] = Field(default_factory=list)
    reasoning: str = ""


class SourceProvenance(BaseModel):
    source_id: str
    title: str
    url: str
    authority: str = "UNVERIFIED"  # OFFICIAL | HIGH | MEDIUM | UNVERIFIED
    retrieved_at: str
    source_date: Optional[str] = None
    lane: str = "web"


class EvidenceItem(BaseModel):
    evidence_id: str
    content: str
    provenance: SourceProvenance
    confidence: float = 1.0
    freshness_score: float = 1.0


class ClaimItem(BaseModel):
    claim_id: str
    claim_text: str
    entity: str = ""
    category: str = "general"
    source_url: str = ""
    confidence: float = 1.0
    verification_status: str = "UNVERIFIED"  # AGREEMENT | CONTRADICTION | UNVERIFIED


class EvaluationResult(BaseModel):
    faithfulness_score: float = 1.0
    relevance_score: float = 1.0
    completeness_score: float = 1.0
    freshness_score: float = 1.0
    passed: bool = True
    feedback: str = ""


# ---------------------------------------------------------------------------
# Central Shared GraphState Schema
# ---------------------------------------------------------------------------

class GraphState(TypedDict):
    # === EXISTING CORE FIELDS (UNTOUCHED FOR BACKWARD COMPATIBILITY) ===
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

    # --- Phase 1 Upgrades ---
    complexity: str                 # "simple" | "standard" | "complex"
    skip_agents: list               # agents to skip (set by orchestrator)
    extra_research_passes: int      # remaining extra passes for COMPLEX queries
    replan_context: str             # injected finding text when replanning
    replan_used: bool               # caps replanning at 1 per run
    critic_feedback: list           # missing_elements from CriticDecision
    critic_revision_used: bool      # caps critic revision at 1 per run

    # --- HITL fields (Phase 4) ---
    confidence_scores: Annotated[list, operator.add]
    human_review_items: list
    is_paused: bool

    # --- Multimodal fields (Phase 6) ---
    uploaded_images: list           # List of uploaded image file paths or base64 data URLs

    # --- Transport fields (Phase 9) ---
    route_options: Annotated[list, operator.add]

    # --- Intake & Constraint fields (Phase 8) ---
    trip_constraints: dict          # Extracted TripConstraints dict
    critical_ambiguous_fields: list # List of missing critical fields requiring clarification

    # --- Workspace (Phase 13) ---
    workspace_id: str               # ID of the auto-created TripWorkspace after run

    # === AGENTIC RAG EXTENSION FIELDS (NEW) ===
    normalized_goal: str
    user_constraints: dict
    destination: str
    travel_dates: str
    retrieval_plan: dict                      # Serialized RetrievalPlan
    retrieval_tasks: Annotated[list, operator.add]
    retrieval_attempt: int
    retrieved_documents: Annotated[list, operator.add]
    retrieved_chunks: Annotated[list, operator.add]
    evidence_items: Annotated[list, operator.add]
    claims: Annotated[list, operator.add]
    verified_claims: Annotated[list, operator.add]
    conflicting_claims: list
    source_metadata: list
    source_provenance: list
    freshness_scores: list
    retrieval_scores: list
    graph_context: list
    tool_results: list
    missing_information: list
    evaluation_result: dict                   # Serialized EvaluationResult
    evaluation_score: float
    replanning_required: bool
    final_answer: str
    memory_candidates: list


def create_initial_graph_state(
    user_query: str = "",
    user_profile: dict[str, Any] | None = None,
    trip_constraints: dict[str, Any] | None = None,
    destination: str = "",
    travel_dates: str = "",
) -> GraphState:
    """
    Factory function to construct a fresh, fully initialized GraphState dictionary
    with sensible defaults for all legacy and Agentic RAG extension fields.
    """
    return {
        "user_query": user_query,
        "tasks": [],
        "research_results": [],
        "sources": [],
        "retrieved_memories": [],
        "supervisor_feedback": "",
        "retry_count": 0,
        "decision": "",
        "itinerary": "",
        "user_profile": user_profile or {},
        "agent_logs": [],
        "final_response": "",
        "complexity": "standard",
        "skip_agents": [],
        "extra_research_passes": 0,
        "replan_context": "",
        "replan_used": False,
        "critic_feedback": [],
        "critic_revision_used": False,
        "confidence_scores": [],
        "human_review_items": [],
        "is_paused": False,
        "uploaded_images": [],
        "route_options": [],
        "trip_constraints": trip_constraints or {},
        "critical_ambiguous_fields": [],
        "workspace_id": "",
        # Agentic RAG extension fields
        "normalized_goal": user_query,
        "user_constraints": trip_constraints or {},
        "destination": destination,
        "travel_dates": travel_dates,
        "retrieval_plan": {},
        "retrieval_tasks": [],
        "retrieval_attempt": 0,
        "retrieved_documents": [],
        "retrieved_chunks": [],
        "evidence_items": [],
        "claims": [],
        "verified_claims": [],
        "conflicting_claims": [],
        "source_metadata": [],
        "source_provenance": [],
        "freshness_scores": [],
        "retrieval_scores": [],
        "graph_context": [],
        "tool_results": [],
        "missing_information": [],
        "evaluation_result": {},
        "evaluation_score": 1.0,
        "replanning_required": False,
        "final_answer": "",
        "memory_candidates": [],
    }


def validate_graph_state(state: dict[str, Any]) -> dict[str, Any]:
    """
    Validates a GraphState dictionary against required keys, injecting safe defaults
    for missing keys to ensure total backward compatibility and serializability.
    """
    default_state = create_initial_graph_state()
    for key, val in default_state.items():
        if key not in state or state[key] is None:
            state[key] = val
    return state