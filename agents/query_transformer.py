"""
agents/query_transformer.py
----------------------------
Query Transformation Agent for Vazhikaatti_AI.
Generates system-optimized query variants (Semantic, BM25, Web, Graph, Memory) from RetrievalTasks.
"""

from __future__ import annotations

import re
from typing import Any, Union
from pydantic import BaseModel, Field

from schemas.state import RetrievalTask


class QueryVariant(BaseModel):
    """Structured query object for a specific target retrieval backend."""
    target_system: str = Field(description="Target backend: 'semantic' | 'bm25' | 'web' | 'graph' | 'memory'")
    query_text: str = Field(description="Optimized query string")
    reasoning: str = Field(default="", description="Rationale for query transformation")


class TransformedQueries(BaseModel):
    """Container holding system-specific transformed query variants for a RetrievalTask."""
    original_query: str
    task_id: str = "task-01"
    semantic_query: QueryVariant
    bm25_query: QueryVariant
    web_query: QueryVariant
    graph_query: QueryVariant
    memory_query: QueryVariant
    variants: list[QueryVariant] = Field(default_factory=list)

    def get_variant_for_system(self, target_system: str) -> QueryVariant:
        """Returns the specific QueryVariant matching target_system or fallback to semantic."""
        sys_clean = target_system.lower().strip()
        if sys_clean in ("semantic", "vector", "dense", "hybrid"):
            return self.semantic_query
        elif sys_clean == "bm25":
            return self.bm25_query
        elif sys_clean in ("web", "news"):
            return self.web_query
        elif sys_clean == "graph":
            return self.graph_query
        elif sys_clean in ("memory", "episodic", "procedural"):
            return self.memory_query

        for v in self.variants:
            if v.target_system.lower() == sys_clean:
                return v
        return self.semantic_query


class QueryExpansions(BaseModel):
    """Legacy container for backward compatibility."""
    original_query: str
    semantic_query: str = Field(description="Optimized for dense vector embedding search")
    keyword_query: str = Field(description="Optimized for BM25 keyword matching")
    web_query: str = Field(description="Optimized for external web search engines")
    graph_query: str = Field(description="Extracted key proper noun entity for graph multi-hop lookup")


# Stopwords set for BM25 extraction (supports English common words while preserving proper nouns/multilingual terms)
STOPWORDS = {
    "a", "an", "the", "in", "on", "at", "for", "to", "of", "and", "or", "is", "are", "was",
    "were", "be", "been", "being", "have", "has", "had", "do", "does", "did", "how", "what",
    "where", "when", "why", "which", "who", "whom", "this", "that", "these", "those", "my",
    "your", "his", "her", "its", "our", "their", "me", "him", "us", "them", "can", "could",
    "would", "should", "will", "shall", "may", "might", "must", "with", "by", "from", "about",
    "into", "through", "during", "before", "after", "above", "below", "up", "down", "out",
    "off", "over", "under", "again", "further", "then", "once"
}


def _extract_multilingual_tokens(text: str) -> list[str]:
    """Extracts words/tokens preserving non-ASCII multilingual characters (e.g. Japanese, Tamil, Hindi)."""
    # Matches words including non-ASCII letters
    return [w for w in re.findall(r"\w+", text) if w.lower() not in STOPWORDS]


def transform_retrieval_task(
    task_or_query: Union[RetrievalTask, str, dict[str, Any]],
) -> TransformedQueries:
    """
    Receives a RetrievalTask (or raw query string) and generates optimized query variants
    for semantic/vector, BM25, web, graph, and memory systems.

    Preserves user intent, avoids entity hallucination, keeps queries concise, and supports multilingual input.
    """
    if isinstance(task_or_query, RetrievalTask):
        task_id = task_or_query.task_id
        raw_query = task_or_query.query or task_or_query.question
    elif isinstance(task_or_query, dict):
        task_id = task_or_query.get("task_id", "task-01")
        raw_query = task_or_query.get("query") or task_or_query.get("question") or "General travel inquiry"
    else:
        task_id = "task-01"
        raw_query = str(task_or_query)

    clean_q = raw_query.strip()

    # Synchronous cache check via in-memory or async loop check
    try:
        from services.cache import rag_cache, CacheKeyGenerator
        key = CacheKeyGenerator.generate_key(namespace="query_transform", query=clean_q)
        cached_data = rag_cache._fallback_store.get(key)
        if cached_data:
            return TransformedQueries(**cached_data)
    except Exception:
        pass
    q_low = clean_q.lower()
    tokens = _extract_multilingual_tokens(clean_q)

    # 1. Semantic / Vector Query: Natural language sentence rich in conceptual context
    if "food" in q_low or "restaurant" in q_low:
        sem_q = f"{clean_q} destinations restaurants culinary experiences near major attractions"
    elif "weather" in q_low or "climate" in q_low:
        sem_q = f"{clean_q} climate seasonal temperature forecast guidelines"
    else:
        sem_q = f"{clean_q} highlights travel destinations itinerary attractions guide"
    semantic_variant = QueryVariant(
        target_system="semantic",
        query_text=sem_q,
        reasoning="Enriched with intent concepts for dense vector similarity search",
    )

    # 2. BM25 Lexical Query: Concise keywords without noise words
    bm25_text = " ".join(tokens) if tokens else clean_q
    bm25_variant = QueryVariant(
        target_system="bm25",
        query_text=bm25_text,
        reasoning="Stripped of stopwords to focus on high-IDF sparse keywords",
    )

    # 3. Web Search Query: Targeted search engine query with fresh temporal context
    if not any(t in q_low for t in ["current", "2026", "2025", "latest", "recent"]):
        web_q = f"{clean_q} current"
    else:
        web_q = clean_q
    web_variant = QueryVariant(
        target_system="web",
        query_text=web_q,
        reasoning="Optimized for real-time web search engines",
    )

    # 4. Graph / Entity Query: Format "Entity -> relation -> Target" or Proper Noun entity
    entities = [t for t in tokens if t[0].isupper()] if any(t[0].isupper() for t in tokens) else tokens
    primary_entity = entities[0] if entities else "Destination"

    if "food" in q_low or "place" in q_low or "restaurant" in q_low:
        graph_q = f"{primary_entity} attraction -> nearby -> restaurant"
    elif "transport" in q_low or "station" in q_low:
        graph_q = f"{primary_entity} transport -> connects_to -> destination"
    else:
        graph_q = f"{primary_entity} destination -> near -> attractions"

    graph_variant = QueryVariant(
        target_system="graph",
        query_text=graph_q,
        reasoning="Structured relationship path for knowledge graph multi-hop lookup",
    )

    # 5. Memory Query: Targeted at user preferences and session history
    memory_q = f"{clean_q} user preferences memory"
    memory_variant = QueryVariant(
        target_system="memory",
        query_text=memory_q,
        reasoning="Targeted search query for user profile memory lanes",
    )

    all_variants = [semantic_variant, bm25_variant, web_variant, graph_variant, memory_variant]

    res = TransformedQueries(
        original_query=clean_q,
        task_id=task_id,
        semantic_query=semantic_variant,
        bm25_query=bm25_variant,
        web_query=web_variant,
        graph_query=graph_variant,
        memory_query=memory_variant,
        variants=all_variants,
    )

    try:
        from services.cache import rag_cache, CacheKeyGenerator
        key = CacheKeyGenerator.generate_key(namespace="query_transform", query=clean_q)
        rag_cache._fallback_store.set(key, res.model_dump() if hasattr(res, "model_dump") else res.dict(), ttl=86400)
    except Exception:
        pass

    return res


def transform_query(query: str) -> QueryExpansions:
    """
    Legacy wrapper for backward compatibility.
    """
    res = transform_retrieval_task(query)
    return QueryExpansions(
        original_query=res.original_query,
        semantic_query=res.semantic_query.query_text,
        keyword_query=res.bm25_query.query_text,
        web_query=res.web_query.query_text,
        graph_query=res.graph_query.query_text,
    )

