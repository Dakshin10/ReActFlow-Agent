"""
config/transport_rates.py
-------------------------
Per-kilometer transfer rate card for ground transport estimation across city tiers in India.
"""

# Ground transport rate per km in INR
PER_KM_RATES = {
    "tier_1": 25.0,  # e.g., Mumbai, Delhi, Bengaluru, Chennai, Hyderabad, Kolkata
    "tier_2": 20.0,  # e.g., Pune, Jaipur, Kochi, Ahmedabad, Chandigarh
    "tier_3": 15.0,  # e.g., Mysuru, Udaipur, Shimla, Rishikesh
    "default": 20.0,
}

CITY_TIERS = {
    "mumbai": "tier_1",
    "delhi": "tier_1",
    "bengaluru": "tier_1",
    "chennai": "tier_1",
    "hyderabad": "tier_1",
    "kolkata": "tier_1",
    "pune": "tier_2",
    "jaipur": "tier_2",
    "kochi": "tier_2",
    "ahmedabad": "tier_2",
    "chandigarh": "tier_2",
}


def get_transfer_rate(city: str) -> float:
    """Returns the per-km rate in INR for a given city."""
    tier = CITY_TIERS.get(city.lower().strip(), "default")
    return PER_KM_RATES.get(tier, PER_KM_RATES["default"])
