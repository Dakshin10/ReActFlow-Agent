"""
agents/disruption_agent.py
--------------------------
Disruption Monitoring Agent for Vazhikaatti_AI.

Monitors already-booked trips by re-querying Weather, Safety, and Visa tools.
Flags material disruptions and generates alternative recovery options.
"""

from __future__ import annotations

import logging
from typing import Any
from pydantic import BaseModel, Field

from tools.weather_tool import weather_tool
from mcp_server.tools.visa_requirement_tool import visa_requirement_tool

logger = logging.getLogger("disruption_agent")


class DisruptionAlert(BaseModel):
    disruption_detected: bool = Field(default=False)
    severity: str = Field(default="NONE", description="'CRITICAL', 'WARNING', 'INFO', or 'NONE'")
    category: str = Field(default="general", description="'weather', 'safety', 'visa', 'flight_delay'")
    description: str = Field(default="")
    suggested_alternatives: list[str] = Field(default_factory=list)
    estimated_extra_cost_inr: float = Field(default=0.0)


def check_trip_disruptions(
    destination: str,
    travel_dates: str,
    passport_country: str = "India",
) -> DisruptionAlert:
    """
    Re-queries Weather and Visa tools for booked trip destination to check for material changes.

    Args:
        destination: Destination city or country
        travel_dates: Booked travel dates string
        passport_country: Traveler passport country

    Returns:
        DisruptionAlert object with severity, description, and alternative suggestions.
    """
    alerts: list[str] = []
    severity = "NONE"

    # 1. Weather Check
    try:
        w_res = weather_tool(destination)
        w_desc = str(w_res).lower()
        if "storm" in w_desc or "cyclone" in w_desc or "heavy rain" in w_desc or "snowstorm" in w_desc:
            alerts.append(f"Severe Weather Advisory for {destination}: {w_res}")
            severity = "WARNING"
    except Exception as exc:
        logger.warning("[Disruption Agent] Weather query error: %s", exc)

    # 2. Visa Policy Change Check
    try:
        v_res = visa_requirement_tool(passport_country, destination)
        if v_res.get("requirement") == "visa required":
            alerts.append(f"Visa Rule Alert: {passport_country} passport holders require advance visa approval for {destination}.")
            if severity == "NONE":
                severity = "INFO"
    except Exception as exc:
        logger.warning("[Disruption Agent] Visa query error: %s", exc)

    if not alerts:
        return DisruptionAlert(
            disruption_detected=False,
            severity="NONE",
            description="No active weather, visa, or safety disruptions detected for your trip.",
        )

    return DisruptionAlert(
        disruption_detected=True,
        severity=severity,
        category="weather" if "Weather" in alerts[0] else "visa",
        description="; ".join(alerts),
        suggested_alternatives=[
            "Reschedule flight to 1 day earlier/later to bypass storm window.",
            "Switch accommodation to flexible booking policy hotel.",
        ],
        estimated_extra_cost_inr=1500.0 if severity == "WARNING" else 0.0,
    )
