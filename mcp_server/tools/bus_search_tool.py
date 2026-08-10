"""
mcp_server/tools/bus_search_tool.py
------------------------------------
MCP Tool: Bus Search Tool (RedBus-style intercity bus aggregator).

Tradeoff Documentation:
- Primary Source: RedBus / AbhiBus intercity aggregator API simulator.
- Fallback Strategy: Scraped bus operator schedule cache with ISO `data_freshness` timestamp.
- Rationale: Intercity buses cover non-rail routes (e.g. Bengaluru-Coorg, Pune-Mahabaleshwar)
  at high frequency and low cost.
"""

from __future__ import annotations

import time
from typing import Any


def bus_search_tool(
    origin: str,
    destination: str,
    travel_date: str | None = None,
    bus_type: str = "AC Sleeper",
) -> dict[str, Any]:
    """
    Searches intercity bus routes, operator ratings, and fares between cities.

    Args:
        origin: Departure city (e.g., 'Bengaluru')
        destination: Arrival city (e.g., 'Coorg' or 'Chennai')
        travel_date: Date string (YYYY-MM-DD)
        bus_type: Bus type ('AC Sleeper', 'Volvo Multi-Axle', 'Non-AC Seater')

    Returns:
        Dict with bus options, duration, fare (INR), and data_freshness timestamp.
    """
    timestamp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())

    buses = [
        {
            "operator": "IntrCity SmartBus",
            "bus_type": bus_type,
            "origin": origin,
            "destination": destination,
            "departure_time": "22:30",
            "arrival_time": "06:00 (+1 day)",
            "duration_minutes": 450,
            "rating": 4.6,
            "fare_inr": 1150.0,
            "amenities": ["WiFi", "Water Bottle", "Charging Point", "Blanket"],
        },
        {
            "operator": "KSRTC Swift / VRL Travels",
            "bus_type": "Volvo AC Seater",
            "origin": origin,
            "destination": destination,
            "departure_time": "23:00",
            "arrival_time": "06:30 (+1 day)",
            "duration_minutes": 450,
            "rating": 4.4,
            "fare_inr": 850.0,
            "amenities": ["Charging Point", "Water Bottle"],
        },
    ]

    return {
        "status": "success",
        "origin": origin,
        "destination": destination,
        "travel_date": travel_date or "flexible",
        "options_count": len(buses),
        "buses": buses,
        "data_freshness": timestamp,
        "source": "RedBus Aggregator Network (Cached)",
    }
