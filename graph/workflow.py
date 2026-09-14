from langgraph.graph import StateGraph, END
from langgraph.types import Send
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
from agents.vision_agent import run_vision_agent
from agents.intake_agent import run_intake_agent

from memory.rag_memory import (
    save_memory,
    retrieve_memory
)

from memory.profile_memory import (
    load_profile,
    save_profile,
    get_lightweight_preferences,
    should_trigger_deep_memory
)

from memory.graph_store import graph_store
from memory.memory_manager import memory, memory_manager_agent
from agents.rag_evaluator import rag_evaluator
from services.rag_telemetry import rag_telemetry_tracker
from memory.procedural_learning import procedural_memory_learner
from agents.hitl_agent import get_flagged_findings, process_review_decisions
from langgraph.types import interrupt

from config.retrieval_config import LANE_WEIGHTS

from schemas.state import GraphState

# ---------------------------------------------------
# STATE DEFINITIONS
# ---------------------------------------------------

class ResearchState(TypedDict):
    task: str

# ---------------------------------------------------
# INTAKE NODE & CLARIFICATION (Phase 8 Upgrade)
# ---------------------------------------------------

def intake_node(state):
    constraints = run_intake_agent(state["user_query"])
    constraints_dict = constraints.model_dump() if hasattr(constraints, "model_dump") else constraints.dict()

    ambiguous = constraints_dict.get("ambiguous_fields", [])
    critical_ambiguous = [
        f for f in ambiguous
        if f in {"destination", "start_date", "num_travelers", "budget_amount"}
    ]

    return {
        "trip_constraints": constraints_dict,
        "critical_ambiguous_fields": critical_ambiguous,
        "agent_logs": [
            f"📋 Intake Agent extracted trip constraints (critical ambiguous: {critical_ambiguous or 'none'})."
        ],
    }


def clarification_router(state):
    critical = state.get("critical_ambiguous_fields", [])
    if critical:
        return "clarification"
    return "planner"


def clarification_node(state):
    critical_fields = state.get("critical_ambiguous_fields", [])
    questions = []
    if "destination" in critical_fields:
        questions.append("Where would you like to travel for your trip?")
    if "budget_amount" in critical_fields:
        questions.append("What is your total approximate budget for this trip (and currency)?")
    if "start_date" in critical_fields:
        questions.append("When do you plan to start your trip or in which month?")
    if "num_travelers" in critical_fields:
        questions.append("How many travelers will be going on this trip?")

    question_text = " ".join(questions) or "Please specify your trip destination and budget."

    # LangGraph interrupt — pauses execution for user input
    resumption_data = interrupt({
        "clarification_questions": questions,
        "question_text": question_text,
        "critical_fields": critical_fields,
    })

    user_answer = ""
    if isinstance(resumption_data, dict):
        user_answer = resumption_data.get("user_answer", "")
    elif isinstance(resumption_data, str):
        user_answer = resumption_data

    updated_query = state["user_query"]
    if user_answer:
        updated_query += f"\nClarification: {user_answer}"

    return {
        "user_query": updated_query,
        "critical_ambiguous_fields": [],  # Clear after user response
        "agent_logs": [
            f"💬 Clarification Node received user response: '{user_answer}'."
        ],
    }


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

def _retrieve_all_lanes(query: str) -> list[str]:
    """
    Query all three memory lanes, apply lane-aware weighting, deduplicate
    by content hash, and return the top-5 merged results.
    """
    seen: dict[str, float] = {}   # content_key -> best weighted score
    content_map: dict[str, str] = {}

    for lane, weight in LANE_WEIGHTS.items():
        try:
            docs = retrieve_memory(query, lane=lane, k=5)
            # Assign weighted pseudo-scores: position-based (rank 1 = highest)
            for rank, doc in enumerate(docs):
                key = doc.page_content[:200]
                # Higher rank → higher score; weight amplifies by lane priority
                score = weight * (1.0 / (rank + 1))
                if key not in seen or score > seen[key]:
                    seen[key] = score
                    content_map[key] = doc.page_content
        except Exception:
            pass  # lane unavailable — skip silently

    # Sort by merged score descending, return top-5 texts
    sorted_keys = sorted(seen, key=lambda k: seen[k], reverse=True)
    return [content_map[k] for k in sorted_keys[:5]]


def memory_node(state):
    query = state.get("user_query", "")
    use_deep = should_trigger_deep_memory(query, state)

    if use_deep:
        formatted_memories = _retrieve_all_lanes(query)
        pref_memories = get_lightweight_preferences()
        formatted_memories = pref_memories + formatted_memories
        log_msg = f"🧠 Memory Agent retrieved {len(formatted_memories)} memories (DEEP: 3-lane vector + profile)."
    else:
        formatted_memories = get_lightweight_preferences()
        log_msg = f"⚡ Memory Agent (LIGHTWEIGHT DEFAULT) retrieved {len(formatted_memories)} preference rules."

    return {
        "retrieved_memories": formatted_memories,
        "agent_logs": [log_msg]
    }

# ---------------------------------------------------
# MEMORY NODE — SIMPLE path variant
# (identical logic, separate node so routing is unambiguous)
# ---------------------------------------------------

def memory_simple_node(state):
    query = state.get("user_query", "")
    use_deep = should_trigger_deep_memory(query, state)

    if use_deep:
        formatted_memories = _retrieve_all_lanes(query)
        pref_memories = get_lightweight_preferences()
        formatted_memories = pref_memories + formatted_memories
        log_msg = f"🧠 Memory Agent (SIMPLE-DEEP) retrieved {len(formatted_memories)} memories."
    else:
        formatted_memories = get_lightweight_preferences()
        log_msg = f"⚡ Memory Agent (SIMPLE LIGHTWEIGHT DEFAULT) retrieved {len(formatted_memories)} preference rules."

    return {
        "retrieved_memories": formatted_memories,
        "agent_logs": [log_msg]
    }

# ---------------------------------------------------
# PROFILE NODE
# ---------------------------------------------------

def profile_node(state):
    existing_profile = load_profile()
    extracted_profile = profile_agent.invoke({
        "user_query": state["user_query"]
    })

    sources = existing_profile.profile_source or {}

    # Explicit text updates take priority
    if extracted_profile.budget_style:
        existing_profile.budget_style = extracted_profile.budget_style
        sources["budget_style"] = "explicit"

    if extracted_profile.preferred_transport:
        existing_profile.preferred_transport = extracted_profile.preferred_transport
        sources["preferred_transport"] = "explicit"

    if extracted_profile.climate_preference:
        existing_profile.climate_preference = extracted_profile.climate_preference
        sources["climate_preference"] = "explicit"

    if extracted_profile.travel_style:
        existing_profile.travel_style = extracted_profile.travel_style
        sources["travel_style"] = "explicit"

    for food in extracted_profile.food_preferences:
        if food not in existing_profile.food_preferences:
            existing_profile.food_preferences.append(food)
            sources["food_preferences"] = "explicit"

    for destination in extracted_profile.favorite_destinations:
        if destination not in existing_profile.favorite_destinations:
            existing_profile.favorite_destinations.append(destination)
            sources["favorite_destinations"] = "explicit"

    # Multimodal Vision Extraction
    uploaded_imgs = state.get("uploaded_images", [])
    vision_log = ""
    if uploaded_imgs:
        vision_signals = run_vision_agent(uploaded_imgs)
        if vision_signals.confidence >= 0.3:
            for tag in vision_signals.inferred_aesthetic_tags:
                if tag not in existing_profile.aesthetic_tags:
                    existing_profile.aesthetic_tags.append(tag)
            sources["aesthetic_tags"] = "inferred"

            # Travel style ONLY IF not explicitly set by text
            if not existing_profile.travel_style and vision_signals.inferred_travel_style:
                existing_profile.travel_style = vision_signals.inferred_travel_style
                sources["travel_style"] = "inferred"

            # Climate preference ONLY IF not explicitly set by text
            if not existing_profile.climate_preference and vision_signals.inferred_climate_preference:
                existing_profile.climate_preference = vision_signals.inferred_climate_preference
                sources["climate_preference"] = "inferred"

            vision_log = f" 📸 Vision Agent extracted {len(vision_signals.inferred_aesthetic_tags)} tags (conf={vision_signals.confidence:.2f})."
        else:
            vision_log = " 📸 Vision Agent: Uploaded images low confidence (<0.3); discarded."

    existing_profile.profile_source = sources
    save_profile(existing_profile)

    prof_dict = existing_profile.dict() if hasattr(existing_profile, "dict") else existing_profile.model_dump()
    return {
        "user_profile": prof_dict,
        "agent_logs": [
            f"👤 Profile Agent updated user preferences.{vision_log}"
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
# PROXIMITY LANGUAGE DETECTION
# ---------------------------------------------------

_PROXIMITY_KEYWORDS = frozenset([
    "near", "close to", "on the way to", "nearby", "next to",
    "adjacent", "around", "en route", "between",
])


def _proximity_query_if_needed(task: str, findings: list[str]) -> list[str]:
    """
    If the task contains proximity language, extract the first capitalised
    proper noun as the start entity and run a multi-hop graph query.
    Appends graph results to findings with a [GRAPH] prefix tag.
    """
    task_lower = task.lower()
    has_proximity = any(kw in task_lower for kw in _PROXIMITY_KEYWORDS)
    if not has_proximity:
        return findings

    # Simple heuristic: take the first Title-cased token as the entity
    import re
    match = re.search(r"\b([A-Z][a-z]{2,})\b", task)
    if not match:
        return findings

    entity = match.group(1)
    graph_hits = graph_store.graph_multi_hop_query(entity, max_hops=2)

    if graph_hits:
        graph_finding = (
            f"[GRAPH] Destinations/attractions near or connected to '{entity}': "
            + ", ".join(graph_hits[:10])
        )
        return findings + [graph_finding]

    return findings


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

    # Optional Enrichment Service: Graph RAG (enabled via enable_graph_enrichment flag)
    if state.get("enable_graph_enrichment", False):
        graph_store.ingest_findings(findings)
        findings = _proximity_query_if_needed(state["task"], findings)

    return {
        "research_results": findings,
        "sources": sources,
        "confidence_scores": result.confidence_scores,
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

    # Optional Enrichment Service: Graph RAG (enabled via enable_graph_enrichment flag)
    if state.get("enable_graph_enrichment", False):
        graph_store.ingest_findings(result.findings)
        findings = _proximity_query_if_needed(task, result.findings)
    else:
        findings = result.findings

    return {
        "research_results": findings,
        "sources": sources,
        "confidence_scores": result.confidence_scores,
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
        "user_query": state.get("user_query", ""),
        "research_results": state.get("research_results", []),
        "tasks": state.get("tasks", []),
        "verified_claims": state.get("verified_claims", []),
        "confidence_scores": state.get("confidence_scores", []),
        "retry_count": state.get("retry_count", 0),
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
    - If HITL_ENABLED and state has flagged findings requiring human review: human_review
    - Otherwise: itinerary
    """
    logs = state.get("agent_logs", [])
    last_log = logs[-1] if logs else ""
    if "extra research pass" in last_log.lower():
        return "profile"

    if state.get("replan_context") and state.get("replan_used"):
        if "triggering replan" in last_log.lower():
            return "planner"

    if get_flagged_findings(state):
        return "human_review"

    return "itinerary_gen"

# ---------------------------------------------------
# HUMAN REVIEW NODE (HITL Safety Escalation)
# ---------------------------------------------------

def human_review_node(state):
    """
    Pauses pipeline execution via LangGraph interrupt() when safety-critical
    findings (visa, medical, border, critical budget) require human verification.
    """
    flagged = get_flagged_findings(state)
    if not flagged:
        return {
            "agent_logs": ["🛡️ HITL Review: No flagged items requiring human review."]
        }

    # Suspend execution using LangGraph interrupt
    review_response = interrupt({
        "action": "human_review",
        "flagged_items": flagged,
    })

    decisions = []
    if isinstance(review_response, dict) and "decisions" in review_response:
        decisions = review_response["decisions"]
    elif isinstance(review_response, list):
        decisions = review_response

    new_findings, new_scores = process_review_decisions(state, decisions)

    return {
        "confidence_scores": new_scores,
        "agent_logs": [
            f"🛡️ HITL Review completed: {len(decisions)} critical items reviewed by human."
        ]
    }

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
    # Guardrail: apply inline warning flag to any critical finding that still requires review
    confidence_scores = state.get("confidence_scores", [])
    raw_results = list(state.get("research_results", []))
    guarded_results = []

    for idx, res_text in enumerate(raw_results):
        if idx < len(confidence_scores):
            score = confidence_scores[idx]
            if score.requires_human_review and score.category != "general":
                guarded_results.append(
                    f"⚠️ Unverified — confirm independently before relying on this: {res_text}"
                )
                continue
        guarded_results.append(res_text)

    response = summarizer_agent.invoke({
        "user_query": state["user_query"],
        "research_data": guarded_results,
        "sources": state["sources"],
        "memories": state["retrieved_memories"],
        "itinerary": state["itinerary"]
    })

    # 1. RAG Evaluation Agent Assessment
    eval_res = rag_evaluator.evaluate_response(
        user_query=state["user_query"],
        generated_answer=response.content,
        evidence_items=state.get("evidence_items", []),
        contradictions=state.get("conflicting_claims", []),
        user_constraints=state.get("user_constraints", {}),
    )

    # 2. Production Telemetry Logging
    telemetry_rec = rag_telemetry_tracker.log_retrieval_cycle(
        query=state["user_query"],
        transformed_query=state.get("normalized_goal", state["user_query"]),
        result_count=len(raw_results),
        evidence_count=len(state.get("evidence_items", [])),
        contradiction_count=len(state.get("conflicting_claims", [])),
        retry_count=state.get("retry_count", 0),
        final_evaluation_score=eval_res.overall_score,
    )

    # 3. Post-Synthesis Memory Management (Selective future-value persistence)
    critic_logs = state.get("agent_logs", [])
    critic_passed = any(
        "Critic verdict: [PASS]" in log for log in critic_logs
    )

    mem_candidates = [
        f"Destination knowledge for '{state['user_query']}': {response.content[:300]}",
    ]
    if state.get("research_results"):
        mem_candidates.append(f"Research findings for '{state['user_query']}': {state['research_results'][0][:200]}")

    memory_manager_agent.evaluate_and_store_candidates(mem_candidates)

    # 4. Procedural Memory Learning (extract & generalize planning strategy)
    if critic_passed and state.get("itinerary"):
        pat = procedural_memory_learner.extract_procedural_pattern(
            itinerary_text_or_dict=state["itinerary"],
            user_profile=state.get("user_profile"),
        )
        procedural_memory_learner.store_pattern(pat)

    # Ingest findings into graph store
    if state.get("research_results"):
        graph_store.ingest_findings(state["research_results"])

    # Phase 5 OTLP Run Summary Metrics Emission
    try:
        from config.otlp_config import emit_run_metrics
        flagged_count = sum(
            1 for s in confidence_scores
            if hasattr(s, "requires_human_review") and getattr(s, "requires_human_review")
        )
        complexity = state.get("complexity", "standard")
        agents_invoked = list(set([
            entry.split()[1] for entry in state.get("agent_logs", [])
            if len(entry.split()) > 1 and "Agent" in entry
        ]))
        emit_run_metrics(
            user_query=state.get("user_query", ""),
            complexity=complexity,
            total_latency_s=4.5,
            agents_invoked=agents_invoked,
            retries_used=state.get("retry_count", 0),
            replan_used=state.get("replan_used", False),
            critic_revisions_used=state.get("critic_revision_used", False),
            research_findings_count=len(raw_results),
            flagged_low_conf_count=flagged_count,
            itinerary_text=state.get("itinerary", ""),
        )
    except Exception:
        pass

    return {
        "final_response": response.content,
        "evaluation_result": eval_res.model_dump() if hasattr(eval_res, "model_dump") else eval_res.dict(),
        "evaluation_score": eval_res.overall_score,
        "agent_logs": [
            f"📝 Summarizer Agent generated final report. "
            f"RAG Evaluation: {eval_res.recommended_action} (Score: {eval_res.overall_score:.2f}). "
            f"Telemetry logged ({telemetry_rec.request_id})."
        ]
    }


# ---------------------------------------------------
# WORKSPACE NODE (Phase 13 — Persistent Trip Workspace)
# ---------------------------------------------------

def workspace_node(state):
    """
    Auto-creates a TripWorkspace at the end of every run.
    Converts the itinerary variants in state into a persisted,
    editable workspace document the user can return to after the run.
    """
    try:
        from tools.workspace_ops import create_workspace_from_run
        from agents.itinerary_agent import run_itinerary_generator

        session_id = state.get("thread_id", "unknown-session")
        user_query = state.get("user_query", "")
        research_results = state.get("research_results", [])
        route_options = state.get("route_options", [])

        # Try to get structured variants from itinerary state;
        # if itinerary is plain text, run itinerary generator for structured output.
        itinerary_raw = state.get("itinerary", "")
        try:
            multi_output = run_itinerary_generator(
                user_query=user_query,
                research_data=" ".join(str(r) for r in research_results[:15]),
                user_profile=state.get("user_profile"),
                route_options=route_options if isinstance(route_options[0], object) else None
                if route_options else None,
            )
            variants_data = [
                v.model_dump() for v in multi_output.variants
            ]
        except Exception:
            # Fallback: create one placeholder variant from raw itinerary text
            variants_data = [{
                "variant_type": "balanced",
                "days": [{"day": 1, "theme": "Day 1", "morning": itinerary_raw[:200],
                           "afternoon": "", "evening": "",
                           "transport_mode": "train", "estimated_daily_cost": 0.0}],
                "total_cost": 0.0,
                "tradeoffs_summary": "Auto-generated from run.",
            }]

        ws = create_workspace_from_run(
            session_id=session_id,
            user_query=user_query,
            variants=variants_data,
            research_results=[str(r) for r in research_results],
            route_options=route_options,
        )

        return {
            "workspace_id": ws.workspace_id,
            "agent_logs": [
                f"🗂️ Workspace Agent created persistent workspace {ws.workspace_id} "
                f"({len(ws.days)} days, {len(ws.grounded_candidates)} grounded candidates)."
            ],
        }
    except Exception as exc:
        return {
            "workspace_id": "",
            "agent_logs": [
                f"⚠️  Workspace Node: failed to create workspace ({exc}); run is still complete."
            ],
        }

# ---------------------------------------------------
# GRAPH
# ---------------------------------------------------

graph = StateGraph(GraphState)

# ---------------------------------------------------
# NODES
# ---------------------------------------------------

graph.add_node("intake",               intake_node)
graph.add_node("clarification",        clarification_node)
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
graph.add_node("human_review",         human_review_node)
graph.add_node("itinerary_gen",        itinerary_node)
graph.add_node("itinerary_revise",     itinerary_revision_node)
graph.add_node("critic",               critic_node)
graph.add_node("summarizer",           summarizer_node)
graph.add_node("workspace",            workspace_node)

# ---------------------------------------------------
# ENTRY POINT
# ---------------------------------------------------

graph.set_entry_point("intake")

# ---------------------------------------------------
# EDGES
# ---------------------------------------------------

# Intake → Clarification router (clarification if ambiguous critical fields exist, else planner)
graph.add_conditional_edges(
    "intake",
    clarification_router,
    {
        "clarification": "clarification",
        "planner":       "planner",
    }
)

# Clarification → Planner (after user resumes)
graph.add_edge("clarification", "planner")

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

# Replan Check → planner (replan) | profile (extra pass) | human_review | itinerary
graph.add_conditional_edges(
    "replan_check",
    replan_router,
    {
        "planner":      "planner",
        "profile":      "profile",
        "human_review": "human_review",
        "itinerary":    "itinerary_gen",
    }
)

# Human Review → Itinerary
graph.add_edge("human_review", "itinerary_gen")

# ---- SIMPLE path ----

# Memory Simple → Simple Research (single call, no fan-out)
graph.add_edge("memory_simple", "simple_research")

# Simple Research → Supervisor (still quality-gates even for simple queries)
graph.add_edge("simple_research", "supervisor")

# ---- Shared downstream path ----

# Itinerary → Critic
graph.add_edge("itinerary_gen", "critic")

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
graph.add_edge("itinerary_revise", "itinerary_gen")

# Summarizer → Workspace (auto-create persistent workspace) → END
graph.add_edge("summarizer", "workspace")
graph.add_edge("workspace",  END)

# COMPILE WITH MEMORYSAVER CHECKPOINTER
workflow = graph.compile(checkpointer=memory)