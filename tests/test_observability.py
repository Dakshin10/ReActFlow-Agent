"""
tests/test_observability.py
-----------------------------
Automated unit tests for Vazhikaatti_AI observability and telemetry resilience:
1. Telemetry initialization failure handling (DummyTracer fallback).
2. X-Correlation-ID propagation in request context and HTTP headers.
"""

import pytest
from fastapi.testclient import TestClient
from api.app import app
from api.middleware import setup_telemetry, DummyTracer, get_correlation_id


@pytest.fixture
def client():
    return TestClient(app)


def test_telemetry_resilience_on_failure(monkeypatch):
    """
    Verify that telemetry setup returns a DummyTracer and logs warning
    rather than crashing the application when OpenTelemetry fails.
    """
    # Mock OpenTelemetry import to raise ImportError
    import sys
    monkeypatch.setitem(sys.modules, "opentelemetry", None)

    tracer = setup_telemetry(raise_on_error=False)
    assert tracer is not None
    assert isinstance(tracer, DummyTracer)

    # Calling start_span on DummyTracer should work cleanly without raising exceptions
    span = tracer.start_span("test_span")
    span.set_attribute("test_key", "test_val")
    span.record_exception(RuntimeError("test exception"))
    span.end()


def test_correlation_id_header_propagation(client):
    """
    Verify X-Correlation-ID is accepted or auto-generated and returned in HTTP headers.
    """
    # 1. Custom correlation ID
    headers = {"X-Correlation-ID": "corr-custom-abc12345"}
    res = client.get("/", headers=headers)
    assert res.status_code == 200
    assert res.headers.get("X-Correlation-ID") == "corr-custom-abc12345"

    # 2. Auto-generated correlation ID
    res_auto = client.get("/")
    assert res_auto.status_code == 200
    assert "X-Correlation-ID" in res_auto.headers
    assert res_auto.headers["X-Correlation-ID"].startswith("corr-")
