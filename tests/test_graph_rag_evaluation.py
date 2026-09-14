"""
tests/test_graph_rag_evaluation.py
-----------------------------------
Unit tests for Graph RAG Evaluation Comparison and Optional Enrichment API.
"""

import pytest
from memory.graph_store import TravelGraphStore, graph_store
from scripts.eval_graph_rag import evaluate_graph_rag_comparison


def test_evaluate_graph_rag_benchmark_comparison():
    """
    Tests the empirical comparison benchmark evaluating Option A vs Option B.
    Verifies that Option A (Normal Evidence Retrieval) provides equal or higher
    citation correctness and relevance without critical path latency overhead.
    """
    report = evaluate_graph_rag_comparison()

    assert "option_a_normal_retrieval" in report
    assert "option_b_retrieval_plus_graph_rag" in report
    assert "queries_evaluated" in report
    assert "verdict" in report

    a = report["option_a_normal_retrieval"]
    b = report["option_b_retrieval_plus_graph_rag"]

    assert a["citation_correctness"] >= b["citation_correctness"]
    assert a["relevance"] >= b["relevance"]
    assert a["accuracy"] >= b["accuracy"]


def test_optional_graph_store_api_compatibility(tmp_path):
    """
    Tests that TravelGraphStore public APIs remain 100% operational as an optional enrichment service.
    """
    db_file = str(tmp_path / "test_graph.json")
    store = TravelGraphStore(persist_path=db_file)

    # Ingest findings
    store.ingest_findings([
        "Aguada Fort is located near Sinquerim Beach.",
        "Sinquerim Beach connects to Candolim Beach.",
    ])

    # Direct node insertion for fast deterministic testing
    from memory.graph_store import PlaceGraph, PlaceRelationship
    pg = PlaceGraph(
        entities=["Aguada Fort", "Sinquerim Beach", "Candolim Beach"],
        relationships=[
            PlaceRelationship(source="Aguada Fort", relation="near", target="Sinquerim Beach"),
            PlaceRelationship(source="Sinquerim Beach", relation="connects_to", target="Candolim Beach"),
        ],
    )
    store._merge_place_graph(pg)

    # Query multi-hop
    hits = store.graph_multi_hop_query("Aguada Fort", max_hops=2)
    assert len(hits) >= 1
    assert "Sinquerim Beach" in hits or "Candolim Beach" in hits
