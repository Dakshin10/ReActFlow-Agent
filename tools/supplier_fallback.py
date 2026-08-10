"""
tools/supplier_fallback.py
---------------------------
Supplier-Failure Fallback Chain for Vazhikaatti_AI (Phase 16).

Cascading fallback strategy for external supplier API calls:
Primary Source -> Secondary Source -> Stale Cache -> Graceful Default

Features:
- Never surfaces raw exceptions to user-facing reports.
- Emits OTLP observability span attributes (supplier_name, fallback_tier).
- Caches successful responses in an in-memory stale cache.
"""

from __future__ import annotations

import logging
import time
from typing import Any, Callable

logger = logging.getLogger("supplier_fallback")

# In-memory stale cache: { cache_key -> (data, timestamp) }
_stale_cache: dict[str, tuple[Any, float]] = {}


def execute_with_fallback(
    supplier_name: str,
    primary_fn: Callable[[], Any],
    secondary_fn: Callable[[], Any] | None = None,
    cache_key: str | None = None,
    default_factory: Callable[[], Any] | None = None,
) -> tuple[Any, dict[str, Any]]:
    """
    Executes an external API call through a cascading fallback chain:
    Primary -> Secondary -> Stale Cache -> Graceful Default.

    Args:
        supplier_name: Identifier for the tool/supplier (e.g., 'tavily', 'amadeus', 'weather')
        primary_fn: Primary API call function.
        secondary_fn: Optional secondary fallback API call function.
        cache_key: Key to lookup/store in stale cache.
        default_factory: Function producing a structured 'data unavailable' fallback.

    Returns:
        Tuple of (result_data, metadata_dict).
        metadata_dict contains keys: supplier_name, fallback_tier, is_stale, error.
    """
    meta: dict[str, Any] = {
        "supplier_name": supplier_name,
        "fallback_tier": "primary",
        "is_stale": False,
        "error": None,
    }

    # 1. Try Primary Source
    try:
        res = primary_fn()
        if isinstance(res, dict) and "error" in res and res.get("error"):
            raise RuntimeError(str(res["error"]))
        if cache_key:
            _stale_cache[cache_key] = (res, time.time())
        logger.info("[supplier_fallback] %s succeeded via PRIMARY.", supplier_name)
        _emit_otlp_fallback_span(supplier_name, "primary")
        return res, meta
    except Exception as exc_primary:
        logger.warning("[supplier_fallback] %s PRIMARY failed (%s). Attempting secondary...", supplier_name, exc_primary)
        meta["error"] = str(exc_primary)

    # 2. Try Secondary Source
    if secondary_fn is not None:
        try:
            res_sec = secondary_fn()
            if isinstance(res_sec, dict) and "error" in res_sec and res_sec.get("error"):
                raise RuntimeError(str(res_sec["error"]))
            meta["fallback_tier"] = "secondary"
            if cache_key:
                _stale_cache[cache_key] = (res_sec, time.time())
            logger.info("[supplier_fallback] %s succeeded via SECONDARY.", supplier_name)
            _emit_otlp_fallback_span(supplier_name, "secondary")
            return res_sec, meta
        except Exception as exc_sec:
            logger.warning("[supplier_fallback] %s SECONDARY failed (%s). Checking stale cache...", supplier_name, exc_sec)

    # 3. Try Stale Cache
    if cache_key and cache_key in _stale_cache:
        cached_data, cached_ts = _stale_cache[cache_key]
        meta["fallback_tier"] = "stale_cache"
        meta["is_stale"] = True
        logger.info("[supplier_fallback] %s returning STALE CACHE (age %.1fs).", supplier_name, time.time() - cached_ts)
        _emit_otlp_fallback_span(supplier_name, "stale_cache")

        if isinstance(cached_data, dict):
            cached_data["_is_stale"] = True
        return cached_data, meta

    # 4. Graceful Default Response
    meta["fallback_tier"] = "graceful_default"
    logger.warning("[supplier_fallback] %s ALL SOURCES DOWN. Returning graceful default.", supplier_name)
    _emit_otlp_fallback_span(supplier_name, "graceful_default")

    if default_factory is not None:
        fallback_res = default_factory()
    else:
        fallback_res = {
            "supplier_name": supplier_name,
            "status": "data_unavailable",
            "message": f"Real-time information from {supplier_name} is currently unavailable.",
            "_is_stale": True,
        }

    return fallback_res, meta


def _emit_otlp_fallback_span(supplier_name: str, fallback_tier: str) -> None:
    """Emits OpenTelemetry span attributes for supplier fallback tracking."""
    try:
        from opentelemetry import trace
        tracer = trace.get_tracer("vazhikaatti.supplier_fallback")
        with tracer.start_as_current_span("supplier_request") as span:
            span.set_attribute("supplier_name", supplier_name)
            span.set_attribute("fallback_tier", fallback_tier)
    except Exception:
        pass
