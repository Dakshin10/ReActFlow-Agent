"""
agents/booking_agent.py
-----------------------
Booking Agent for Vazhikaatti_AI.

Executes the safety-critical booking workflow:
  price_trip → request_user_approval (interrupt) → hold_booking → confirm_booking

Hard Checks:
1. Enforces approval token gate on confirm_booking.
2. Checks group approval status if booking for a TripGroup (Phase 11).
"""

from __future__ import annotations

import logging
import uuid
from typing import Any

from tools.booking_tools import (
    price_trip,
    request_user_approval,
    hold_booking,
    confirm_booking,
    BookingSummary,
    BookingConfirmation,
)

logger = logging.getLogger("booking_agent")


def execute_booking_flow(
    itinerary_variant: Any,
    user_approval_token: str | None = None,
    idempotency_key: str | None = None,
    group_data: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """
    Executes the typed booking workflow.

    Args:
        itinerary_variant: Selected ItineraryVariant object or dict
        user_approval_token: Optional approval token if user has approved
        idempotency_key: Unique client idempotency key
        group_data: Optional TripGroup dictionary (if group booking)

    Returns:
        Dict with status, breakdown, approval_request, or confirmation details.
    """
    ikey = idempotency_key or f"IDEM-{uuid.uuid4().hex[:12]}"

    # Phase 11 Hard Check: Block booking if group travel and any member hasn't approved
    if group_data:
        approval_map = group_data.get("approval_status", {})
        members = group_data.get("members", [])
        if members and not all(approval_map.get(m, False) for m in members):
            unapproved = [m for m in members if not approval_map.get(m, False)]
            return {
                "status": "BLOCKED_GROUP_APPROVAL_MISSING",
                "reason": f"Group booking blocked! Members {unapproved} have not yet approved the itinerary.",
                "group_approval_status": approval_map,
            }

    # 1. Price Trip
    price_breakdown = price_trip(itinerary_variant)

    # 2. Request User Approval if token not supplied yet
    if not user_approval_token:
        summary = BookingSummary(
            variant_type=price_breakdown.variant_type,
            total_cost_inr=price_breakdown.total_cost_inr,
            supported_payment_methods=["UPI", "Credit/Debit Card", "Netbanking"],
        )
        approval_req = request_user_approval(summary)
        return {
            "status": "AWAITING_USER_APPROVAL",
            "price_breakdown": price_breakdown.model_dump(),
            "approval_request": approval_req.model_dump(),
            "idempotency_key": ikey,
        }

    # 3. Hold & Confirm Booking
    try:
        hold = hold_booking(option_id="OPT-GLOBAL-01", hold_duration_minutes=30, idempotency_key=f"HOLD-{ikey}")
        confirmation = confirm_booking(hold_id=hold.hold_id, approval_token=user_approval_token, idempotency_key=f"CONF-{ikey}")
        return {
            "status": "SUCCESS",
            "price_breakdown": price_breakdown.model_dump(),
            "booking_confirmation": confirmation.model_dump(),
            "idempotency_key": ikey,
        }
    except Exception as exc:
        logger.error("[Booking Agent] Booking failed: %s", exc)
        return {
            "status": "FAILED",
            "error": str(exc),
            "idempotency_key": ikey,
        }
