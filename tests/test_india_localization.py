"""
tests/test_india_localization.py
---------------------------------
Unit tests for Phase 12 India-First Localization, GST Invoicing, WhatsApp Notifier,
and Disruption Agent.
"""

from __future__ import annotations

import pytest
from tools.pricing_india import calculate_landed_price
from tools.gst_invoice import generate_gst_invoice, GSTInvoiceRequest
from notifications.whatsapp_notifier import send_whatsapp_notification
from agents.disruption_agent import check_trip_disruptions


class TestGSTInvoicingAndPricing:
    """Test landed price calculations and GST invoice line item math."""

    def test_landed_price_calculation(self):
        breakdown = calculate_landed_price(10000.0, currency="INR")
        assert breakdown.base_cost_inr == 10000.0
        assert breakdown.convenience_fee_inr == 250.0
        assert breakdown.payment_processing_fee_inr == 150.0  # 1.5% of 10000
        assert breakdown.gst_tax_inr > 0
        assert breakdown.total_landed_price_inr == round(10000.0 + 250.0 + 150.0 + breakdown.gst_tax_inr, 2)

    def test_gst_same_state_intra_tax(self):
        req = GSTInvoiceRequest(
            gstin="27AABCU9603R1ZN",
            business_name="Acme Corp India",
            is_business_travel=True,
            origin_state_code="27",
            dest_state_code="27",
        )
        inv = generate_gst_invoice(10000.0, req)
        assert inv.tax_type == "INTRA_STATE"
        assert inv.cgst_rate_pct == 9.0
        assert inv.sgst_rate_pct == 9.0
        assert inv.cgst_amount_inr == 900.0
        assert inv.sgst_amount_inr == 900.0
        assert inv.total_gst_inr == 1800.0
        assert inv.total_invoice_amount_inr == 11800.0

    def test_gst_different_state_inter_tax(self):
        req = GSTInvoiceRequest(
            gstin="27AABCU9603R1ZN",
            business_name="Acme Corp India",
            is_business_travel=True,
            origin_state_code="27",
            dest_state_code="07",
        )
        inv = generate_gst_invoice(10000.0, req)
        assert inv.tax_type == "INTER_STATE"
        assert inv.igst_rate_pct == 18.0
        assert inv.igst_amount_inr == 1800.0
        assert inv.total_invoice_amount_inr == 11800.0


class TestWhatsAppAndDisruption:
    """Test WhatsApp notification dispatch and disruption monitoring."""

    def test_whatsapp_notification_dispatch(self):
        res = send_whatsapp_notification("+919876543210", "Your booking is confirmed!", "BOOKING", profile_pref="whatsapp")
        assert res["status"] in ("sent", "simulated_success")

    def test_disruption_agent_no_disruption(self):
        alert = check_trip_disruptions(destination="Pune", travel_dates="2026-12-01")
        assert alert.disruption_detected is False
        assert alert.severity == "NONE"
