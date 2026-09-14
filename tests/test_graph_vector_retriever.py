"""
tests/test_graph_vector_retriever.py
-------------------------------------
Unit tests for Cooperative Graph-Vector Retrieval in Vazhikaatti_AI.
"""

import pytest
from memory.graph_vector_retriever import GraphVectorRetriever, GraphVectorRetrievalResult
from memory.rag_memory import save_memory


def test_cooperative_graph_vector_retrieval():
    """Tests one-hop and multi-hop cooperative graph-vector retrieval."""
    save_memory("Akihabara is famous for anime shops, Ghibli merchandise, and Maid Cafes.", lane="semantic")

    retriever = GraphVectorRetriever()
    res = retriever.retrieve_cooperative(
        query="attractions near Akihabara",
        max_hops=2,
        k_vector=3,
    )

    assert isinstance(res, GraphVectorRetrievalResult)
    assert res.query == "attractions near Akihabara"
    assert "Akihabara" in res.entities
    assert len(res.relationships) >= 1
    assert len(res.graph_paths) >= 1
    assert len(res.supporting_documents) >= 1
    assert res.combined_relevance_score >= 0.70


def test_missing_and_ambiguous_entity_handling():
    """Tests handling missing or ambiguous entity queries gracefully."""
    retriever = GraphVectorRetriever()
    res = retriever.retrieve_cooperative(
        query="UnknownLocationXYZ123 places to visit",
        max_hops=2,
    )

    assert isinstance(res, GraphVectorRetrievalResult)
    assert "UnknownLocationXYZ123" in res.entities
    assert len(res.graph_paths) >= 1
    assert isinstance(res.combined_relevance_score, float)
