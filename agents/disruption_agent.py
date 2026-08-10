"""
agents/disruption_agent.py
--------------------------
Disruption Monitoring Agent for Vazhikaatti_AI (Phase 15 upgrade).

Features:
1. 10-type alert taxonomy (flight_delay, flight_cancellation, gate_change, terminal_change,
   missed_connection_risk, weather_warning, safety_advisory_change, visa_rule_change,
   hotel_issue, activity_cancellation).
2. Missed-connection risk calculation with automatic escalation to 'critical' severity
   when layover buffers drop below configurable thresholds (config/disruption_thresholds.py).
"""

from __future__ import annotations

import logging
import time
import uuid
from typing import Any, Literal
from pydantic import BaseModel, Field

from config.disruption_thresholds import (
    DOMESTIC_BUFFER_MINUTES,
    INTERNATIONAL_BUFFER_MINUTES,
)
from tools.weather_tool import weather_tool
from mcp_server.tools.visa_requirement_tool import visa_requirement_tool

logger = logging.getLogger("disruption_agent")


def _now_iso() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _parse_hhmm(t: str) -> int:
    """Convert 'HH:MM' string to total minutes past midnight."""
    try:
        parts = t.strip().split(":")
        return int(parts[0]) * 60 + int(parts[1])
    except Exception:
        return 9 * 60


class DisruptionAlert(BaseModel):
    alert_id: str = Field(
        default_factory=lambda: f"ALT-{uuid.uuid4().hex[:8].upper()}",
        description="Unique alert identifier",
    )
    alert_type: Literal[
        "flight_delay",
        "flight_cancellation",
        "gate_change",
        "terminal_change",
        "missed_connection_risk",
        "weather_warning",
        "safety_advisory_change",
        "visa_rule_change",
        "hotel_issue",
        "activity_cancellation",
    ] = Field(description="Taxonomy classification of the disruption")
    severity: Literal["info", "warning", "critical"] = Field(description="Alert severity level")
    affected_workspace_items: list[str] = Field(
        default_factory=list,
        description="List of DayActivity or BookingConfirmation IDs affected",
    )
    description: str = Field(description="Human-readable explanation of the disruption")
    recommended_action: str = Field(description="Suggested recovery or mitigation action")
    requires_approval: bool = Field(
        default=True,
        description="True if recovery action alters cost or itinerary and requires user approval",
    )
    estimated_extra_cost_inr: float = Field(default=0.0, description="Estimated extra cost in INR")
    created_at: str = Field(default_factory=_now_iso)


def evaluate_flight_delay_and_connections(
    flight_number: str,
    scheduled_arrival: str,
    delay_minutes: int,
    connecting_departure: str,
    is_international: bool = False,
    affected_items: list[str] | None = None,
) -> DisruptionAlert:
    """
    Evaluates a flight delay against subsequent connecting flights/transits.

    If connecting layover buffer drops below threshold (45 min domestic, 90 min intl):
    - Escalates alert_type to 'missed_connection_risk'
    - Escalates severity to 'critical'
    - Sets requires_approval = True
    """
    threshold = INTERNATIONAL_BUFFER_MINUTES if is_international else DOMESTIC_BUFFER_MINUTES
    arr_min = _parse_hhmm(scheduled_arrival) + delay_minutes
    conn_dep_min = _parse_hhmm(connecting_departure)

    actual_buffer = conn_dep_min - arr_min

    items = affected_items or [flight_number]

    if actual_buffer < threshold:
        return DisruptionAlert(
            alert_type="missed_connection_risk",
            severity="critical",
            affected_workspace_items=items,
            description=(
                f"Flight {flight_number} delayed by {delay_minutes} mins. "
                f"Connecting buffer reduced to {actual_buffer} mins (below {threshold}-min threshold for "
                f"{'international' if is_international else 'domestic'} connections)."
            ),
            recommended_action=(
                f"Rebook connecting flight to a later leg or schedule private express transit. "
                f"Requires approval before executing replacement booking."
            ),
            requires_approval=True,
            estimated_extra_cost_inr=3500.0,
        )

    return DisruptionAlert(
        alert_type="flight_delay",
        severity="warning" if delay_minutes >= 30 else "info",
        affected_workspace_items=items,
        description=f"Flight {flight_number} delayed by {delay_minutes} mins. Connecting buffer remains ok ({actual_buffer} mins).",
        recommended_action="Monitor flight status and prepare for revised arrival time.",
        requires_approval=False,
        estimated_extra_cost_inr=0.0,
    )


def check_trip_disruptions(
    destination: str,
    travel_dates: str,
    passport_country: str = "India",
) -> list[DisruptionAlert]:
    """
    Re-queries Weather and Visa tools for booked trip destination to check for material changes.
    Returns a list of DisruptionAlert objects.
    """
    alerts: list[DisruptionAlert] = []

    # 1. Weather Check
    try:
        w_res = weather_tool.invoke({"city": destination}) if hasattr(weather_tool, "invoke") else weather_tool(destination)
        w_desc = str(w_res).lower()
        if any(kw in w_desc for kw in ["storm", "cyclone", "heavy rain", "snowstorm"]):
            alerts.append(
                DisruptionAlert(
                    alert_type="weather_warning",
                    severity="warning",
                    affected_workspace_items=[destination],
                    description=f"Severe Weather Advisory for {destination}: {w_res}",
                    recommended_action="Consider shifting outdoor activities indoors or rescheduling flights.",
                    requires_approval=True,
                    estimated_extra_cost_inr=1500.0,
                )
            )
    except Exception as exc:
        logger.warning("[Disruption Agent] Weather query error: %s", exc)

    # 2. Visa Policy Change Check
    try:
        v_res = visa_requirement_tool(passport_country, destination)
        if v_res.get("requirement") == "visa required":
            alerts.append(
                DisruptionAlert(
                    alert_type="visa_rule_change",
                    severity="info",
                    affected_workspace_items=[destination],
                    description=f"Visa Policy Reminder: {passport_country} passport holders require advance visa for {destination}.",
                    recommended_action="Ensure visa documents are uploaded prior to departure.",
                    requires_approval=False,
                    estimated_extra_cost_inr=0.0,
                )
            )
    except Exception as exc:
        logger.warning("[Disruption Agent] Visa query error: %s", exc)

    return alerts
