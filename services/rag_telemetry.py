"""
services/rag_telemetry.py
--------------------------
Production-grade Telemetry & Observability module for Vazhikaatti_AI.

Tracks every retrieval and agentic evaluation cycle into structured JSON logs,
redacting any sensitive tokens, passwords, credentials, or PII.
"""

from __future__ import annotations

import re
import os
import json
import uuid
import logging
from datetime import datetime, timezone
from typing import Any, Optional
from pydantic import BaseModel, Field

logger = logging.getLogger("rag_telemetry")

# Sensitivity redaction patterns
REDACT_PATTERNS = [
    re.compile(r"bearer\s+[a-zA-Z0-9_\-\.]+", re.IGNORECASE),
    re.compile(r"(api[_\-]?key|secret|password|token)\s*=\s*['\"]?[^\s'\"]+['\"]?", re.IGNORECASE),
    re.compile(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}"),  # email regex
]


def redact_sensitive_info(text: str) -> str:
    """Redacts tokens, API keys, passwords, and email addresses from telemetry text."""
    redacted = text
    for pat in REDACT_PATTERNS:
        redacted = pat.sub("[REDACTED]", redacted)
    return redacted


class TelemetryRecord(BaseModel):
    """Structured record capturing full Agentic RAG cycle telemetry metrics."""
    timestamp: str = Field(default_factory=lambda: datetime.now(tz=timezone.utc).isoformat())
    request_id: str = Field(default_factory=lambda: f"req-{uuid.uuid4().hex[:10]}")
    agent: str = "agentic_rag_controller"
    task_id: str = "task-0"
    query: str
    transformed_query: str = ""
    retrieval_source: str = "hybrid"
    retrieval_strategy: str = "dense_and_bm25"
    result_count: int = 0
    top_score: float = 0.0
    reranking_score: float = 0.0
    freshness_score: float = 1.0
    evidence_count: int = 0
    verification_result: str = "supported"
    contradiction_count: int = 0
    retry_count: int = 0
    latency: float = 0.0
    token_usage: int = 0
    estimated_cost: float = 0.0
    final_evaluation_score: float = 1.0
    cache_status: str = "miss"  # "hit" | "miss" | "bypass" | "invalidation" | "error"
    cache_latency_ms: float = 0.0


class RAGTelemetryTracker:
    """Manages telemetry logging, aggregation, and PII/secret scrubbing."""

    def __init__(self, enabled: bool = True):
        self.enabled = enabled
        self._history: list[TelemetryRecord] = []

    def log_retrieval_cycle(
        self,
        query: str,
        transformed_query: str = "",
        retrieval_source: str = "hybrid",
        result_count: int = 0,
        top_score: float = 0.0,
        evidence_count: int = 0,
        verification_result: str = "supported",
        contradiction_count: int = 0,
        retry_count: int = 0,
        latency: float = 0.0,
        final_evaluation_score: float = 1.0,
        agent: str = "agentic_rag_controller",
        task_id: str = "task-0",
        token_usage: int = 0,
        estimated_cost: float = 0.0,
        cache_status: str = "miss",
        cache_latency_ms: float = 0.0,
    ) -> TelemetryRecord:
        """Records a structured telemetry entry after scrubbing sensitive PII or credentials."""
        clean_q = redact_sensitive_info(query)
        clean_tq = redact_sensitive_info(transformed_query) if transformed_query else clean_q

        rec = TelemetryRecord(
            agent=agent,
            task_id=task_id,
            query=clean_q,
            transformed_query=clean_tq,
            retrieval_source=retrieval_source,
            result_count=result_count,
            top_score=round(top_score, 3),
            evidence_count=evidence_count,
            verification_result=verification_result,
            contradiction_count=contradiction_count,
            retry_count=retry_count,
            latency=round(latency, 3),
            token_usage=token_usage,
            estimated_cost=round(estimated_cost, 5),
            final_evaluation_score=round(final_evaluation_score, 3),
            cache_status=cache_status,
            cache_latency_ms=round(cache_latency_ms, 2),
        )

        if self.enabled:
            self._history.append(rec)
            logger.info("[TELEMETRY] %s", rec.model_dump_json())

        return rec

    def get_recent_telemetry(self, limit: int = 10) -> list[TelemetryRecord]:
        """Returns recent telemetry records."""
        return self._history[-limit:]


# Global singleton instance
rag_telemetry_tracker = RAGTelemetryTracker()
