"""
config/otlp_config.py
---------------------
OpenTelemetry (OTLP) Tracing and Cost/Latency Metrics Exporter for Vazhikaatti_AI.

Export Target: SigNoz via OTLP Exporter
Environment variables:
    SIGNOZ_OTLP_ENDPOINT (default: http://localhost:4318/v1/traces)
    OTLP_SERVICE_NAME    (default: vazhikaatti-ai)
"""

from __future__ import annotations

import json
import logging
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from dotenv import load_dotenv
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor, ConsoleSpanExporter
from opentelemetry.sdk.resources import Resource

load_dotenv()

logger = logging.getLogger("otlp_config")

# Environment settings
SIGNOZ_ENDPOINT = os.getenv("SIGNOZ_OTLP_ENDPOINT", "http://localhost:4318/v1/traces")
SERVICE_NAME    = os.getenv("OTLP_SERVICE_NAME", "vazhikaatti-ai")

# Published Groq pricing per 1M tokens
GROQ_RATES: dict[str, dict[str, float]] = {
    "llama-3.1-8b-instant": {
        "input_per_1m": 0.05,
        "output_per_1m": 0.08,
    },
    "llama-3.3-70b-versatile": {
        "input_per_1m": 0.59,
        "output_per_1m": 0.79,
    },
}

# ---------------------------------------------------------------------------
# OpenTelemetry Tracer Setup with Graceful Fallback
# ---------------------------------------------------------------------------

resource = Resource.create({"service.name": SERVICE_NAME})
tracer_provider = TracerProvider(resource=resource)

# Attempt OTLP Exporter initialization, fallback gracefully to console/noop if missing
try:
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
    otlp_exporter = OTLPSpanExporter(endpoint=SIGNOZ_ENDPOINT)
    tracer_provider.add_span_processor(BatchSpanProcessor(otlp_exporter))
    logger.info("Configured OTLP Exporter for SigNoz at %s", SIGNOZ_ENDPOINT)
except Exception as exc:
    logger.warning("OTLP HTTP Exporter not available (%s); using in-memory tracer.", exc)

trace.set_tracer_provider(tracer_provider)
tracer = trace.get_tracer("vazhikaatti-tracer", "2.0.0")

# Local run history storage for PSI drift monitoring
LOGS_DIR = Path(__file__).parent.parent / "logs"
LOGS_DIR.mkdir(parents=True, exist_ok=True)
RUN_HISTORY_FILE = LOGS_DIR / "run_history.json"


def calculate_cost_usd(
    model_name: str,
    input_tokens: int,
    output_tokens: int,
) -> float:
    """
    Calculates estimated run cost in USD based on Groq rates.
    """
    rates = GROQ_RATES.get(model_name, GROQ_RATES["llama-3.3-70b-versatile"])
    input_cost  = (input_tokens / 1_000_000.0) * rates["input_per_1m"]
    output_cost = (output_tokens / 1_000_000.0) * rates["output_per_1m"]
    return round(input_cost + output_cost, 6)


class NodeSpanContext:
    """
    Context manager for creating OpenTelemetry spans around LangGraph nodes.
    """

    def __init__(
        self,
        node_name: str,
        model_name: str = "llama-3.3-70b-versatile",
        tool_name: str | None = None,
    ):
        self.node_name  = node_name
        self.model_name = model_name
        self.tool_name  = tool_name
        self.start_time = 0.0
        self.span       = None

    def __enter__(self):
        self.start_time = time.time()
        self.span = tracer.start_span(f"node.{self.node_name}")
        self.span.set_attribute("node.name", self.node_name)
        self.span.set_attribute("model.name", self.model_name)
        if self.tool_name:
            self.span.set_attribute("tool.name", self.tool_name)
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        latency_ms = round((time.time() - self.start_time) * 1000, 2)
        if self.span:
            self.span.set_attribute("latency_ms", latency_ms)
            if exc_type:
                self.span.set_attribute("error", True)
                self.span.set_attribute("error.message", str(exc_val))
            self.span.end()


def emit_run_metrics(
    user_query: str,
    complexity: str,
    total_latency_s: float,
    agents_invoked: list[str],
    retries_used: int,
    replan_used: bool,
    critic_revisions_used: bool,
    research_findings_count: int,
    flagged_low_conf_count: int,
    itinerary_text: str,
    input_tokens_est: int = 1200,
    output_tokens_est: int = 800,
) -> dict[str, Any]:
    """
    Emits a custom run summary metric event to OTLP / SigNoz and logs to local run_history.json.
    Skips detailed metric emission for SIMPLE complexity queries (lightweight tracing).
    """
    # Choose primary model based on complexity
    model_name = "llama-3.1-8b-instant" if complexity == "simple" else "llama-3.3-70b-versatile"
    cost_usd = calculate_cost_usd(model_name, input_tokens_est, output_tokens_est)

    itinerary_word_count = len(itinerary_text.split()) if itinerary_text else 0
    pct_flagged = (
        round((flagged_low_conf_count / research_findings_count) * 100, 2)
        if research_findings_count > 0 else 0.0
    )

    run_record = {
        "timestamp": datetime.now(tz=timezone.utc).isoformat(),
        "query": user_query,
        "complexity": complexity,
        "total_cost_usd": cost_usd,
        "total_latency_s": round(total_latency_s, 2),
        "agents_invoked_count": len(agents_invoked),
        "agents_invoked": agents_invoked,
        "retries_used": retries_used,
        "replan_used": replan_used,
        "critic_revisions_used": critic_revisions_used,
        "itinerary_word_count": itinerary_word_count,
        "pct_findings_flagged_low_confidence": pct_flagged,
    }

    # Record span event if not simple
    if complexity != "simple":
        with tracer.start_span("run.summary") as span:
            for k, v in run_record.items():
                if isinstance(v, (str, int, float, bool)):
                    span.set_attribute(f"metric.{k}", v)

    # Append to local run history for PSI monitoring
    _append_history(run_record)
    logger.info("[OTLP METRIC] Run complete | cost=$%s | latency=%ss | complexity=%s", cost_usd, round(total_latency_s, 2), complexity)
    return run_record


def _append_history(record: dict[str, Any]) -> None:
    history = []
    if RUN_HISTORY_FILE.exists():
        try:
            with RUN_HISTORY_FILE.open("r", encoding="utf-8") as f:
                history = json.load(f)
        except Exception:
            history = []

    history.append(record)
    # Keep last 100 runs
    history = history[-100:]

    with RUN_HISTORY_FILE.open("w", encoding="utf-8") as f:
        json.dump(history, f, indent=2)
