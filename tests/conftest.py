"""
tests/conftest.py
-----------------
Session-scoped fixtures and sys.modules stubs that run BEFORE pytest
collects or imports any test module.

Problems solved:
1. memory/vector_store.py creates HuggingFaceEmbeddings + Chroma collections
   at MODULE IMPORT TIME — this would download models and open ChromaDB
   connections in every test run, even tests that only test pure logic.
2. Any transitive import of graph/workflow.py (via test_new_nodes.py) pulls in
   research_agent → tools/tavily_search, which requires live API keys.

Strategy:
  - Stub heavy modules in sys.modules BEFORE test modules are imported.
  - The stubs are MagicMock objects so attribute access and calls silently succeed.
  - Tests that explicitly need real behaviour (e.g. TestGraphMultiHop) work
    directly on the class without going through module-level singletons.
"""

from __future__ import annotations

import os
import sys
from unittest.mock import MagicMock

# ---------------------------------------------------------------------------
# 1. Ensure env vars are set before any langchain/groq code is evaluated
# ---------------------------------------------------------------------------
os.environ.setdefault("GROQ_API_KEY", "test-dummy-key-for-unit-tests")
os.environ.setdefault("TAVILY_API_KEY", "test-dummy-tavily-key")
os.environ.setdefault("SERPAPI_API_KEY", "test-dummy-serpapi-key")
os.environ["LANGCHAIN_TRACING_V2"] = "false"


# ---------------------------------------------------------------------------
# Helper: register a MagicMock as a module (and all sub-paths given)
# ---------------------------------------------------------------------------
def _stub(module_path: str) -> MagicMock:
    """Insert a MagicMock at module_path in sys.modules if not already present."""
    if module_path not in sys.modules:
        mock = MagicMock(name=f"stub:{module_path}")
        sys.modules[module_path] = mock
        return mock
    return sys.modules[module_path]


# ---------------------------------------------------------------------------
# 2. Stub embedding + vector store heavy modules
#    (prevents HuggingFaceEmbeddings model download + ChromaDB connections)
# ---------------------------------------------------------------------------

# langchain_huggingface — provides HuggingFaceEmbeddings
_hf_mock = _stub("langchain_huggingface")
_hf_mock.HuggingFaceEmbeddings = MagicMock(return_value=MagicMock(name="embeddings_instance"))

# langchain_chroma — provides Chroma vector store
_chroma_mock = _stub("langchain_chroma")

def _make_chroma_instance(**kwargs):
    inst = MagicMock(name=f"Chroma({kwargs.get('collection_name', '?')})")
    # similarity_search_with_score returns empty list by default
    inst.similarity_search_with_score.return_value = []
    inst.similarity_search.return_value = []
    # _collection.get() used by _get_bm25
    inst._collection.get.return_value = {"documents": [], "metadatas": [], "ids": []}
    return inst

_chroma_mock.Chroma = MagicMock(side_effect=_make_chroma_instance)

# chromadb itself (pulled in transitively by langchain_chroma in some versions)
_stub("chromadb")

# ---------------------------------------------------------------------------
# 3. Stub sentence_transformers CrossEncoder
#    (prevents model download; tests that test CE behaviour mock it themselves)
# ---------------------------------------------------------------------------
_st_mock = _stub("sentence_transformers")
_ce_mock = MagicMock(name="CrossEncoder")
_ce_mock.predict.return_value = []
_st_mock.CrossEncoder = MagicMock(return_value=_ce_mock)

# ---------------------------------------------------------------------------
# 4. Stub rank_bm25 (in case it's not installed in some environments)
# ---------------------------------------------------------------------------
_bm25_pkg = _stub("rank_bm25")
_bm25_pkg.BM25Okapi = MagicMock(name="BM25Okapi")

# ---------------------------------------------------------------------------
# 5. Stub Groq/LangChain agent modules that instantiate LLMs at import time.
#    These are only needed for workflow.py node-function tests; the node
#    functions themselves are safe (they only call agent.invoke() which is
#    patched per-test using unittest.mock.patch).
# ---------------------------------------------------------------------------

def _make_groq_llm(**kwargs):
    llm = MagicMock(name="ChatGroq")
    llm.with_structured_output.return_value = MagicMock(name="structured_chain")
    return llm

_groq_mod = _stub("langchain_groq")
_groq_mod.ChatGroq = MagicMock(side_effect=_make_groq_llm)

# ---------------------------------------------------------------------------
# 6. Stub Tavily (handles both langchain_tavily and langchain_community paths)
# ---------------------------------------------------------------------------
_tavily_mod = _stub("langchain_tavily")
_tavily_mod.TavilySearch = MagicMock(name="TavilySearch")

_comm_tools = _stub("langchain_community.tools")
_stub("langchain_community.tools.tavily_search")

# ---------------------------------------------------------------------------
# 7. Stub SerpAPI (google-search-results package)
#    tools/serp_search.py does: from serpapi import GoogleSearch
# ---------------------------------------------------------------------------
_serpapi_mod = _stub("serpapi")
_serpapi_mod.GoogleSearch = MagicMock(name="GoogleSearch")

# google-search-results installs as both 'serpapi' and 'google_search_results'
_stub("google_search_results")

# ---------------------------------------------------------------------------
# 7. Stub ChromaDB RAG memory module imports
#    memory/rag_memory.py imports from memory.hybrid_retriever which imports
#    memory.vector_store — all of those are already safe after stubs above.
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# Done — pytest will now collect and import test modules cleanly.
# ---------------------------------------------------------------------------
