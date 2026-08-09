"""
memory/rag_memory.py
--------------------
Save and retrieve travel memory across the three-lane ChromaDB store.

Both functions accept an explicit `lane` argument (default "semantic")
so all existing call sites that don't pass a lane keep working identically.

save_memory() stamps every stored document with:
  - retrieved_at : ISO-8601 UTC ingestion timestamp
  - source_date  : optional explicit date (for news/data with known publication date)

retrieve_memory() delegates to the hybrid retriever (BM25+dense+rerank+decay).
Falls back to dense-only if hybrid pipeline is unavailable.
"""

from __future__ import annotations

from datetime import datetime, timezone

from langchain_core.documents import Document

from memory.vector_store import get_lane
from memory.hybrid_retriever import hybrid_retrieve, invalidate_bm25_cache

# ---------------------------------------------------------------------------
# SAVE MEMORY
# ---------------------------------------------------------------------------

def save_memory(
    text: str,
    lane: str = "semantic",
    source_date: str | None = None,
) -> None:
    """
    Persist a text document into the specified memory lane.

    Args:
        text:        Raw text content to store.
        lane:        Memory lane: "episodic" | "semantic" | "procedural".
                     Defaults to "semantic" for backward compatibility.
        source_date: Optional ISO-8601 date string indicating the original
                     publication/occurrence date of the information. If None,
                     the ingestion timestamp is used as the freshness anchor.
    """
    now_iso = datetime.now(tz=timezone.utc).isoformat()

    metadata: dict = {
        "retrieved_at": now_iso,
        "lane": lane,
    }
    if source_date:
        metadata["source_date"] = source_date

    document = Document(
        page_content=text,
        metadata=metadata,
    )

    store = get_lane(lane)
    store.add_documents([document])

    # Invalidate BM25 cache for this lane so the next retrieval gets the
    # fresh corpus including the newly added document.
    invalidate_bm25_cache(lane)


# ---------------------------------------------------------------------------
# RETRIEVE MEMORY
# ---------------------------------------------------------------------------

def retrieve_memory(
    query: str,
    lane: str = "semantic",
    k: int = 3,
) -> list[Document]:
    """
    Retrieve semantically relevant memories from the specified lane using
    hybrid retrieval (BM25 + dense RRF → cross-encoder reranking → decay).

    Falls back to dense similarity_search if the hybrid pipeline fails.

    Args:
        query: Natural-language search query.
        lane:  Memory lane to query: "episodic" | "semantic" | "procedural".
               Defaults to "semantic" for backward compatibility.
        k:     Number of documents to return.

    Returns:
        List of LangChain Document objects.
    """
    return hybrid_retrieve(query, k=k, lane=lane)