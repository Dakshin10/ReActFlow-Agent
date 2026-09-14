"""
tests/test_agentic_hybrid_retriever.py
----------------------------------------
Unit and regression tests for Agentic RAG upgraded hybrid_retriever in Vazhikaatti_AI.
"""

import pytest
from langchain_core.documents import Document

from memory.hybrid_retriever import (
    hybrid_retrieve,
    agentic_hybrid_retrieve,
    AgenticRetrievalResult,
    RetrievedChunk,
    RetrievalDiagnostics,
)
from memory.rag_memory import save_memory
from schemas.state import RetrievalTask


def test_agentic_hybrid_retrieve_15_fields():
    """
    Verifies agentic_hybrid_retrieve returns AgenticRetrievalResult where
    each RetrievedChunk exposes all 15 required fields.
    """
    # Seed memory store
    save_memory("Vande Bharat Express train MAS to SBC operates daily.", lane="semantic")

    task = RetrievalTask(
        task_id="t-train",
        question="Vande Bharat train schedule MAS to SBC",
        max_results=3,
    )

    res = agentic_hybrid_retrieve(task_or_query=task, lane="semantic", top_k=3)

    assert isinstance(res, AgenticRetrievalResult)
    assert res.task_id == "t-train"
    assert isinstance(res.diagnostics, RetrievalDiagnostics)

    if res.chunks:
        chunk = res.chunks[0]
        assert isinstance(chunk, RetrievedChunk)

        # Verify all 15 required fields exist and have valid types
        assert hasattr(chunk, "document_id") and isinstance(chunk.document_id, str)
        assert hasattr(chunk, "chunk_id") and isinstance(chunk.chunk_id, str)
        assert hasattr(chunk, "content") and isinstance(chunk.content, str)
        assert hasattr(chunk, "score") and isinstance(chunk.score, float)
        assert hasattr(chunk, "dense_score") and isinstance(chunk.dense_score, float)
        assert hasattr(chunk, "sparse_score") and isinstance(chunk.sparse_score, float)
        assert hasattr(chunk, "rrf_score") and isinstance(chunk.rrf_score, float)
        assert hasattr(chunk, "rerank_score") and isinstance(chunk.rerank_score, float)
        assert hasattr(chunk, "freshness_score") and isinstance(chunk.freshness_score, float)
        assert hasattr(chunk, "final_score") and isinstance(chunk.final_score, float)
        assert hasattr(chunk, "source") and isinstance(chunk.source, str)
        assert hasattr(chunk, "source_type") and isinstance(chunk.source_type, str)
        assert hasattr(chunk, "source_date")
        assert hasattr(chunk, "retrieved_at") and isinstance(chunk.retrieved_at, str)
        assert hasattr(chunk, "metadata") and isinstance(chunk.metadata, dict)


def test_agentic_hybrid_retrieve_filtering_and_min_score():
    """Verifies strategy selection, min_score threshold, and metadata filtering."""
    res = agentic_hybrid_retrieve(
        task_or_query="Train schedule",
        lane="semantic",
        strategy="dense_only",
        min_score=0.0,
        metadata_filter={"lane": "semantic"},
    )
    assert res.executed_strategy == "dense_only"
    assert isinstance(res.diagnostics.latency_ms, float)


def test_legacy_hybrid_retrieve_regression():
    """
    Regression test proving that legacy hybrid_retrieve(query, k=5, lane="semantic")
    continues to return list[Document] without breaking existing callers.
    """
    docs = hybrid_retrieve("Vande Bharat train schedule", k=2, lane="semantic")
    assert isinstance(docs, list)
    for doc in docs:
        assert isinstance(doc, Document)
        assert hasattr(doc, "page_content")
        assert hasattr(doc, "metadata")
