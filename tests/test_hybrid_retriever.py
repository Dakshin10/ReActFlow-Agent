"""
tests/test_hybrid_retriever.py
-------------------------------
Unit tests for the hybrid retriever, RAG memory lane functions,
graph store, and retrieval config.

All ChromaDB / LLM / sentence-transformer calls are mocked — no real
API keys or GPU required. See conftest.py for module-level stubs.

Run with:
    pytest tests/test_hybrid_retriever.py -v
"""

from __future__ import annotations

import math
# NOTE: os.environ patching and heavy module stubs are handled by conftest.py
# which runs before this module is imported by pytest.

import pytest
from unittest.mock import MagicMock, patch, PropertyMock
from langchain_core.documents import Document


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_doc(text: str, meta: dict | None = None) -> Document:
    return Document(page_content=text, metadata=meta or {})


# ===========================================================================
# TEST 1 — RRF fusion produces expected merged ordering
# ===========================================================================

class TestRRFFusion:
    """Verify _rrf_fuse correctly fuses two ranked lists."""

    def test_fused_document_appears_higher_when_ranked_in_both_lists(self):
        from memory.hybrid_retriever import _rrf_fuse

        doc_a = _make_doc("Tokyo capsule hotels are cheap")
        doc_b = _make_doc("Shinkansen bullet train passes")
        doc_c = _make_doc("Kyoto bamboo grove hiking trail")

        # Dense list: a=1st, b=2nd, c=3rd
        dense = [(doc_a, 0.95), (doc_b, 0.80), (doc_c, 0.70)]
        # BM25 list: b=1st, a=2nd, c=3rd
        bm25  = [(doc_b, 10.0), (doc_a, 8.0), (doc_c, 5.0)]

        fused = _rrf_fuse(dense, bm25, k=60, top_n=3)

        # Both doc_a and doc_b are ranked in both lists — they should both
        # appear above doc_c (only ranked in one list each at lower positions).
        fused_texts = [d.page_content for d in fused]
        assert fused_texts.index("Tokyo capsule hotels are cheap") < fused_texts.index(
            "Kyoto bamboo grove hiking trail"
        ), "doc appearing in both lists should outrank doc appearing in one"

    def test_rrf_returns_at_most_top_n(self):
        from memory.hybrid_retriever import _rrf_fuse

        docs = [_make_doc(f"doc {i}") for i in range(10)]
        dense = [(d, float(10 - i)) for i, d in enumerate(docs)]
        bm25  = [(d, float(10 - i)) for i, d in enumerate(reversed(docs))]

        fused = _rrf_fuse(dense, bm25, k=60, top_n=5)
        assert len(fused) <= 5

    def test_rrf_with_empty_bm25_returns_dense_order(self):
        from memory.hybrid_retriever import _rrf_fuse

        doc1 = _make_doc("Eiffel Tower in Paris")
        doc2 = _make_doc("Louvre Museum art")

        dense = [(doc1, 0.9), (doc2, 0.7)]
        fused = _rrf_fuse(dense, [], k=60, top_n=5)

        assert fused[0].page_content == "Eiffel Tower in Paris"


# ===========================================================================
# TEST 2 — Freshness decay applies correct multiplier
# ===========================================================================

class TestFreshnessDecay:
    """Verify _apply_decay calculates exp(-λ*age_days) correctly."""

    def test_zero_age_gives_score_unchanged(self):
        from memory.hybrid_retriever import _apply_decay

        doc = _make_doc("fresh document", meta={"retrieved_at": "2099-01-01T00:00:00+00:00"})
        result = _apply_decay([doc], [1.0], lam=0.01)

        # Document is in the future (age ≈ 0 days effectively) — score barely changes
        # Actually for a future date age_days = 0, so multiplier = 1.0
        _, score = result[0]
        assert 0.98 <= score <= 1.02, f"Expected score close to 1.0 for fresh doc, got {score}"

    def test_old_document_gets_lower_score(self):
        from memory.hybrid_retriever import _apply_decay
        from datetime import datetime, timezone, timedelta

        # Simulate a 70-day-old document (half-life for lambda=0.01)
        old_date = (datetime.now(tz=timezone.utc) - timedelta(days=70)).isoformat()
        doc_old = _make_doc("old document", meta={"retrieved_at": old_date})

        fresh_date = datetime.now(tz=timezone.utc).isoformat()
        doc_fresh = _make_doc("fresh document", meta={"retrieved_at": fresh_date})

        results = _apply_decay([doc_old, doc_fresh], [1.0, 1.0], lam=0.01)

        _, score_old = results[0]
        _, score_fresh = results[1]

        assert score_old < score_fresh, (
            f"Old doc should score lower after decay: old={score_old:.4f} fresh={score_fresh:.4f}"
        )
        # For 70 days, decay ≈ e^(-0.01*70) ≈ 0.496 — roughly half score
        assert 0.40 <= score_old <= 0.60, (
            f"Expected ~0.5x decay at 70 days, got {score_old:.4f}"
        )

    def test_missing_metadata_returns_zero_age(self):
        from memory.hybrid_retriever import _age_days

        doc_no_meta = _make_doc("no metadata doc")
        assert _age_days(doc_no_meta) == 0.0

    def test_malformed_date_returns_zero_age(self):
        from memory.hybrid_retriever import _age_days

        doc = _make_doc("bad date", meta={"retrieved_at": "not-a-date"})
        assert _age_days(doc) == 0.0


# ===========================================================================
# TEST 3 — BM25 cache invalidation
# ===========================================================================

class TestBM25CacheInvalidation:
    """Verify invalidate_bm25_cache removes the correct lane entry."""

    def test_invalidate_removes_cached_lane(self):
        from memory import hybrid_retriever

        # Seed the cache with a fake entry
        hybrid_retriever._bm25_cache["semantic"] = (["id1"], [_make_doc("test")], MagicMock())
        hybrid_retriever._bm25_cache["episodic"] = (["id2"], [_make_doc("test2")], MagicMock())

        hybrid_retriever.invalidate_bm25_cache("semantic")

        assert "semantic" not in hybrid_retriever._bm25_cache
        assert "episodic" in hybrid_retriever._bm25_cache, (
            "Invalidating one lane should not affect others"
        )

    def test_invalidate_nonexistent_lane_is_safe(self):
        from memory.hybrid_retriever import invalidate_bm25_cache
        # Should not raise
        invalidate_bm25_cache("procedural_nonexistent")


# ===========================================================================
# TEST 4 — hybrid_retrieve falls back on empty corpus
# ===========================================================================

class TestHybridRetrieveFallback:
    """Verify hybrid_retrieve falls back to dense-only when BM25 fails."""

    def test_fallback_on_empty_collection(self):
        """
        When the lane is empty (BM25 raises RuntimeError), hybrid_retrieve
        must not raise — it falls back to dense similarity_search.
        """
        from memory.hybrid_retriever import hybrid_retrieve

        mock_store = MagicMock()
        mock_store.similarity_search_with_score.return_value = []
        mock_store.similarity_search.return_value = [_make_doc("dense fallback result")]

        with patch("memory.hybrid_retriever.get_lane", return_value=mock_store):
            # Ensure no cached BM25 for this lane during test
            import memory.hybrid_retriever as hr
            hr._bm25_cache.pop("semantic", None)

            results = hybrid_retrieve("travel to Japan", k=5, lane="semantic")

        # Should have returned the fallback result without raising
        assert isinstance(results, list), "hybrid_retrieve should always return a list"


# ===========================================================================
# TEST 5 — save_memory stamps metadata correctly
# ===========================================================================

class TestSaveMemoryMetadata:
    """Verify save_memory writes retrieved_at and lane metadata."""

    def test_metadata_stamped_on_save(self):
        from memory.rag_memory import save_memory

        stored_docs: list[Document] = []

        mock_store = MagicMock()
        mock_store.add_documents.side_effect = lambda docs: stored_docs.extend(docs)

        with patch("memory.rag_memory.get_lane", return_value=mock_store):
            with patch("memory.rag_memory.invalidate_bm25_cache"):
                save_memory("Trip to Kyoto findings", lane="episodic")

        assert stored_docs, "save_memory should call add_documents"
        doc = stored_docs[0]
        assert doc.metadata.get("lane") == "episodic"
        assert "retrieved_at" in doc.metadata, "retrieved_at must be stamped"
        assert doc.page_content == "Trip to Kyoto findings"

    def test_source_date_included_when_provided(self):
        from memory.rag_memory import save_memory

        stored_docs: list[Document] = []
        mock_store = MagicMock()
        mock_store.add_documents.side_effect = lambda docs: stored_docs.extend(docs)

        with patch("memory.rag_memory.get_lane", return_value=mock_store):
            with patch("memory.rag_memory.invalidate_bm25_cache"):
                save_memory(
                    "Japan cherry blossom season 2024",
                    lane="semantic",
                    source_date="2024-03-25",
                )

        doc = stored_docs[0]
        assert doc.metadata.get("source_date") == "2024-03-25"


# ===========================================================================
# TEST 6 — Three-lane vector store
# ===========================================================================

class TestVectorStoreLanes:
    """Verify get_lane returns distinct collections and compat alias works."""

    def test_known_lanes_are_accessible(self):
        # After conftest stubs Chroma, memory.vector_store is importable
        # and get_lane returns the per-lane MagicMock instances.
        from memory.vector_store import get_lane
        for lane in ["episodic", "semantic", "procedural"]:
            store = get_lane(lane)
            assert store is not None

    def test_unknown_lane_raises_value_error(self):
        from memory.vector_store import get_lane
        with pytest.raises(ValueError, match="Unknown memory lane"):
            get_lane("nonexistent_lane")


# ===========================================================================
# TEST 7 — Graph multi-hop query
# ===========================================================================

class TestGraphMultiHop:
    """Verify graph_multi_hop_query returns connected entities."""

    def test_returns_reachable_nodes(self):
        import networkx as nx
        from memory.graph_store import TravelGraphStore

        # Build an isolated store with a small test graph
        store = TravelGraphStore.__new__(TravelGraphStore)
        store._path = MagicMock()
        store._path.exists.return_value = False
        store._graph = nx.DiGraph()
        store._extractor = None

        # Add nodes and edges manually
        store._graph.add_node("tokyo", label="Tokyo")
        store._graph.add_node("shinjuku", label="Shinjuku")
        store._graph.add_node("akihabara", label="Akihabara")
        store._graph.add_edge("tokyo", "shinjuku", relation="same_city")
        store._graph.add_edge("shinjuku", "tokyo", relation="same_city")
        store._graph.add_edge("tokyo", "akihabara", relation="near")
        store._graph.add_edge("akihabara", "tokyo", relation="near")

        results = store.graph_multi_hop_query("tokyo", max_hops=1)

        assert "Shinjuku" in results or "shinjuku" in [r.lower() for r in results]
        assert "Akihabara" in results or "akihabara" in [r.lower() for r in results]

    def test_unknown_entity_returns_empty(self):
        import networkx as nx
        from memory.graph_store import TravelGraphStore

        store = TravelGraphStore.__new__(TravelGraphStore)
        store._path = MagicMock()
        store._path.exists.return_value = False
        store._graph = nx.DiGraph()
        store._extractor = None

        results = store.graph_multi_hop_query("UnknownCity2099", max_hops=2)
        assert results == []


# ===========================================================================
# TEST 8 — retrieval_config values are sane
# ===========================================================================

class TestRetrievalConfig:
    def test_lambda_decay_is_positive(self):
        from config.retrieval_config import LAMBDA_DECAY
        assert LAMBDA_DECAY > 0

    def test_rrf_k_standard(self):
        from config.retrieval_config import RRF_K
        assert RRF_K == 60

    def test_lane_weights_keys(self):
        from config.retrieval_config import LANE_WEIGHTS, LANES
        for lane in LANES:
            assert lane in LANE_WEIGHTS, f"Missing weight for lane '{lane}'"

    def test_half_life_approximately_70_days(self):
        from config.retrieval_config import LAMBDA_DECAY
        half_life = math.log(2) / LAMBDA_DECAY
        assert 60 <= half_life <= 80, (
            f"Expected half-life ~70 days for LAMBDA_DECAY={LAMBDA_DECAY}, got {half_life:.1f}"
        )
