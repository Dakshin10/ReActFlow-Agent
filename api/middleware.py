"""
api/middleware.py
------------------
Middleware components for Vazhikaatti_AI FastAPI application:
1. Correlation ID & Request ID propagation (X-Correlation-ID, X-Request-ID).
2. Structured logger integration.
3. Resilient OpenTelemetry tracing setup (never crashes app on telemetry failure).
4. Global exception handlers returning structured APIErrorResponse JSON.
"""

from __future__ import annotations

import logging
import time
import uuid
from contextvars import ContextVar
from typing import Callable, Optional, Any

from fastapi import Request, Response, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.base import BaseHTTPMiddleware

from api.schemas import APIErrorPayload, APIErrorResponse

logger = logging.getLogger("vazhikaatti_api")

# ContextVars for Correlation ID & Request ID propagation across async tasks
request_id_var: ContextVar[str] = ContextVar("request_id", default="")
correlation_id_var: ContextVar[str] = ContextVar("correlation_id", default="")


def get_request_id() -> str:
    return request_id_var.get()


def get_correlation_id() -> str:
    return correlation_id_var.get()


# ---------------------------------------------------------------------------
# Resilient OpenTelemetry Tracing Initialization
# ---------------------------------------------------------------------------

class DummySpan:
    def set_attribute(self, key: str, value: Any) -> None:
        pass

    def record_exception(self, exception: Exception) -> None:
        pass

    def end(self) -> None:
        pass


class DummyTracer:
    def start_span(self, name: str, **kwargs: Any) -> DummySpan:
        return DummySpan()


def setup_telemetry(raise_on_error: bool = False) -> Any:
    """
    Initializes OpenTelemetry tracing. If initialization fails,
    logs a warning and returns a DummyTracer to prevent app crashes.
    """
    try:
        from opentelemetry import trace
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.export import BatchSpanProcessor, ConsoleSpanExporter

        provider = TracerProvider()
        processor = BatchSpanProcessor(ConsoleSpanExporter())
        provider.add_span_processor(processor)
        trace.set_tracer_provider(provider)
        return trace.get_tracer("vazhikaatti_ai.api")
    except Exception as exc:
        if raise_on_error:
            raise exc
        logger.warning("OpenTelemetry initialization failed, using DummyTracer fallback: %s", exc)
        return DummyTracer()


tracer = setup_telemetry(raise_on_error=False)


# ---------------------------------------------------------------------------
# Request & Correlation ID Middleware
# ---------------------------------------------------------------------------

class RequestIDMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        req_id = request.headers.get("X-Request-ID") or f"req-{uuid.uuid4().hex[:12]}"
        corr_id = request.headers.get("X-Correlation-ID") or f"corr-{uuid.uuid4().hex[:12]}"

        token_req = request_id_var.set(req_id)
        token_corr = correlation_id_var.set(corr_id)

        request.state.request_id = req_id
        request.state.correlation_id = corr_id

        start_time = time.perf_counter()

        # OpenTelemetry span
        span_context = None
        if tracer:
            try:
                span_context = tracer.start_span(f"HTTP {request.method} {request.url.path}")
                span_context.set_attribute("http.method", request.method)
                span_context.set_attribute("http.target", request.url.path)
                span_context.set_attribute("request_id", req_id)
                span_context.set_attribute("correlation_id", corr_id)
            except Exception:
                span_context = None

        try:
            response = await call_next(request)
            process_time_ms = (time.perf_counter() - start_time) * 1000.0

            response.headers["X-Request-ID"] = req_id
            response.headers["X-Correlation-ID"] = corr_id
            response.headers["X-Process-Time-MS"] = f"{process_time_ms:.2f}"

            if span_context:
                try:
                    span_context.set_attribute("http.status_code", response.status_code)
                    span_context.end()
                except Exception:
                    pass

            logger.info(
                "[%s] [%s] %s %s -> %d (%.2fms)",
                corr_id,
                req_id,
                request.method,
                request.url.path,
                response.status_code,
                process_time_ms,
            )
            return response
        except Exception as exc:
            process_time_ms = (time.perf_counter() - start_time) * 1000.0
            if span_context:
                try:
                    span_context.set_attribute("http.status_code", 500)
                    span_context.record_exception(exc)
                    span_context.end()
                except Exception:
                    pass
            logger.error("[%s] [%s] %s %s FAILED: %s", corr_id, req_id, request.method, request.url.path, str(exc))
            raise exc
        finally:
            request_id_var.reset(token_req)
            correlation_id_var.reset(token_corr)


# ---------------------------------------------------------------------------
# Global Exception Handlers
# ---------------------------------------------------------------------------

async def http_exception_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    req_id = getattr(request.state, "request_id", get_request_id())
    code_map = {
        400: "BAD_REQUEST",
        401: "UNAUTHORIZED",
        403: "FORBIDDEN",
        404: "NOT_FOUND",
        422: "UNPROCESSABLE_ENTITY",
        429: "RATE_LIMIT_EXCEEDED",
    }
    error_code = code_map.get(exc.status_code, "HTTP_ERROR")
    payload = APIErrorResponse(
        error=APIErrorPayload(
            code=error_code,
            message=str(exc.detail),
            request_id=req_id,
            details={},
        )
    )
    return JSONResponse(
        status_code=exc.status_code,
        content=payload.model_dump(),
        headers={"X-Request-ID": req_id, "X-Correlation-ID": getattr(request.state, "correlation_id", get_correlation_id())},
    )


async def validation_exception_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    req_id = getattr(request.state, "request_id", get_request_id())
    payload = APIErrorResponse(
        error=APIErrorPayload(
            code="VALIDATION_ERROR",
            message="Request body or query parameter validation failed",
            request_id=req_id,
            details={"errors": exc.errors()},
        )
    )
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content=payload.model_dump(),
        headers={"X-Request-ID": req_id, "X-Correlation-ID": getattr(request.state, "correlation_id", get_correlation_id())},
    )


async def generic_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    req_id = getattr(request.state, "request_id", get_request_id())

    if isinstance(exc, KeyError):
        status_code = status.HTTP_404_NOT_FOUND
        code = "NOT_FOUND"
    elif isinstance(exc, PermissionError):
        status_code = status.HTTP_403_FORBIDDEN
        code = "PERMISSION_DENIED"
    elif isinstance(exc, ValueError):
        status_code = status.HTTP_400_BAD_REQUEST
        code = "BAD_REQUEST"
    else:
        status_code = status.HTTP_500_INTERNAL_SERVER_ERROR
        code = "INTERNAL_SERVER_ERROR"

    payload = APIErrorResponse(
        error=APIErrorPayload(
            code=code,
            message=str(exc) or "An internal error occurred",
            request_id=req_id,
            details={},
        )
    )
    return JSONResponse(
        status_code=status_code,
        content=payload.model_dump(),
        headers={"X-Request-ID": req_id, "X-Correlation-ID": getattr(request.state, "correlation_id", get_correlation_id())},
    )
