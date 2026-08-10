"""
tools/gst_invoice.py
--------------------
Structured GST Tax Breakdown for Corporate & Business Travel in India.

Generates CGST/SGST (same-state) or IGST (different-state) tax line items.
"""

from __future__ import annotations

from typing import Any
from pydantic import BaseModel, Field


class GSTInvoiceRequest(BaseModel):
    gstin: str | None = Field(default=None, description="15-digit GSTIN (e.g. '27AABCU9603R1ZN')")
    business_name: str | None = Field(default=None, description="Registered legal business name")
    is_business_travel: bool = Field(default=False, description="True if corporate/business travel")
    origin_state_code: str = Field(default="27", description="2-digit origin state code (e.g. '27' for Maharashtra)")
    dest_state_code: str = Field(default="07", description="2-digit destination state code (e.g. '07' for Delhi)")


class GSTInvoiceBreakdown(BaseModel):
    is_business_travel: bool
    gstin: str | None
    business_name: str | None
    taxable_amount_inr: float
    tax_type: str  # 'INTRA_STATE' (CGST+SGST) or 'INTER_STATE' (IGST)
    cgst_rate_pct: float = 0.0
    cgst_amount_inr: float = 0.0
    sgst_rate_pct: float = 0.0
    sgst_amount_inr: float = 0.0
    igst_rate_pct: float = 0.0
    igst_amount_inr: float = 0.0
    total_gst_inr: float
    total_invoice_amount_inr: float


def generate_gst_invoice(
    taxable_amount: float,
    request: GSTInvoiceRequest,
) -> GSTInvoiceBreakdown:
    """
    Generates structured GST invoice line items.
    """
    taxable = round(taxable_amount, 2)

    # Same state = CGST + SGST (9% + 9%), Different state = IGST (18%)
    is_same_state = (request.origin_state_code == request.dest_state_code)

    if is_same_state:
        tax_type = "INTRA_STATE"
        cgst_amt = round(taxable * 0.09, 2)
        sgst_amt = round(taxable * 0.09, 2)
        igst_amt = 0.0
        tot_gst = round(cgst_amt + sgst_amt, 2)
        return GSTInvoiceBreakdown(
            is_business_travel=request.is_business_travel,
            gstin=request.gstin,
            business_name=request.business_name,
            taxable_amount_inr=taxable,
            tax_type=tax_type,
            cgst_rate_pct=9.0,
            cgst_amount_inr=cgst_amt,
            sgst_rate_pct=9.0,
            sgst_amount_inr=sgst_amt,
            igst_rate_pct=0.0,
            igst_amount_inr=0.0,
            total_gst_inr=tot_gst,
            total_invoice_amount_inr=round(taxable + tot_gst, 2),
        )
    else:
        tax_type = "INTER_STATE"
        cgst_amt = 0.0
        sgst_amt = 0.0
        igst_amt = round(taxable * 0.18, 2)
        tot_gst = igst_amt
        return GSTInvoiceBreakdown(
            is_business_travel=request.is_business_travel,
            gstin=request.gstin,
            business_name=request.business_name,
            taxable_amount_inr=taxable,
            tax_type=tax_type,
            cgst_rate_pct=0.0,
            cgst_amount_inr=0.0,
            sgst_rate_pct=0.0,
            sgst_amount_inr=0.0,
            igst_rate_pct=18.0,
            igst_amount_inr=igst_amt,
            total_gst_inr=tot_gst,
            total_invoice_amount_inr=round(taxable + tot_gst, 2),
        )
