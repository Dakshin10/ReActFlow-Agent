"""
tests/test_booking_tools_and_variants.py
-----------------------------------------
Unit tests for Phase 10 Safety-Critical Typed Booking Layer, SQLite Idempotency DB,
Approval Token Gate, and Multi-Itinerary Variants.
"""

from __future__ import annotations

import uuid
import pytest
from tools.booking_tools import (
    hold_booking,
    request_user_approval,
    confirm_booking,
    BookingSummary,
)
from agents.itinerary_agent import run_itinerary_generator


class TestBookingSafetyGates:
    """Test hard approval token gate and idempotency key de-duplication."""

    def test_confirm_booking_rejects_missing_token(self):
        ikey = f"TEST-IDEM-{uuid.uuid4().hex[:8]}"
        with pytest.raises(ValueError, match="CRITICAL SAFETY GATE BREACH"):
            confirm_booking(
                hold_id="HOLD-123",
                approval_token="INVALID_TOKEN_999",
                idempotency_key=ikey,
            )

    def test_hold_booking_idempotency(self):
        ikey = f"TEST-HOLD-IDEM-{uuid.uuid4().hex[:8]}"
        hold1 = hold_booking(option_id="OPT-101", hold_duration_minutes=30, idempotency_key=ikey)
        hold2 = hold_booking(option_id="OPT-101", hold_duration_minutes=30, idempotency_key=ikey)

        assert hold1.hold_id == hold2.hold_id, "Idempotent call MUST return the exact same hold_id"

    def test_successful_approval_and_confirmation_flow(self):
        ikey = f"TEST-CONF-IDEM-{uuid.uuid4().hex[:8]}"
        summary = BookingSummary(variant_type="balanced", total_cost_inr=25000.0)
        req = request_user_approval(summary)

        hold = hold_booking(option_id="OPT-101", hold_duration_minutes=30, idempotency_key=f"HOLD-{ikey}")
        conf = confirm_booking(hold_id=hold.hold_id, approval_token=req.approval_token, idempotency_key=f"CONF-{ikey}")

        assert conf.status == "CONFIRMED"
        assert conf.approval_token == req.approval_token


class TestItineraryVariants:
    """Test multi-itinerary variant generation."""

    def test_multi_itinerary_generation(self):
        res = run_itinerary_generator("5-day trip to Tokyo", "Sample research data")
        assert len(res.variants) >= 3
        v_types = [v.variant_type for v in res.variants]
        assert "budget" in v_types
        assert "balanced" in v_types
        assert "comfort" in v_types
