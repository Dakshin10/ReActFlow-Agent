"""
memory/vector_store.py
----------------------
Three-lane ChromaDB collections: episodic | semantic | procedural.

Backward-compat alias `vector_store` points to the "semantic" lane so
react_agent.py and any other existing call sites are unaffected.
"""

from langchain_chroma import Chroma
from langchain_huggingface import HuggingFaceEmbeddings

from config.retrieval_config import (
    EMBEDDING_MODEL,
    CHROMA_PERSIST_DIR,
    LANES,
)

# ---------------------------------------------------
# SHARED EMBEDDINGS (one model instance for all lanes)
# ---------------------------------------------------

embeddings = HuggingFaceEmbeddings(model_name=EMBEDDING_MODEL)

# ---------------------------------------------------
# THREE-LANE COLLECTIONS
# ---------------------------------------------------

_lane_stores: dict[str, Chroma] = {
    lane: Chroma(
        collection_name=f"travel_{lane}",
        embedding_function=embeddings,
        persist_directory=CHROMA_PERSIST_DIR,
    )
    for lane in LANES
}


def get_lane(lane: str) -> Chroma:
    """
    Return the Chroma collection for a given lane name.

    Args:
        lane: One of "episodic", "semantic", "procedural".

    Raises:
        ValueError: if the lane name is not recognised.
    """
    if lane not in _lane_stores:
        raise ValueError(
            f"Unknown memory lane '{lane}'. Must be one of: {LANES}"
        )
    return _lane_stores[lane]


# ---------------------------------------------------
# BACKWARD-COMPAT ALIAS
# ---------------------------------------------------
# Previously the codebase used `from memory.vector_store import vector_store`.
# The alias keeps react_agent.py / memory_manager.py / any external code working
# without modification.

vector_store = _lane_stores["semantic"]