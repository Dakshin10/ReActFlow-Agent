"""
mcp_server/server.py
--------------------
Vazhikaatti_AI Model Context Protocol (MCP) Server.

Exposes tools over HTTP Streamable transport:
  1. tavily_search          — Web search via Tavily API
  2. serp_search            — Google search via SerpAPI
  3. maps_tool              — Coordinates & address via OpenStreetMap (Nominatim)
  4. weather_tool           — Weather info lookup
  5. budget_tool            — Travel budget estimator
  6. clothing_tool          — Clothing recommendations by weather
  7. flight_price_tool      — SerpAPI Google Flights lookup
  8. visa_requirement_tool  — Passport visa requirement lookup (bundled dataset)

Runs as a persistent HTTP service (default host: 0.0.0.0, port: 8765).
Every tool call is audited with {tool_name, input, timestamp, latency_ms}.
"""

from __future__ import annotations

import json
import logging
import os
import sys
import time
from datetime import datetime, timezone
from typing import Any

from dotenv import load_dotenv
from fastmcp import FastMCP

# Ensure project root is in sys.path
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

load_dotenv()

# Import underlying tool logic functions
from tools.tavily_search import tavily_search as _tavily_search
from tools.serp_search import serp_search as _serp_search
from tools.maps_tool import maps_tool as _maps_tool
from tools.weather_tool import weather_tool as _weather_tool
from tools.budget_tool import budget_tool as _budget_tool
from tools.clothing_tool import clothing_tool as _clothing_tool
from mcp_server.tools.flight_price_tool import flight_price_tool as _flight_price_tool
from mcp_server.tools.visa_requirement_tool import visa_requirement_tool as _visa_requirement_tool
from mcp_server.tools.train_search_tool import train_search_tool as _train_search_tool
from mcp_server.tools.bus_search_tool import bus_search_tool as _bus_search_tool
from mcp_server.tools.ground_transport_tool import ground_transport_tool as _ground_transport_tool

logger = logging.getLogger("mcp_server")
logging.basicConfig(level=logging.INFO)

# Audit log storage for Phase 5 observability
audit_logs: list[dict[str, Any]] = []

def _log_audit(tool_name: str, tool_input: dict[str, Any], start_time: float, result: Any) -> None:
    latency_ms = round((time.time() - start_time) * 1000, 2)
    entry = {
        "tool_name": tool_name,
        "input": tool_input,
        "timestamp": datetime.now(tz=timezone.utc).isoformat(),
        "latency_ms": latency_ms,
        "status": "success" if not (isinstance(result, dict) and "error" in result) else "error",
    }
    audit_logs.append(entry)
    logger.info("[AUDIT] %s | input=%s | latency=%sms", tool_name, tool_input, latency_ms)

# Initialize FastMCP Server
mcp = FastMCP("Vazhikaatti_AI MCP Server")

# ---------------------------------------------------------------------------
# Registered Tools
# ---------------------------------------------------------------------------

@mcp.tool(
    name="tavily_search",
    description="Search the web for real-time travel information, attractions, and current travel news using Tavily API.",
)
def tavily_search(query: str, topic: str = "general") -> dict | list | str:
    """Search web using Tavily."""
    t0 = time.time()
    inp = {"query": query, "topic": topic}
    try:
        if hasattr(_tavily_search, "invoke"):
            res = _tavily_search.invoke(inp)
        else:
            res = _tavily_search(query=query, topic=topic)
    except Exception as e:
        res = {"error": str(e)}
    _log_audit("tavily_search", inp, t0, res)
    return res


@mcp.tool(
    name="serp_search",
    description="Search Google via SerpAPI to find specific flight details, local travel reviews, or hotel options.",
)
def serp_search(query: str) -> dict | list | str:
    """Search Google via SerpAPI."""
    t0 = time.time()
    inp = {"query": query}
    try:
        if hasattr(_serp_search, "invoke"):
            res = _serp_search.invoke(inp)
        else:
            res = _serp_search(query=query)
    except Exception as e:
        res = {"error": str(e)}
    _log_audit("serp_search", inp, t0, res)
    return res


@mcp.tool(
    name="maps_tool",
    description="Get exact geographic location coordinates, address, and place details using OpenStreetMap (Nominatim).",
)
def maps_tool(place: str) -> dict | str:
    """Get location coordinates using OpenStreetMap."""
    t0 = time.time()
    inp = {"place": place}
    try:
        if hasattr(_maps_tool, "invoke"):
            res = _maps_tool.invoke(inp)
        else:
            res = _maps_tool(place=place)
    except Exception as e:
        res = {"error": str(e)}
    _log_audit("maps_tool", inp, t0, res)
    return res


@mcp.tool(
    name="weather_tool",
    description="Get weather information (temperature, condition, humidity, wind) for a travel location.",
)
def weather_tool(location: str) -> str | dict:
    """Get weather info for location."""
    t0 = time.time()
    inp = {"location": location}
    try:
        if hasattr(_weather_tool, "invoke"):
            res = _weather_tool.invoke(inp)
        else:
            res = _weather_tool(location=location)
    except Exception as e:
        res = {"error": str(e)}
    _log_audit("weather_tool", inp, t0, res)
    return res


@mcp.tool(
    name="budget_tool",
    description="Estimate basic accommodation, food, transport, and total travel budget based on trip duration in days.",
)
def budget_tool(days: int) -> dict:
    """Estimate travel budget for a given number of days."""
    t0 = time.time()
    inp = {"days": days}
    try:
        if hasattr(_budget_tool, "invoke"):
            res = _budget_tool.invoke(inp)
        else:
            res = _budget_tool(days=days)
    except Exception as e:
        res = {"error": str(e)}
    _log_audit("budget_tool", inp, t0, res)
    return res if isinstance(res, dict) else {"total": res}


@mcp.tool(
    name="clothing_tool",
    description="Recommend suitable travel packing and clothing items based on expected weather condition description.",
)
def clothing_tool(weather: str) -> list[str] | dict:
    """Recommend clothing based on weather."""
    t0 = time.time()
    inp = {"weather": weather}
    try:
        if hasattr(_clothing_tool, "invoke"):
            res = _clothing_tool.invoke(inp)
        else:
            res = _clothing_tool(weather=weather)
    except Exception as e:
        res = {"error": str(e)}
    _log_audit("clothing_tool", inp, t0, res)
    return res


@mcp.tool(
    name="flight_price_tool",
    description="Search flight price offers between IATA airport codes on a specific date via SerpAPI Google Flights and Tavily search fallback.",
)
def flight_price_tool(
    origin: str,
    destination: str,
    departure_date: str,
    adults: int = 1,
    max_results: int = 5,
) -> dict:
    """Search flight offers."""
    t0 = time.time()
    inp = {
        "origin": origin,
        "destination": destination,
        "departure_date": departure_date,
        "adults": adults,
        "max_results": max_results,
    }
    res = _flight_price_tool(
        origin=origin,
        destination=destination,
        departure_date=departure_date,
        adults=adults,
        max_results=max_results,
    )
    _log_audit("flight_price_tool", inp, t0, res)
    return res


@mcp.tool(
    name="visa_requirement_tool",
    description="Check visa requirements (visa free, visa on arrival, e-visa, visa required) for a passport travelling to a destination country.",
)
def visa_requirement_tool(
    passport_country: str,
    destination_country: str,
) -> dict:
    """Check visa requirement."""
    t0 = time.time()
    inp = {
        "passport_country": passport_country,
        "destination_country": destination_country,
    }
    res = _visa_requirement_tool(
        passport_country=passport_country,
        destination_country=destination_country,
    )
    _log_audit("visa_requirement_tool", inp, t0, res)
    return res


@mcp.tool(
    name="train_search_tool",
    description="Search IRCTC-compatible Indian rail schedules, seat availability, and fares.",
)
def train_search_tool(
    origin: str,
    destination: str,
    travel_date: str | None = None,
    preferred_class: str = "3A",
) -> dict:
    """Search train routes."""
    t0 = time.time()
    inp = {"origin": origin, "destination": destination, "travel_date": travel_date, "preferred_class": preferred_class}
    res = _train_search_tool(origin=origin, destination=destination, travel_date=travel_date, preferred_class=preferred_class)
    _log_audit("train_search_tool", inp, t0, res)
    return res


@mcp.tool(
    name="bus_search_tool",
    description="Search intercity bus aggregator (RedBus-style) schedules, ratings, and fares.",
)
def bus_search_tool(
    origin: str,
    destination: str,
    travel_date: str | None = None,
    bus_type: str = "AC Sleeper",
) -> dict:
    """Search bus routes."""
    t0 = time.time()
    inp = {"origin": origin, "destination": destination, "travel_date": travel_date, "bus_type": bus_type}
    res = _bus_search_tool(origin=origin, destination=destination, travel_date=travel_date, bus_type=bus_type)
    _log_audit("bus_search_tool", inp, t0, res)
    return res


@mcp.tool(
    name="ground_transport_tool",
    description="Estimate airport/station/hotel/activity transfer times and costs in Indian cities.",
)
def ground_transport_tool(
    city: str,
    from_location: str,
    to_location: str,
    distance_km: float = 15.0,
    vehicle_type: str = "cab",
) -> dict:
    """Estimate ground transfer cost & time."""
    t0 = time.time()
    inp = {"city": city, "from_location": from_location, "to_location": to_location, "distance_km": distance_km, "vehicle_type": vehicle_type}
    res = _ground_transport_tool(city=city, from_location=from_location, to_location=to_location, distance_km=distance_km, vehicle_type=vehicle_type)
    _log_audit("ground_transport_tool", inp, t0, res)
    return res


# ---------------------------------------------------------------------------
# Custom Routes
# ---------------------------------------------------------------------------

@mcp.custom_route("/health", methods=["GET"])
async def health_check(request):
    from starlette.responses import JSONResponse
    return JSONResponse({
        "status": "ok",
        "tools": [
            "tavily_search",
            "serp_search",
            "maps_tool",
            "weather_tool",
            "budget_tool",
            "clothing_tool",
            "flight_price_tool",
            "visa_requirement_tool",
        ],
        "audit_logs_count": len(audit_logs),
    })


def main():
    host = os.getenv("MCP_HOST", "0.0.0.0")
    port = int(os.getenv("MCP_PORT", "8765"))
    logger.info("Starting Vazhikaatti_AI MCP Server on http://%s:%s", host, port)
    mcp.run(transport="http", host=host, port=port)


if __name__ == "__main__":
    main()
