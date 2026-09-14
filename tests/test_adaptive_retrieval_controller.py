"""
tests/test_adaptive_retrieval_controller.py
--------------------------------------------
Unit tests for Adaptive Retrieval Controller in Vazhikaatti_AI.
"""

import pytest
from agents.adaptive_retrieval_controller import (
    AdaptiveRetrievalController,
    ControllerConfig,
    ControllerExecutionState,
)


def test_first_pass_retrieval_success():
    """Tests successful first-pass retrieval when sufficiency criteria are met."""
    config = ControllerConfig(
        max_iterations=3,
        confidence_threshold=0.50,
        evidence_threshold=1,
    )
    controller = AdaptiveRetrievalController(config=config)

    res = controller.run_adaptive_rag_pipeline(user_query="Tokyo weather in November")

    assert isinstance(res, dict)
    exec_state = res["execution_state"]
    assert exec_state["current_iteration"] >= 1
    assert exec_state["elapsed_time"] > 0.0
    assert len(exec_state["query_history"]) >= 1


def test_query_reformulation_on_insufficient_evidence():
    """Tests that targeted follow-up query reformulations are generated on insufficient evidence."""
    controller = AdaptiveRetrievalController()

    tasks = controller.generate_targeted_replan_tasks(
        original_query="Tokyo hidden places",
        unsupported_claims=["Hidden spots in Tokyo"],
        missing_info=["lesser-known neighborhoods"],
        query_history=["Tokyo hidden places"],
        iteration=1,
    )

    assert len(tasks) >= 2
    task_queries = [t.question for t in tasks]
    assert any("lesser-known" in q or "hidden" in q for q in task_queries)


def test_max_iteration_limit_enforcement():
    """Verifies that execution loop terminates strictly when max_iterations is reached."""
    config = ControllerConfig(
        max_iterations=1,  # Force cap at 1
        confidence_threshold=0.99,
        evidence_threshold=100,
    )
    controller = AdaptiveRetrievalController(config=config)

    res = controller.run_adaptive_rag_pipeline(user_query="Kyoto hidden temples")
    exec_state = res["execution_state"]

    assert exec_state["current_iteration"] <= 1
    assert "Max iteration" in exec_state["stop_reason"] or "satisfied" in exec_state["stop_reason"] or "Timeout" in exec_state["stop_reason"]
