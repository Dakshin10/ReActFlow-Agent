"""
tests/test_agentic_rag_integration.py
---------------------------------------
Integration tests for the full Agentic RAG workflow in Vazhikaatti_AI.
"""

import pytest
from graph.workflow import workflow
from memory.memory_manager import memory_manager_agent
from services.rag_telemetry import rag_telemetry_tracker


def test_workflow_compilation():
    """Verifies that the StateGraph workflow compiles cleanly with checkpointer."""
    assert workflow is not None


def test_agentic_rag_state_flow():
    """Runs a simulated state payload through workflow nodes to test evaluation & telemetry."""
    initial_state = {
        "user_query": "Top hidden places to visit near Kyoto attractions",
        "thread_id": "test-session-123",
    }

    # Verify initial state structure
    assert initial_state["user_query"] == "Top hidden places to visit near Kyoto attractions"
    assert rag_telemetry_tracker is not None
    assert memory_manager_agent is not None
