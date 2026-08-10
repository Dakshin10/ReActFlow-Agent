"""
config/india_fee_rates.py
-------------------------
Configurable rate card for Indian convenience fees, GST tax rates, payment methods,
and credit card travel offer hints.
"""

CONVENIENCE_FEE_INR = 250.0
PAYMENT_PROCESSING_FEE_PCT = 1.5  # 1.5% gateway charge
GST_TAX_RATE_PCT = 18.0           # 18% GST

SUPPORTED_PAYMENT_METHODS = ["UPI", "Credit/Debit Card", "Netbanking", "Corporate Wallet"]

CREDIT_CARD_OFFER_HINTS = [
    "HDFC Regalia / Diners Club: 5x reward points on direct travel bookings",
    "Axis Atlas: 5 EDGE Miles per ₹100 spent on flights & hotel bookings",
    "ICICI MMT Signature: Zero forex markup on international hotel bookings",
    "SBI Card PRIME: Complimentary airport lounge access included",
]
