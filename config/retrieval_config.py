"""
config/retrieval_config.py
--------------------------
Single source of truth for all hybrid-retrieval tunable parameters.
Adjust these values to tune retrieval quality vs. speed trade-offs.
"""

# -----------------------------------------------------------------------
# Freshness decay
# -----------------------------------------------------------------------
# Applied ONLY to the "semantic" lane (facts decay; patterns don't).
# score *= exp(-LAMBDA_DECAY * age_days)
# Default: lambda=0.01  → half-life ≈ 70 days
LAMBDA_DECAY: float = 0.01

# -----------------------------------------------------------------------
# Reciprocal Rank Fusion
# -----------------------------------------------------------------------
# Standard RRF constant: rrf_score = Σ 1 / (RRF_K + rank_i)
RRF_K: int = 60

# -----------------------------------------------------------------------
# Hybrid retrieval sizing
# -----------------------------------------------------------------------
# Number of candidates passed from RRF fusion into the cross-encoder
HYBRID_TOP_N: int = 20
# Final number of results returned to callers after reranking
RERANK_TOP_K: int = 5

# -----------------------------------------------------------------------
# Model identifiers
# -----------------------------------------------------------------------
# Cross-encoder for reranking — CPU-friendly, no GPU required
CROSS_ENCODER_MODEL: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"

# Dense embedding model (shared with vector_store)
EMBEDDING_MODEL: str = "sentence-transformers/all-MiniLM-L6-v2"

# Groq model for cheap graph entity extraction
GRAPH_EXTRACTION_MODEL: str = "llama-3.1-8b-instant"

# -----------------------------------------------------------------------
# Storage paths
# -----------------------------------------------------------------------
CHROMA_PERSIST_DIR: str = "./chroma_db"
GRAPH_PERSIST_PATH: str = "./graph_db/travel_graph.json"

# -----------------------------------------------------------------------
# Memory lanes
# -----------------------------------------------------------------------
LANES: list[str] = ["episodic", "semantic", "procedural"]

# Lane-aware retrieval weights for merged memory queries.
# Multiplied against the reranker score during cross-lane merging.
LANE_WEIGHTS: dict[str, float] = {
    "procedural": 1.5,   # structural patterns — highest priority
    "semantic":   1.2,   # accumulated destination facts
    "episodic":   1.0,   # session-local findings
}

# -----------------------------------------------------------------------
# Distributed Redis Cache Configuration
# -----------------------------------------------------------------------
import os

RAG_CACHE_ENABLED: bool = os.getenv("RAG_CACHE_ENABLED", "true").lower() in ("true", "1", "yes")
REDIS_URL: str = os.getenv("REDIS_URL", "redis://localhost:6379/0")
REDIS_TIMEOUT: float = float(os.getenv("REDIS_TIMEOUT", "0.5"))  # Max 500ms for cache lookup
RAG_INDEX_VERSION: str = os.getenv("RAG_INDEX_VERSION", "v1.0")

# -----------------------------------------------------------------------
# Graph Repository & Neo4j Configuration
# -----------------------------------------------------------------------
GRAPH_BACKEND: str = os.getenv("GRAPH_BACKEND", "networkx").lower()  # "networkx" | "neo4j"
NEO4J_URI: str = os.getenv("NEO4J_URI", "bolt://localhost:7687")
NEO4J_USER: str = os.getenv("NEO4J_USER", "neo4j")
NEO4J_PASSWORD: str = os.getenv("NEO4J_PASSWORD", "password")
NEO4J_DATABASE: str = os.getenv("NEO4J_DATABASE", "neo4j")


