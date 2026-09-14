"""
api/auth.py
------------
Authentication boundary placeholder for Vazhikaatti_AI API layer.

Validates requests against VAZHIKAATTI_API_KEY if configured in environment,
allowing development mode / placeholder access by default.
"""

import os
from typing import Optional
from fastapi import Header, HTTPException, Security, status
from fastapi.security import APIKeyHeader, HTTPAuthorizationCredentials, HTTPBearer

api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)
bearer_scheme = HTTPBearer(auto_error=False)


async def verify_api_key(
    x_api_key: Optional[str] = Security(api_key_header),
    credentials: Optional[HTTPAuthorizationCredentials] = Security(bearer_scheme),
) -> str:
    """
    FastAPI dependency enforcing the authentication boundary placeholder.

    Checks:
    1. Header `X-API-Key: <key>`
    2. Header `Authorization: Bearer <token>`

    If VAZHIKAATTI_API_KEY environment variable is configured, requests must
    provide a matching key/token. Otherwise, requests are permitted.
    """
    expected_key = os.getenv("VAZHIKAATTI_API_KEY", "").strip()

    # If no API key configured in env, allow placeholder access
    if not expected_key:
        return "placeholder_anonymous_user"

    provided_key = x_api_key
    if not provided_key and credentials:
        provided_key = credentials.credentials

    if not provided_key or provided_key != expected_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing API key / Bearer token.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return "authenticated_api_user"
