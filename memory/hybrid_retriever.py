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
from pydantic import BaseModel, Field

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
# Agentic RAG Models & Structured Output
# ---------------------------------------------------------------------------

class RetrievedChunk(BaseModel):
    document_id: str
    chunk_id: str
    content: str
    score: float
    dense_score: float = 0.0
    sparse_score: float = 0.0
    rrf_score: float = 0.0
    rerank_score: float = 0.0
    freshness_score: float = 1.0
    final_score: float = 0.0
    source: str = "vector_store"
    source_type: str = "chroma_db"
    source_date: Optional[str] = None
    retrieved_at: str = Field(default_factory=lambda: datetime.now(tz=timezone.utc).isoformat())
    metadata: dict[str, Any] = Field(default_factory=dict)


class RetrievalDiagnostics(BaseModel):
    dense_candidates_count: int = 0
    bm25_candidates_count: int = 0
    fused_candidates_count: int = 0
    reranked_count: int = 0
    filtered_count: int = 0
    latency_ms: float = 0.0
    strategy: str = "hybrid"
    warnings: list[str] = Field(default_factory=list)


class AgenticRetrievalResult(BaseModel):
    query: str
    task_id: Optional[str] = None
    chunks: list[RetrievedChunk] = Field(default_factory=list)
    diagnostics: RetrievalDiagnostics = Field(default_factory=RetrievalDiagnostics)
    total_found: int = 0
    executed_strategy: str = "hybrid"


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


def agentic_hybrid_retrieve(
    task_or_query: Any = None,
    query: str = "",
    top_k: int = RERANK_TOP_K,
    lane: str = "semantic",
    strategy: str = "hybrid",
    metadata_filter: dict[str, Any] | None = None,
    source_type_filter: list[str] | None = None,
    required_freshness: str = "any",
    min_score: float = 0.0,
) -> AgenticRetrievalResult:
    """
    Agentic RAG hybrid retrieval returning structured AgenticRetrievalResult with 15 chunk attributes.
    Supports RetrievalTask input, configurable strategies, metadata/source filtering, min_score threshold,
    diagnostics, and provenance tracking.
    """
    import time
    from schemas.state import RetrievalTask

    t0 = time.time()
    task_id = None
    input_item = query if query else task_or_query
    if isinstance(input_item, RetrievalTask):
        query_text = input_item.query or getattr(input_item, "question", "") or getattr(input_item, "description", "")
        task_id = input_item.task_id
        top_k = getattr(input_item, "max_results", top_k) or top_k
    elif isinstance(input_item, dict):
        query_text = input_item.get("query") or input_item.get("question") or ""
        task_id = input_item.get("task_id")
    else:
        query_text = str(input_item or "")
    diagnostics = RetrievalDiagnostics(strategy=strategy)

    # Distributed Cache Check
    try:
        from services.cache import rag_cache, CacheKeyGenerator, CachePolicyManager
        policy = CachePolicyManager()
        if policy.is_safe_to_cache(query_text, required_freshness, namespace="hybrid"):
            key = CacheKeyGenerator.generate_key(
                namespace="hybrid",
                query=query_text,
                retrieval_strategy=strategy,
                filters=metadata_filter,
                top_k=top_k,
                freshness_requirements=required_freshness,
            )
            cached = rag_cache._fallback_store.get(key)
            if cached:
                return AgenticRetrievalResult(**cached)
    except Exception:
        pass

    try:
        store = get_lane(lane)
        dense_pairs = store.similarity_search_with_score(query_text, k=HYBRID_TOP_N)
        dense_ranked = sorted(dense_pairs, key=lambda x: x[1])
        diagnostics.dense_candidates_count = len(dense_ranked)
    except Exception as exc:
        diagnostics.warnings.append(f"Dense search failed: {exc}")
        dense_ranked = []

    try:
        _ids, all_docs, bm25 = _get_bm25(lane)
        bm25_scores = bm25.get_scores(query_text.lower().split()).tolist()
        bm25_pairs = sorted(zip(all_docs, bm25_scores), key=lambda x: x[1], reverse=True)[:HYBRID_TOP_N]
        diagnostics.bm25_candidates_count = len(bm25_pairs)
    except Exception as exc:
        diagnostics.warnings.append(f"BM25 search failed: {exc}")
        bm25_pairs = []

    # Strategy execution
    if strategy == "dense_only" or not bm25_pairs:
        candidates = [doc for doc, _ in dense_ranked[:HYBRID_TOP_N]]
    elif strategy == "bm25_only":
        candidates = [doc for doc, _ in bm25_pairs[:HYBRID_TOP_N]]
    else:
        candidates = _rrf_fuse(dense_ranked, bm25_pairs, k=RRF_K, top_n=HYBRID_TOP_N)

    diagnostics.fused_candidates_count = len(candidates)

    if not candidates:
        diagnostics.latency_ms = (time.time() - t0) * 1000.0
        return AgenticRetrievalResult(
            query=query_text,
            task_id=task_id,
            chunks=[],
            diagnostics=diagnostics,
            total_found=0,
            executed_strategy=strategy,
        )

    # Reranking
    ce = _get_cross_encoder()
    if ce is not None:
        try:
            pairs = [(query_text, doc.page_content) for doc in candidates]
            ce_scores = ce.predict(pairs).tolist()
        except Exception as exc:
            diagnostics.warnings.append(f"Cross-encoder failed: {exc}")
            ce_scores = list(range(len(candidates), 0, -1))
    else:
        ce_scores = list(range(len(candidates), 0, -1))

    diagnostics.reranked_count = len(ce_scores)

    # Build RetrievedChunk models with all 15 fields
    now_iso = datetime.now(tz=timezone.utc).isoformat()
    chunks: list[RetrievedChunk] = []

    import hashlib
    for i, (doc, rerank_sc) in enumerate(zip(candidates, ce_scores)):
        content = doc.page_content
        meta = doc.metadata or {}
        doc_id = str(meta.get("document_id") or meta.get("source_id") or f"doc-{i+1}")
        chunk_id = str(meta.get("chunk_id") or f"chk-{hashlib.md5(content.encode()).hexdigest()[:8]}")

        dense_sc = 1.0 / (1.0 + (dense_ranked[i][1] if i < len(dense_ranked) else 1.0))
        sparse_sc = float(bm25_pairs[i][1]) if i < len(bm25_pairs) else 0.0
        rrf_sc = 1.0 / (RRF_K + i + 1)
        fresh_sc = math.exp(-LAMBDA_DECAY * _age_days(doc)) if lane == "semantic" else 1.0
        final_sc = round(rerank_sc * fresh_sc, 4)

        # Filtering
        if final_sc < min_score:
            continue

        if metadata_filter:
            mismatch = False
            for fk, fv in metadata_filter.items():
                if meta.get(fk) != fv:
                    mismatch = True
                    break
            if mismatch:
                continue

        src_type = str(meta.get("source_type") or meta.get("lane") or "vector_store")
        if source_type_filter and src_type not in source_type_filter:
            continue

        chunk = RetrievedChunk(
            document_id=doc_id,
            chunk_id=chunk_id,
            content=content,
            score=final_sc,
            dense_score=round(dense_sc, 4),
            sparse_score=round(sparse_sc, 4),
            rrf_score=round(rrf_sc, 4),
            rerank_score=round(float(rerank_sc), 4),
            freshness_score=round(fresh_sc, 4),
            final_score=final_sc,
            source=str(meta.get("source") or meta.get("url") or "chroma_vector_db"),
            source_type=src_type,
            source_date=meta.get("source_date"),
            retrieved_at=meta.get("retrieved_at") or now_iso,
            metadata=meta,
        )
        chunks.append(chunk)

    # Deduplicate by content prefix
    seen_content = set()
    deduped_chunks = []
    for c in chunks:
        key = c.content[:200].strip()
        if key not in seen_content:
            seen_content.add(key)
            deduped_chunks.append(c)

    deduped_chunks.sort(key=lambda x: x.final_score, reverse=True)
    final_chunks = deduped_chunks[:top_k]

    diagnostics.filtered_count = len(final_chunks)
    diagnostics.latency_ms = round((time.time() - t0) * 1000.0, 2)

    res = AgenticRetrievalResult(
        query=query_text,
        task_id=task_id,
        chunks=final_chunks,
        diagnostics=diagnostics,
        total_found=len(final_chunks),
        executed_strategy=strategy,
    )

    try:
        from services.cache import rag_cache, CacheKeyGenerator, CachePolicyManager
        policy = CachePolicyManager()
        ttl = policy.get_ttl_seconds("hybrid", query_text, required_freshness)
        if ttl > 0:
            key = CacheKeyGenerator.generate_key(
                namespace="hybrid",
                query=query_text,
                retrieval_strategy=strategy,
                filters=metadata_filter,
                top_k=top_k,
                freshness_requirements=required_freshness,
            )
            rag_cache._fallback_store.set(key, res.model_dump() if hasattr(res, "model_dump") else res.dict(), ttl=ttl)
    except Exception:
        pass

    return res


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


