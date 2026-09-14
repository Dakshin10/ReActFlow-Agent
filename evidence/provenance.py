"""
evidence/provenance.py
----------------------
Provenance tracking and citation formatting utilities for Vazhikaatti_AI Evidence Layer.
"""

from __future__ import annotations

from typing import Any
from urllib.parse import urlparse

from evidence.models import EvidenceItem
from services.source_authority import evaluate_source_authority


def format_citation(item: EvidenceItem, index: int | None = None, style: str = "inline") -> str:
    """
    Formats a citation string for an EvidenceItem.
    Styles: 'inline' | 'markdown' | 'detailed'
    """
    idx_str = f"[{index}]" if index is not None else "[Ref]"
    src_title = item.source or "Source"
    url = item.source_url or ""

    if style == "markdown" and url:
        return f"{idx_str} [{src_title}]({url})"
    elif style == "detailed":
        url_part = f" ({url})" if url else ""
        date_part = f", Date: {item.source_date}" if item.source_date else ""
        return f"{idx_str} {src_title}{url_part}{date_part}"
    else:
        # Default inline style
        url_domain = urlparse(url).netloc if url else ""
        ref_text = f" ({url_domain})" if url_domain else ""
        return f"{idx_str} {src_title}{ref_text}"


def evaluate_source_provenance(item: EvidenceItem) -> dict[str, Any]:
    """
    Evaluates source authority, domain, freshness, and confidence rating for an EvidenceItem.
    """
    url = item.source_url or ""
    publisher_domain = urlparse(url).netloc if url else item.source

    eval_res = evaluate_source_authority(url or item.source)
    auth_val = eval_res["authority"].value if hasattr(eval_res["authority"], "value") else str(eval_res["authority"])

    return {
        "evidence_id": item.evidence_id,
        "source": item.source,
        "publisher_domain": publisher_domain,
        "authority_level": auth_val,
        "freshness_score": item.freshness_score,
        "retrieval_score": item.retrieval_score,
        "confidence": item.confidence,
        "retrieved_at": item.retrieved_at,
        "source_date": item.source_date,
    }


def build_provenance_chain(items: list[EvidenceItem]) -> list[dict[str, Any]]:
    """
    Builds a structured provenance audit trail across a list of EvidenceItems.
    """
    chain = []
    for idx, item in enumerate(items, start=1):
        prov = evaluate_source_provenance(item)
        prov["citation_number"] = idx
        prov["citation_text"] = format_citation(item, index=idx, style="inline")
        prov["claim"] = item.claim
        chain.append(prov)
    return chain
