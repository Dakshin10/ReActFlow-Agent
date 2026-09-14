"""
agents/adaptive_retrieval_controller.py
----------------------------------------
Adaptive Retrieval Controller for Vazhikaatti_AI.

Orchestrates the iterative RAG loop:
PLAN -> RETRIEVE -> RERANK -> EXTRACT EVIDENCE -> CHECK COVERAGE -> VERIFY -> IF INSUFFICIENT: REPLAN -> RETRIEVE AGAIN -> VERIFY -> SYNTHESIZE

Prevents infinite loops with configurable iteration, budget, and timeout controls.
"""

from __future__ import annotations

import time
import logging
from typing import Any, List, Optional
from pydantic import BaseModel, Field

from schemas.state import RetrievalPlan, RetrievalTask
from agents.retrieval_planner import create_retrieval_plan
from agents.retrieval_router import route_and_execute_retrieval, execute_retrieval_plan_parallel
from agents.query_transformer import transform_retrieval_task
from evidence.extractor import extract_evidence_items
from evidence.evidence_store import global_evidence_store
from agents.claim_verification_agent import claim_verification_agent
from services.contradiction_detector import contradiction_detector

logger = logging.getLogger("adaptive_retrieval_controller")


class ControllerConfig(BaseModel):
    """Configuration limits for the Adaptive Retrieval Controller."""
    max_iterations: int = Field(default=3, ge=1, le=10)
    confidence_threshold: float = Field(default=0.80, ge=0.0, le=1.0)
    evidence_threshold: int = Field(default=5, ge=1)
    freshness_threshold: float = Field(default=0.70, ge=0.0, le=1.0)
    timeout: float = Field(default=30.0, ge=1.0)
    token_budget: int = Field(default=10000, ge=100)


class ControllerExecutionState(BaseModel):
    """Execution state tracked across controller iterations."""
    current_iteration: int = 0
    total_evidence_count: int = 0
    overall_confidence: float = 0.0
    unsupported_claims: list[str] = Field(default_factory=list)
    missing_information: list[str] = Field(default_factory=list)
    has_contradictions: bool = False
    has_stale_data: bool = False
    is_complete: bool = False
    stop_reason: str = ""
    elapsed_time: float = 0.0
    query_history: list[str] = Field(default_factory=list)


class AdaptiveRetrievalController:
    """Orchestrates iterative goal-directed RAG execution with budget caps and query reformulation."""

    def __init__(self, config: ControllerConfig | None = None):
        self.config = config or ControllerConfig()

    def generate_targeted_replan_tasks(
        self,
        original_query: str,
        unsupported_claims: list[str],
        missing_info: list[str],
        query_history: list[str],
        iteration: int,
    ) -> list[RetrievalTask]:
        """
        Generates targeted follow-up retrieval tasks rather than repeating the same query.
        """
        tasks: list[RetrievalTask] = []

        # Example reformulation patterns
        if "hidden" in original_query.lower() or "place" in original_query.lower():
            reformulations = [
                f"{original_query} lesser-known neighborhoods local attractions",
                f"{original_query} hidden gems away from major tourist areas",
                f"{original_query} local cultural experiences 2026",
            ]
        elif missing_info:
            reformulations = [f"{original_query} {info} details" for info in missing_info[:3]]
        elif unsupported_claims:
            reformulations = [f"{claim} evidence source verification" for claim in unsupported_claims[:3]]
        else:
            reformulations = [
                f"{original_query} detailed travel guide and recommendations",
                f"{original_query} local highlights and transport options",
            ]

        for idx, ref in enumerate(reformulations, start=1):
            if ref in query_history:
                continue
            t_id = f"replan-iter-{iteration}-task-{idx}"
            tasks.append(
                RetrievalTask(
                    task_id=t_id,
                    question=ref,
                    query=ref,
                    preferred_sources=["web", "semantic"],
                    fallback_sources=["bm25"],
                    priority=1,
                )
            )

        return tasks

    def run_adaptive_rag_pipeline(
        self,
        user_query: str,
        user_constraints: dict[str, Any] | None = None,
        user_profile: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """
        Executes full iterative loop:
        PLAN -> RETRIEVE -> RERANK -> EXTRACT EVIDENCE -> CHECK COVERAGE -> VERIFY -> REPLAN -> RETRIEVE -> VERIFY -> SYNTHESIZE
        """
        t0 = time.time()
        exec_state = ControllerExecutionState()
        global_evidence_store.clear()

        # Step 1: Initial Plan
        plan = create_retrieval_plan(user_query, user_constraints, user_profile)
        exec_state.query_history.append(user_query)

        accumulated_chunks = []

        while exec_state.current_iteration < self.config.max_iterations:
            exec_state.current_iteration += 1
            logger.info("[Adaptive Controller] Starting iteration %d/%d for '%s'", exec_state.current_iteration, self.config.max_iterations, user_query)

            # Check timeout
            elapsed = time.time() - t0
            if elapsed >= self.config.timeout:
                exec_state.stop_reason = f"Timeout reached ({elapsed:.1f}s >= {self.config.timeout}s)"
                break

            # Step 2 & 3: RETRIEVE & RERANK
            task_results = execute_retrieval_plan_parallel(plan)
            new_chunks = [r for tr in task_results for r in tr.get("results", [])]
            accumulated_chunks.extend(new_chunks)

            # Step 4: EXTRACT EVIDENCE
            ev_items = extract_evidence_items(accumulated_chunks)
            global_evidence_store.add_evidence_items(ev_items)
            exec_state.total_evidence_count = len(ev_items)

            # Step 5: CHECK COVERAGE & CONTRADICTIONS
            contradictions = contradiction_detector.detect_contradictions(ev_items)
            exec_state.has_contradictions = len(contradictions) > 0

            # Step 6: VERIFY CLAIMS
            candidate_claims = [i.claim for i in ev_items[:10]] if ev_items else [user_query]
            verdicts = claim_verification_agent.verify_candidate_claims(candidate_claims, evidence_items=ev_items)

            unsupported = [v.claim for v in verdicts if v.verdict in ("unsupported", "contradicted", "stale")]
            stale_items = [v for v in verdicts if v.verdict == "stale"]

            exec_state.unsupported_claims = unsupported
            exec_state.has_stale_data = len(stale_items) > 0

            # Compute overall confidence
            if verdicts:
                exec_state.overall_confidence = round(sum(v.confidence for v in verdicts) / len(verdicts), 2)
            else:
                exec_state.overall_confidence = 0.0

            # Step 7: CHECK SUFFICIENCY & STOPPING CRITERIA
            is_sufficient = (
                exec_state.total_evidence_count >= self.config.evidence_threshold
                and exec_state.overall_confidence >= self.config.confidence_threshold
                and len(unsupported) == 0
                and not exec_state.has_contradictions
            )

            if is_sufficient:
                exec_state.is_complete = True
                exec_state.stop_reason = "Evidence sufficiency, confidence threshold, and zero contradiction criteria satisfied."
                break

            if exec_state.current_iteration >= self.config.max_iterations:
                exec_state.stop_reason = f"Max iteration limit ({self.config.max_iterations}) reached."
                break

            # Step 8: IF INSUFFICIENT -> REPLAN & GENERATE TARGETED TASKS
            missing_info = [c for c in unsupported if len(c) > 5]
            replan_tasks = self.generate_targeted_replan_tasks(
                original_query=user_query,
                unsupported_claims=unsupported,
                missing_info=missing_info,
                query_history=exec_state.query_history,
                iteration=exec_state.current_iteration,
            )

            if not replan_tasks:
                exec_state.stop_reason = "No distinct follow-up query reformulations available."
                break

            for t in replan_tasks:
                exec_state.query_history.append(t.question)

            plan = RetrievalPlan(goal=user_query, sub_tasks=replan_tasks, reasoning=f"Adaptive replan iteration {exec_state.current_iteration}")

        exec_state.elapsed_time = round(time.time() - t0, 2)

        return {
            "query": user_query,
            "execution_state": exec_state.model_dump(),
            "evidence_count": len(global_evidence_store.get_all_evidence()),
            "evidence_items": [i.model_dump() for i in global_evidence_store.get_all_evidence()[:10]],
            "accumulated_chunks_count": len(accumulated_chunks),
        }
