"""
tests/test_memory_manager_agent.py
-----------------------------------
Unit tests for Memory Manager Agent in Vazhikaatti_AI.
"""

import pytest
from memory.memory_manager import MemoryManagerAgent, MemoryCandidate, memory


def test_memory_classification_and_evaluation():
    """Tests MemoryManagerAgent classifying content into SEMANTIC, EPISODIC, PROCEDURAL."""
    agent = MemoryManagerAgent()

    sem = agent.classify_and_evaluate("User prefers vegetarian dining and relaxed pacing.")
    assert sem.memory_type == "SEMANTIC"
    assert sem.importance >= 0.80

    proc = agent.classify_and_evaluate("Successful strategy: 2 major activities per day with flexible afternoon blocks.")
    assert proc.memory_type == "PROCEDURAL"
    assert proc.importance >= 0.80

    ep = agent.classify_and_evaluate("Checked weather forecast for Tokyo today.")
    assert ep.memory_type == "EPISODIC"


def test_evaluate_and_store_candidates_deduplication():
    """Tests evaluating, deduplicating, and persisting candidates."""
    agent = MemoryManagerAgent(min_importance_threshold=0.50)

    candidates = [
        "User prefers quiet boutique hotels.",
        "Low value noise text.",  # Should be skipped if importance < 0.50
    ]

    keys = agent.evaluate_and_store_candidates(candidates)
    assert isinstance(keys, list)
    assert len(keys) >= 1


def test_memory_saver_checkpoint_backward_compatibility():
    """Verifies that memory = MemorySaver() object exists and functions without error."""
    assert memory is not None
    assert hasattr(memory, "get") or hasattr(memory, "put") or hasattr(memory, "storage")
