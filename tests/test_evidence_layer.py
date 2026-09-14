"""
tests/test_evidence_layer.py
-----------------------------
Unit tests for Evidence Layer (models, extractor, store, provenance) in Vazhikaatti_AI.
"""

import pytest
from langchain_core.documents import Document

from evidence.models import EvidenceItem, ClaimCluster
from evidence.extractor import EvidenceExtractor, extract_evidence_items
from evidence.evidence_store import EvidenceStore
from evidence.provenance import (
    format_citation,
    evaluate_source_provenance,
    build_provenance_chain,
)


def test_evidence_extraction_and_grounding():
    """
    Tests evidence extraction converting raw documents into atomic grounded claims.
    Example: Document: "Fushimi Inari is often busiest during the morning."
    """
    doc_text = "Fushimi Inari is often busiest during the morning. Entry to the shrine grounds is free."
    extractor = EvidenceExtractor(strict_grounding=True)

    items = extractor.extract_from_text(
        text=doc_text,
        source="Official Kyoto Guide",
        source_url="https://kyoto.travel/en/shrine",
        document_id="doc-kyoto-01",
    )

    assert len(items) >= 1
    item = items[0]
    assert isinstance(item, EvidenceItem)
    assert "Fushimi Inari" in item.claim
    assert item.supporting_text == item.claim
    assert item.source == "Official Kyoto Guide"
    assert item.document_id == "doc-kyoto-01"
    assert "Fushimi" in item.entities or "Inari" in item.entities


def test_evidence_extraction_from_documents():
    """Tests extracting EvidenceItems across LangChain Documents."""
    docs = [
        Document(
            page_content="JR Pass allows unlimited travel on JR train lines across Japan.",
            metadata={"source": "Japan Rail Official", "url": "https://japanrailpass.net", "document_id": "doc-jr-1"},
        ),
        Document(
            page_content="Tokyo Metro subway pass covers 13 subway lines in Tokyo.",
            metadata={"source": "Tokyo Metro", "url": "https://tokyometro.jp", "document_id": "doc-metro-1"},
        ),
    ]

    items = extract_evidence_items(docs)
    assert len(items) == 2
    assert items[0].document_id == "doc-jr-1"
    assert items[1].document_id == "doc-metro-1"


def test_evidence_store_deduplication_and_multiple_sources():
    """Tests EvidenceStore deduplication and linking multiple sources supporting the same claim."""
    store = EvidenceStore()

    item1 = EvidenceItem(
        evidence_id="ev-1",
        claim="Fushimi Inari is busiest during the morning",
        supporting_text="Fushimi Inari is busiest during the morning",
        source="Kyoto Travel Guide",
        source_type="web",
        confidence=0.85,
    )
    item2 = EvidenceItem(
        evidence_id="ev-2",
        claim="Fushimi Inari is busiest during the morning",
        supporting_text="Fushimi Inari is busiest during the morning",
        source="Japan National Tourism",
        source_type="official",
        confidence=0.95,
    )

    store.add_evidence(item1)
    store.add_evidence(item2)

    # Test multi-source claim clustering
    cluster = store.link_multiple_sources_for_claim("Fushimi Inari is busiest during the morning")
    assert isinstance(cluster, ClaimCluster)
    assert cluster.supporting_sources_count == 2
    assert len(cluster.evidence_items) == 2
    assert cluster.confidence_score >= 0.95

    # Test deduplication
    deduped = store.deduplicate_evidence()
    assert len(deduped) == 1
    assert deduped[0].confidence == 0.95


def test_provenance_and_citation_formatting():
    """Tests provenance evaluation and citation formatting."""
    item = EvidenceItem(
        evidence_id="ev-prov",
        claim="Vande Bharat Express operates between MAS and SBC.",
        supporting_text="Vande Bharat Express operates between MAS and SBC.",
        source="Official Rail Portal",
        source_type="official",
        source_url="https://irctc.co.in/info",
        source_date="2026-09-01",
    )

    cit_inline = format_citation(item, index=1, style="inline")
    assert "[1] Official Rail Portal" in cit_inline

    cit_md = format_citation(item, index=1, style="markdown")
    assert "[1] [Official Rail Portal](https://irctc.co.in/info)" in cit_md

    prov_eval = evaluate_source_provenance(item)
    assert prov_eval["publisher_domain"] == "irctc.co.in"

    chain = build_provenance_chain([item])
    assert len(chain) == 1
    assert chain[0]["citation_number"] == 1


def test_missing_metadata_handling():
    """Verifies graceful defaults when EvidenceItem is created with minimal or missing metadata."""
    item = EvidenceItem(
        evidence_id="ev-min",
        claim="Minimal metadata claim",
        supporting_text="Minimal metadata claim",
        source="unknown",
        source_type="document",
    )
    assert item.source_url is None
    assert item.source_date is None
    assert item.freshness_score == 1.0
    assert item.confidence == 1.0
    assert item.entities == []
    assert item.temporal_validity == "current"
