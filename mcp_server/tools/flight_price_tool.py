"""
mcp_server/tools/flight_price_tool.py
--------------------------------------
Flight price lookup via Amadeus Self-Service Sandbox API.

Required env vars:
    AMADEUS_API_KEY     — from https://developers.amadeus.com (free sandbox)
    AMADEUS_API_SECRET  — from https://developers.amadeus.com (free sandbox)

The sandbox returns synthetic/mock data. Switch base URL to
https://api.amadeus.com for production.

Token is cached in-module with TTL to avoid re-authenticating on every call.
"""

from __future__ import annotations

import os
import time
import warnings
from datetime import datetime, timezone
from typing import Any

import httpx
from dotenv import load_dotenv

load_dotenv()

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

_SANDBOX_BASE = "https://test.api.amadeus.com"
_TOKEN_URL    = f"{_SANDBOX_BASE}/v1/security/oauth2/token"
_OFFERS_URL   = f"{_SANDBOX_BASE}/v2/shopping/flight-offers"

# ---------------------------------------------------------------------------
# OAuth2 token cache
# ---------------------------------------------------------------------------

_token_cache: dict[str, Any] = {
    "access_token": None,
    "expires_at": 0.0,
}


def _get_access_token() -> str | None:
    """
    Return a cached Amadeus OAuth2 access token, refreshing if expired.
    Returns None if credentials are not configured.
    """
    api_key    = os.getenv("AMADEUS_API_KEY")
    api_secret = os.getenv("AMADEUS_API_SECRET")

    if not api_key or not api_secret:
        return None

    # Return cached token if still valid (leave 60s buffer)
    if _token_cache["access_token"] and time.time() < _token_cache["expires_at"] - 60:
        return _token_cache["access_token"]

    try:
        resp = httpx.post(
            _TOKEN_URL,
            data={
                "grant_type":    "client_credentials",
                "client_id":     api_key,
                "client_secret": api_secret,
            },
            timeout=15,
        )
        resp.raise_for_status()
        data = resp.json()
        _token_cache["access_token"] = data["access_token"]
        _token_cache["expires_at"]   = time.time() + data.get("expires_in", 1799)
        return _token_cache["access_token"]
    except Exception as exc:
        warnings.warn(f"[flight_price_tool] Token fetch failed: {exc}")
        return None


# ---------------------------------------------------------------------------
# Public function (called by MCP server)
# ---------------------------------------------------------------------------

def flight_price_tool(
    origin: str,
    destination: str,
    departure_date: str,
    adults: int = 1,
    max_results: int = 5,
) -> dict:
    """
    Search for flight offers between two airports on a given date.

    Args:
        origin:         IATA code of origin airport (e.g. "DEL", "JFK", "LHR")
        destination:    IATA code of destination airport (e.g. "NRT", "CDG")
        departure_date: Date in YYYY-MM-DD format (e.g. "2025-03-15")
        adults:         Number of adult passengers (default 1)
        max_results:    Maximum number of offers to return (default 5)

    Returns:
        dict with keys:
            origin, destination, departure_date, adults,
            offers: list of {price, currency, airline, stops, duration},
            source: "Amadeus Sandbox",
            queried_at: ISO-8601 UTC timestamp,
            error: present only on failure
    """
    queried_at = datetime.now(tz=timezone.utc).isoformat()
    base_result = {
        "origin":         origin.upper(),
        "destination":    destination.upper(),
        "departure_date": departure_date,
        "adults":         adults,
        "source":         "Amadeus Sandbox (test environment)",
        "queried_at":     queried_at,
    }

    token = _get_access_token()
    if token is None:
        return {
            **base_result,
            "offers": [],
            "error": (
                "Amadeus credentials not configured. Set AMADEUS_API_KEY and "
                "AMADEUS_API_SECRET in your .env file. Free sandbox at "
                "https://developers.amadeus.com"
            ),
        }

    try:
        resp = httpx.get(
            _OFFERS_URL,
            headers={"Authorization": f"Bearer {token}"},
            params={
                "originLocationCode":      origin.upper(),
                "destinationLocationCode": destination.upper(),
                "departureDate":           departure_date,
                "adults":                  adults,
                "max":                     max_results,
                "currencyCode":            "USD",
            },
            timeout=20,
        )
        resp.raise_for_status()
        data = resp.json()

        offers = []
        for item in data.get("data", [])[:max_results]:
            price_info = item.get("price", {})
            itinerary  = (item.get("itineraries") or [{}])[0]
            segments   = itinerary.get("segments", [])
            airline    = segments[0].get("carrierCode", "Unknown") if segments else "Unknown"
            stops      = max(0, len(segments) - 1)
            duration   = itinerary.get("duration", "N/A")

            offers.append({
                "price":    price_info.get("grandTotal", "N/A"),
                "currency": price_info.get("currency", "USD"),
                "airline":  airline,
                "stops":    stops,
                "duration": duration,
            })

        return {**base_result, "offers": offers}

    except httpx.HTTPStatusError as exc:
        return {
            **base_result,
            "offers": [],
            "error": f"Amadeus API error {exc.response.status_code}: {exc.response.text[:200]}",
        }
    except Exception as exc:
        return {**base_result, "offers": [], "error": str(exc)}
