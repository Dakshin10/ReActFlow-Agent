"""
evidence/models.py
------------------
Data models for the Evidence Layer in Vazhikaatti_AI.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Optional
from pydantic import BaseModel, Field


class EvidenceItem(BaseModel):
    """
    Atomic factual evidence item separated from raw retrieved documents.
    """
    evidence_id: str
    claim: str
    supporting_text: str = ""
    source: str
    source_type: str = "web"
    source_url: Optional[str] = None
    document_id: str = "doc-unknown"
    retrieved_at: str = Field(default_factory=lambda: datetime.now(tz=timezone.utc).isoformat())
    source_date: Optional[str] = None
    freshness_score: float = 1.0
    retrieval_score: float = 1.0
    confidence: float = 1.0
    entities: list[str] = Field(default_factory=list)
    relationships: list[dict[str, Any]] = Field(default_factory=list)
    temporal_validity: str = "current"
    citation_metadata: dict[str, Any] = Field(default_factory=dict)

    def model_post_init(self, __context: Any) -> None:
        if not self.supporting_text:
            self.supporting_text = self.claim


class ClaimCluster(BaseModel):
    """
    Group of evidence items from multiple sources supporting the same underlying claim.
    """
    cluster_id: str
    canonical_claim: str
    evidence_items: list[EvidenceItem] = Field(default_factory=list)
    supporting_sources_count: int = 0
    confidence_score: float = 1.0
