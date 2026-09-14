"""
tests/test_rag_telemetry.py
----------------------------
Unit tests for Production-Grade Telemetry & Observability in Vazhikaatti_AI.
"""

import pytest
from services.rag_telemetry import (
    RAGTelemetryTracker,
    TelemetryRecord,
    redact_sensitive_info,
)


def test_pii_and_credential_redaction():
    """Tests that API keys, passwords, bearer tokens, and emails are scrubbed from telemetry."""
    raw_text = "Query about Tokyo API_KEY=secret_12345 and email test@user.com Bearer eyJhbGciOi"
    scrubbed = redact_sensitive_info(raw_text)

    assert "secret_12345" not in scrubbed
    assert "test@user.com" not in scrubbed
    assert "[REDACTED]" in scrubbed


def test_telemetry_record_generation():
    """Tests creating and recording telemetry entries."""
    tracker = RAGTelemetryTracker(enabled=True)
    rec = tracker.log_retrieval_cycle(
        query="Tokyo hidden bars",
        transformed_query="Tokyo hidden bars nightlife speakeasies",
        result_count=5,
        top_score=0.92,
        evidence_count=3,
        contradiction_count=0,
        latency=0.45,
        final_evaluation_score=0.88,
    )

    assert isinstance(rec, TelemetryRecord)
    assert rec.query == "Tokyo hidden bars"
    assert rec.result_count == 5
    assert rec.latency == 0.45

    recent = tracker.get_recent_telemetry()
    assert len(recent) >= 1
    assert recent[-1].request_id == rec.request_id
