"""
evidence/__init__.py
-------------------
Evidence Layer package for Vazhikaatti_AI.
Separates raw retrieved documents from factual evidence used by reasoning agents.
"""

from evidence.models import EvidenceItem, ClaimCluster
from evidence.extractor import EvidenceExtractor, extract_evidence_items
from evidence.evidence_store import EvidenceStore, global_evidence_store
from evidence.provenance import format_citation, evaluate_source_provenance, build_provenance_chain

__all__ = [
    "EvidenceItem",
    "ClaimCluster",
    "EvidenceExtractor",
    "extract_evidence_items",
    "EvidenceStore",
    "global_evidence_store",
    "format_citation",
    "evaluate_source_provenance",
    "build_provenance_chain",
]
