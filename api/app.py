"""
api/app.py
----------
Main FastAPI Application Entry Point for Vazhikaatti_AI Production API Layer.

Assembles:
- OpenAPI metadata & Swagger documentation (/docs, /redoc)
- CORS Middleware
- Request ID & Tracing Middleware
- Structured Exception Handlers
- Modular API Routers (/api/research, /api/trips, /api/profile, /api/disruptions)
"""

from __future__ import annotations

import logging
from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from starlette.exceptions import HTTPException as StarletteHTTPException

from api.middleware import (
    RequestIDMiddleware,
    generic_exception_handler,
    http_exception_handler,
    validation_exception_handler,
)
from api.routes.disruptions import router as disruptions_router
from api.routes.profile import router as profile_router
from api.routes.research import router as research_router
from api.routes.trips import router as trips_router

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("vazhikaatti_api_app")


def create_app() -> FastAPI:
    app = FastAPI(
        title="Vazhikaatti_AI Production API Layer",
        version="1.0.0",
        description=(
            "Production-quality REST & SSE streaming API layer for Vazhikaatti_AI. "
            "Exposes canonical Pydantic models for Research, Trip Workspaces, Traveler Profiles, "
            "and Disruption Recovery."
        ),
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
    )

    # 1. CORS Configuration
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://localhost:3000",
            "http://127.0.0.1:3000",
            "http://localhost:8000",
            "http://127.0.0.1:8000",
        ],
        allow_origin_regex=r"http://(localhost|127\.0\.0\.1)(:\d+)?",
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # 2. Request ID & Tracing Middleware
    app.add_middleware(RequestIDMiddleware)

    # 3. Exception Handlers
    app.add_exception_handler(StarletteHTTPException, http_exception_handler)
    app.add_exception_handler(RequestValidationError, validation_exception_handler)
    app.add_exception_handler(Exception, generic_exception_handler)

    # 4. Include Routers
    app.include_router(research_router)
    app.include_router(trips_router)
    app.include_router(profile_router)
    app.include_router(disruptions_router)

    @app.get("/", tags=["Health"])
    async def root_health():
        return {
            "status": "HEALTHY",
            "service": "Vazhikaatti_AI API",
            "version": "1.0.0",
            "documentation": "/docs",
        }

    return app


app = create_app()


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("api.app:app", host="0.0.0.0", port=8000, reload=True)
