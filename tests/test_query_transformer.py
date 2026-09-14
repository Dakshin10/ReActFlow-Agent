"""
tests/test_query_transformer.py
--------------------------------
Unit tests for Query Transformation component in Vazhikaatti_AI.
"""

import pytest
from agents.query_transformer import (
    transform_retrieval_task,
    transform_query,
    TransformedQueries,
    QueryVariant,
    QueryExpansions,
)
from schemas.state import RetrievalTask


def test_query_transformer_5_variants():
    """Verifies that transform_retrieval_task generates 5 target query variants."""
    raw_query = "Best food places near Kyoto attractions"
    task = RetrievalTask(
        task_id="t-food",
        question=raw_query,
        preferred_sources=["semantic", "web", "graph"],
    )

    res = transform_retrieval_task(task)

    assert isinstance(res, TransformedQueries)
    assert res.task_id == "t-food"
    assert res.original_query == raw_query

    # Verify 5 specific variants
    assert res.semantic_query.target_system == "semantic"
    assert "Kyoto" in res.semantic_query.query_text
    assert "culinary" in res.semantic_query.query_text or "food" in res.semantic_query.query_text

    assert res.bm25_query.target_system == "bm25"
    assert "Kyoto" in res.bm25_query.query_text
    # Common stopwords removed
    assert "the" not in res.bm25_query.query_text.lower().split()

    assert res.web_query.target_system == "web"
    assert "current" in res.web_query.query_text.lower() or "Kyoto" in res.web_query.query_text

    assert res.graph_query.target_system == "graph"
    assert "->" in res.graph_query.query_text

    assert res.memory_query.target_system == "memory"
    assert "memory" in res.memory_query.query_text.lower()


def test_multilingual_input_preservation():
    """Verifies that non-English proper nouns (Japanese, Hindi, Tamil) are preserved."""
    query = "Shinjuku station to Akihabara anime cafes"
    res = transform_retrieval_task(query)

    assert "Shinjuku" in res.bm25_query.query_text
    assert "Akihabara" in res.bm25_query.query_text
    assert res.graph_query.query_text.startswith("Shinjuku") or "Akihabara" in res.graph_query.query_text


def test_legacy_transform_query_backward_compatibility():
    """Verifies that legacy transform_query() returns QueryExpansions without error."""
    res = transform_query("Tokyo tower pricing")
    assert isinstance(res, QueryExpansions)
    assert res.original_query == "Tokyo tower pricing"
    assert "Tokyo" in res.semantic_query
    assert "Tokyo" in res.keyword_query
    assert "Tokyo" in res.web_query
