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
