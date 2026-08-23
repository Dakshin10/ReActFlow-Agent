"""
memory/hybrid_retriever.py
--------------------------
Hybrid retrieval pipeline:

  Stage 1  Dense retrieval (ChromaDB cosine similarity)
  Stage 2  BM25 sparse retrieval (rank_bm25.BM25Okapi)
  Stage 3  Reciprocal Rank Fusion (RRF, k=60)
  Stage 4  Cross-encoder reranking (ms-marco-MiniLM-L-6-v2)
  Stage 5  Freshness decay (semantic lane only, exponential)

Exposes a single public function:

    hybrid_retrieve(query, k=5, lane="semantic") -> list[Document]

Falls back to dense-only silently if BM25 index cannot be built
(empty collection, cold start, etc.).
"""

from __future__ import annotations

import logging
import math
import warnings
from datetime import datetime, timezone
from typing import Any, Optional

from langchain_core.documents import Document

from config.retrieval_config import (
    HYBRID_TOP_N,
    LAMBDA_DECAY,
    RERANK_TOP_K,
    RRF_K,
    CROSS_ENCODER_MODEL,
)
from memory.vector_store import get_lane

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Lazy-loaded cross-encoder (avoids loading the model until first call)
# ---------------------------------------------------------------------------

_cross_encoder: Optional[object] = None


def _get_cross_encoder():
    global _cross_encoder
    if _cross_encoder is None:
        try:
            from sentence_transformers import CrossEncoder
            _cross_encoder = CrossEncoder(CROSS_ENCODER_MODEL)
            logger.info("[hybrid_retriever] Cross-encoder loaded: %s", CROSS_ENCODER_MODEL)
        except Exception as exc:
            warnings.warn(
                f"[hybrid_retriever] Could not load cross-encoder ({exc}). "
                "Reranking will be skipped; RRF order will be used directly."
            )
    return _cross_encoder


# ---------------------------------------------------------------------------
# BM25 index cache: { lane -> (corpus_ids, BM25Okapi) }
# Invalidated externally by calling `invalidate_bm25_cache(lane)` after
# a new document is added to that lane.
# ---------------------------------------------------------------------------

_bm25_cache: dict[str, tuple[list[str], list[Document], object]] = {}


def invalidate_bm25_cache(lane: str) -> None:
    """Called by rag_memory.save_memory() after adding a document."""
    _bm25_cache.pop(lane, None)


def _get_bm25(lane: str):
    """
    Build (or return cached) BM25 index for the given lane.

    Returns (doc_ids, documents, BM25Okapi) or raises if corpus is empty.
    """
    if lane in _bm25_cache:
        return _bm25_cache[lane]

    from rank_bm25 import BM25Okapi

    store = get_lane(lane)

    # Fetch all documents from the collection via the underlying Chroma client
    try:
        raw = store._collection.get(include=["documents", "metadatas"])
    except Exception as exc:
        raise RuntimeError(f"Cannot fetch corpus from lane '{lane}': {exc}") from exc

    doc_texts = raw.get("documents") or []
    metadatas = raw.get("metadatas") or []
    ids = raw.get("ids") or []

    if not doc_texts:
        raise RuntimeError(f"BM25 index empty for lane '{lane}' — no documents stored yet.")

    # Reconstruct Document objects for later retrieval
    documents = [
        Document(page_content=text, metadata=meta or {})
        for text, meta in zip(doc_texts, metadatas)
    ]

    tokenized_corpus = [doc.page_content.lower().split() for doc in documents]
    bm25 = BM25Okapi(tokenized_corpus)

    _bm25_cache[lane] = (ids, documents, bm25)
    return ids, documents, bm25


# ---------------------------------------------------------------------------
# RRF fusion helper
# ---------------------------------------------------------------------------

def _rrf_fuse(
    dense_docs: list[tuple[Document, float]],
    bm25_docs: list[tuple[Document, float]],
    k: int = RRF_K,
    top_n: int = HYBRID_TOP_N,
) -> list[Document]:
    """
    Reciprocal Rank Fusion over two ranked lists.

    Args:
        dense_docs: List of (Document, dense_score) sorted best-first.
        bm25_docs:  List of (Document, bm25_score) sorted best-first.
        k:          RRF constant (default 60).
        top_n:      Number of candidates to return.

    Returns:
        Fused + re-ranked list of Documents (no scores).
    """
    scores: dict[str, float] = {}
    doc_map: dict[str, Document] = {}

    def _key(doc: Document) -> str:
        # Use first 200 chars of content as a dedup key
        return doc.page_content[:200]

    for rank, (doc, _) in enumerate(dense_docs):
        key = _key(doc)
        scores[key] = scores.get(key, 0.0) + 1.0 / (k + rank + 1)
        doc_map[key] = doc

    for rank, (doc, _) in enumerate(bm25_docs):
        key = _key(doc)
        scores[key] = scores.get(key, 0.0) + 1.0 / (k + rank + 1)
        doc_map[key] = doc

    sorted_keys = sorted(scores, key=lambda x: scores[x], reverse=True)
    return [doc_map[k] for k in sorted_keys[:top_n]]


# ---------------------------------------------------------------------------
# Freshness decay
# ---------------------------------------------------------------------------

def _age_days(doc: Document) -> float:
    """Return document age in days from its metadata, or 0 if unknown."""
    meta = doc.metadata or {}
    ts_str = meta.get("source_date") or meta.get("retrieved_at")
    if not ts_str:
        return 0.0
    try:
        ts = datetime.fromisoformat(str(ts_str))
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=timezone.utc)
        now = datetime.now(tz=timezone.utc)
        return max((now - ts).total_seconds() / 86400.0, 0.0)
    except Exception:
        return 0.0


def _apply_decay(docs: list[Document], scores: list[float], lam: float = LAMBDA_DECAY) -> list[tuple[Document, float]]:
    """Apply exp(-λ * age_days) decay multiplier to each score."""
    result = []
    for doc, score in zip(docs, scores):
        age = _age_days(doc)
        decayed = score * math.exp(-lam * age)
        result.append((doc, decayed))
    return result


# ---------------------------------------------------------------------------
# Core hybrid pipeline
# ---------------------------------------------------------------------------

def _hybrid_retrieve_internal(
    query: str,
    k: int = RERANK_TOP_K,
    lane: str = "semantic",
) -> list[Document]:
    store = get_lane(lane)

    # Stage 1 — Dense retrieval
    dense_results: list[tuple[Document, float]] = store.similarity_search_with_score(
        query, k=HYBRID_TOP_N
    )
    # Chroma returns (doc, distance) — lower = better. Invert for ranking.
    dense_results_ranked = sorted(dense_results, key=lambda x: x[1])

    # Stage 2 — BM25 sparse retrieval
    try:
        _ids, all_docs, bm25 = _get_bm25(lane)
        tokenized_query = query.lower().split()
        bm25_scores_raw = bm25.get_scores(tokenized_query)
        # Pair docs with scores, sort descending
        bm25_pairs = sorted(
            zip(all_docs, bm25_scores_raw.tolist()),
            key=lambda x: x[1],
            reverse=True,
        )[:HYBRID_TOP_N]
        bm25_available = True
    except RuntimeError as exc:
        warnings.warn(f"[hybrid_retriever] BM25 unavailable ({exc}); using dense-only.")
        bm25_pairs = []
        bm25_available = False

    # Stage 3 — RRF fusion
    if bm25_available and bm25_pairs:
        candidates = _rrf_fuse(dense_results_ranked, bm25_pairs, k=RRF_K, top_n=HYBRID_TOP_N)
    else:
        # Dense-only fallback: just take top docs from dense
        candidates = [doc for doc, _ in dense_results_ranked[:HYBRID_TOP_N]]

    if not candidates:
        return []

    # Stage 4 — Cross-encoder reranking
    ce = _get_cross_encoder()
    if ce is not None:
        try:
            pairs = [(query, doc.page_content) for doc in candidates]
            ce_scores: list[float] = ce.predict(pairs).tolist()
        except Exception as exc:
            warnings.warn(f"[hybrid_retriever] Cross-encoder scoring failed ({exc}); using RRF order.")
            ce_scores = list(range(len(candidates), 0, -1))  # fallback rank
    else:
        ce_scores = list(range(len(candidates), 0, -1))

    # Stage 5 — Freshness decay (semantic lane only)
    if lane == "semantic":
        docs_with_scores = _apply_decay(candidates, ce_scores)
    else:
        docs_with_scores = list(zip(candidates, ce_scores))

    # Sort by final score descending, return top-k
    docs_with_scores.sort(key=lambda x: x[1], reverse=True)
    return [doc for doc, _ in docs_with_scores[:k]]


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def hybrid_retrieve(
    query: str,
    k: int = RERANK_TOP_K,
    lane: str = "semantic",
) -> list[Document]:
    """
    Hybrid retrieval: BM25 + dense → RRF fusion → cross-encoder reranking
    → optional freshness decay (semantic lane only).

    Falls back to dense-only similarity_search if anything in the hybrid
    pipeline fails, so the pipeline never crashes.

    Args:
        query: Natural-language search query.
        k:     Number of final documents to return (default 5).
        lane:  Memory lane: "episodic" | "semantic" | "procedural".

    Returns:
        List of up to k LangChain Document objects.
    """
    try:
        return _hybrid_retrieve_internal(query, k=k, lane=lane)
    except Exception as exc:
        warnings.warn(
            f"[hybrid_retriever] Hybrid pipeline failed ({exc}); "
            f"falling back to dense-only for lane='{lane}'."
        )
        try:
            return get_lane(lane).similarity_search(query, k=k)
        except Exception as fallback_exc:
            logger.error(
                "[hybrid_retriever] Dense fallback also failed: %s", fallback_exc
            )
            return []


# ---------------------------------------------------------------------------
# Phase 14: Filter-aware activity retrieval
# ---------------------------------------------------------------------------

def filter_activities(
    candidates: list[Any],
    profile: Any,
) -> list[Any]:
    """
    Applies profile's hard constraints (excludes non-matching candidates)
    and soft preferences (ranks matching candidates higher without excluding).

    Rules:
    - An unknown/None tag MUST NEVER cause silent exclusion.
      Only candidates with an explicit False tag matching a hard constraint are excluded.
    - Soft preferences apply boost scores rather than filtering out items.
    """
    if not candidates:
        return []

    hard = getattr(profile, "hard_constraints", {}) or {}
    soft = getattr(profile, "soft_preferences", {}) or {}
    acc_needs = getattr(profile, "accessibility_needs", []) or []
    diet_constraints = getattr(profile, "dietary_constraints", []) or []

    # Combine explicit profile lists into hard/soft dictionaries if needed
    hard_acc = "accessibility" in hard or "wheelchair" in hard or bool(acc_needs)
    hard_dietary = hard.get("dietary", []) or diet_constraints

    soft_family = soft.get("family_friendly") or getattr(profile, "travel_style", "") == "family"
    soft_lgbtq = soft.get("lgbtqia_friendly", False)
    soft_work = soft.get("work_friendly", False)

    filtered = []
    scored_items = []

    for c in candidates:
        # Extract tags object or dict
        tags = getattr(c, "activity_tags", None) or (c.get("activity_tags") if isinstance(c, dict) else None)
        if isinstance(tags, dict):
            acc_val = tags.get("accessibility_friendly")
            family_val = tags.get("family_friendly")
            lgbtq_val = tags.get("lgbtqia_friendly")
            work_val = tags.get("work_friendly")
            diet_val = tags.get("dietary_compatible", [])
        elif tags is not None:
            acc_val = getattr(tags, "accessibility_friendly", None)
            family_val = getattr(tags, "family_friendly", None)
            lgbtq_val = getattr(tags, "lgbtqia_friendly", None)
            work_val = getattr(tags, "work_friendly", None)
            diet_val = getattr(tags, "dietary_compatible", []) or []
        else:
            acc_val = family_val = lgbtq_val = work_val = None
            diet_val = []

        # --- HARD CONSTRAINT CHECK ---
        # Rule 1: Exclude ONLY IF tag is explicitly False. None (unknown) is preserved!
        if hard_acc and acc_val is False:
            logger.debug("[filter_activities] Excluded item due to hard accessibility constraint: %s", c)
            continue

        # Rule 2: Exclude if candidate specifies dietary list and fails hard dietary requirement
        if hard_dietary and diet_val:
            missing_hard = False
            for req in hard_dietary:
                if req.lower() not in [d.lower() for d in diet_val]:
                    missing_hard = True
                    break
            if missing_hard:
                logger.debug("[filter_activities] Excluded item due to hard dietary constraint: %s", c)
                continue

        # Item passed hard filters! Now compute soft boost.
        soft_boost = 0.0
        if soft_family and family_val is True:
            soft_boost += 0.2
        if soft_lgbtq and lgbtq_val is True:
            soft_boost += 0.2
        if soft_work and work_val is True:
            soft_boost += 0.2

        scored_items.append((c, soft_boost))

    # Sort candidates by soft boost descending
    scored_items.sort(key=lambda x: x[1], reverse=True)
    return [item for item, _ in scored_items]

