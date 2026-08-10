"""
tools/pricing_india.py
----------------------
INR Currency Normalization and Total Landed Price Calculator.

Normalizes foreign and native quotes to INR with explicit itemized line items:
- base_cost_inr
- convenience_fee_inr
- payment_processing_fee_inr
- gst_tax_inr
- credit_card_offer_hints
"""

from __future__ import annotations

from typing import Any
from pydantic import BaseModel, Field
from config.india_fee_rates import (
    CONVENIENCE_FEE_INR,
    PAYMENT_PROCESSING_FEE_PCT,
    GST_TAX_RATE_PCT,
    CREDIT_CARD_OFFER_HINTS,
)

# Exchange rates to INR
EXCHANGE_RATES_TO_INR = {
    "INR": 1.0,
    "USD": 84.50,
    "EUR": 91.20,
    "GBP": 107.50,
    "JPY": 0.55,
    "AED": 23.00,
}


class LandedPriceBreakdown(BaseModel):
    base_cost_inr: float = Field(description="Base ticket/hotel cost in INR")
    convenience_fee_inr: float = Field(description="Explicit convenience fee line item")
    payment_processing_fee_inr: float = Field(description="Payment gateway fee line item")
    gst_tax_inr: float = Field(description="18% GST line item")
    total_landed_price_inr: float = Field(description="Total landed price in INR")
    original_currency: str = Field(default="INR")
    original_total: float = Field(default=0.0)
    credit_card_offer_hints: list[str] = Field(default_factory=list)


def calculate_landed_price(
    amount: float,
    currency: str = "INR",
    is_business_travel: bool = False,
) -> LandedPriceBreakdown:
    """
    Calculates total landed price in INR with transparent line-item fee breakdowns.
    """
    rate = EXCHANGE_RATES_TO_INR.get(currency.upper(), 1.0)
    base_inr = round(amount * rate, 2)

    conv_fee = CONVENIENCE_FEE_INR
    proc_fee = round(base_inr * (PAYMENT_PROCESSING_FEE_PCT / 100.0), 2)
    gst_tax = round((base_inr + conv_fee + proc_fee) * (GST_TAX_RATE_PCT / 100.0), 2)

    total_landed = round(base_inr + conv_fee + proc_fee + gst_tax, 2)

    return LandedPriceBreakdown(
        base_cost_inr=base_inr,
        convenience_fee_inr=conv_fee,
        payment_processing_fee_inr=proc_fee,
        gst_tax_inr=gst_tax,
        total_landed_price_inr=total_landed,
        original_currency=currency.upper(),
        original_total=amount,
        credit_card_offer_hints=CREDIT_CARD_OFFER_HINTS[:2],
    )
