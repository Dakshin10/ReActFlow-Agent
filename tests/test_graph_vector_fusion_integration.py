"""
tests/test_graph_vector_fusion_integration.py
----------------------------------------------
Integration test for end-to-end Graph-Vector Fusion:
Entity -> Relationship -> Multi-hop traversal -> Vector enrichment -> Unified evidence.
"""

from __future__ import annotations

import tempfile
from unittest.mock import MagicMock, patch

import pytest
from langchain_core.documents import Document

from memory.graph.networkx_repository import NetworkXGraphRepository
from memory.graph_store import TravelGraphStore
from memory.graph_vector_retriever import GraphVectorRetriever, GraphVectorRetrievalResult


def test_graph_vector_fusion_end_to_end_pipeline():
    # 1. Setup Graph Repository with NetworkX
    with tempfile.TemporaryDirectory() as tmp_dir:
        path = f"{tmp_dir}/graph.json"
        repo = NetworkXGraphRepository(persist_path=path)
        
        # Populate Entity & Relationship Nodes
        # Entity: Kyoto -> Relationship: near -> Gion -> Relationship: near -> Kiyomizu-dera
        repo.add_entity("Kyoto", "Kyoto City", {"type": "city"})
        repo.add_entity("Gion", "Gion District", {"type": "neighborhood"})
        repo.add_entity("Kiyomizu-dera", "Kiyomizu-dera Temple", {"type": "attraction"})
        
        repo.add_relationship("Kyoto", "Gion", "near")
        repo.add_relationship("Gion", "Kiyomizu-dera", "near")

        # Create Graph Store backed by repo
        store_inst = TravelGraphStore(repository=repo)

        # 2. Mock Vector Store Similarity Search
        mock_vector_store = MagicMock()
        mock_vector_store.similarity_search.side_effect = lambda query, k=5: [
            Document(
                page_content=f"Vector detail for {query}: High quality cultural heritage in Kyoto and Gion.",
                metadata={"source": "kyoto_guide.pdf", "score": 0.92},
            )
        ]

        retriever = GraphVectorRetriever()

        # Patch graph_store and vector store lane
        with patch("memory.graph_vector_retriever.graph_store", store_inst), \
             patch("memory.graph_vector_retriever.get_lane", return_value=mock_vector_store), \
             patch("services.cache.rag_cache._fallback_store.get", return_value=None):

            query = "Best cultural attractions near Kyoto Gion"
            
            # Execute Cooperative Graph-Vector Retrieval Flow
            result: GraphVectorRetrievalResult = retriever.retrieve_cooperative(
                query=query,
                max_hops=2,
                k_vector=3,
                lane="semantic",
            )

            # 3. Assertions verifying the required pipeline steps:
            # - Entity detection
            assert len(result.entities) > 0
            assert "Kyoto" in result.entities or "Gion" in result.entities

            # - Relationship mapping
            assert len(result.relationships) > 0
            
            # - Multi-hop traversal
            assert len(result.graph_paths) > 0
            # Ensure multi-hop traversal picked up Gion or Kiyomizu-dera
            traversed_nodes = [p[-1] for p in result.graph_paths]
            assert any(node in traversed_nodes for node in ["Gion District", "Kiyomizu-dera Temple", "Gion", "Kiyomizu-dera"])

            # - Vector enrichment
            assert len(result.vector_evidence) > 0
            assert any(ev.get("source") == "vector_search" for ev in result.vector_evidence)
            assert any("graph_enrichment_" in ev.get("source", "") for ev in result.vector_evidence)

            # - Unified evidence
            assert len(result.supporting_documents) > 0
            assert result.combined_relevance_score >= 0.80
