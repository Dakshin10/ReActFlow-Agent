"""
mcp_server/tools/ground_transport_tool.py
-------------------------------------------
MCP Tool: Ground Transport Tool (Station/Airport to Hotel and Activity Transfers).

Estimates door-to-door transfer time and cost using city tier rate cards.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

# Ensure project root in sys.path
PROJECT_ROOT = Path(__file__).parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from config.transport_rates import get_transfer_rate


def ground_transport_tool(
    city: str,
    from_location: str,
    to_location: str,
    distance_km: float = 15.0,
    vehicle_type: str = "cab",
) -> dict[str, Any]:
    """
    Estimates local ground transfer time and cost between airport/station/hotel/activities.

    Args:
        city: City name (e.g. 'Mumbai', 'Jaipur', 'Mysuru')
        from_location: Origin point (e.g. 'BOM Airport', 'Hotel Taj')
        to_location: Destination point (e.g. 'South Mumbai', 'Colaba Market')
        distance_km: Distance in kilometers
        vehicle_type: Vehicle mode ('cab', 'auto', 'metro', 'shuttle')

    Returns:
        Dict with estimated transfer_time_minutes, estimated_cost_inr, and rate breakdown.
    """
    base_rate_per_km = get_transfer_rate(city)

    multiplier = 1.0
    if vehicle_type == "auto":
        multiplier = 0.6
    elif vehicle_type == "metro":
        multiplier = 0.25
    elif vehicle_type == "shuttle":
        multiplier = 0.4

    effective_rate = base_rate_per_km * multiplier
    estimated_cost = round(distance_km * effective_rate, 2)
    # Estimate speed: 25 km/h urban speed in Indian cities
    estimated_minutes = max(10, int((distance_km / 25.0) * 60))

    return {
        "status": "success",
        "city": city,
        "from_location": from_location,
        "to_location": to_location,
        "distance_km": distance_km,
        "vehicle_type": vehicle_type,
        "estimated_time_minutes": estimated_minutes,
        "estimated_cost_inr": estimated_cost,
        "rate_per_km_inr": round(effective_rate, 2),
    }
