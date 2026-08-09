"""
mcp_server/tools/visa_requirement_tool.py
-----------------------------------------
Visa requirement lookup using a bundled CSV dataset.

Data source: Passport Index 2024 (open dataset)
             https://github.com/ilyankou/passport-index-dataset
Last updated: 2024-01 (bundled at build time)

NO API KEY REQUIRED — all data is local.

IMPORTANT: Visa regulations change frequently. This data is for
planning purposes only. Always verify with official embassy websites
before travel. The `last_updated` field is included on every response
as a reminder of data freshness.
"""

from __future__ import annotations

import csv
import os
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from typing import Any

# ---------------------------------------------------------------------------
# Data loading
# ---------------------------------------------------------------------------

_DATA_FILE = Path(__file__).parent.parent / "data" / "visa_requirements.csv"
_LAST_UPDATED = "2024-01"  # Update this whenever the CSV is refreshed


@lru_cache(maxsize=1)
def _load_dataset() -> dict[tuple[str, str], dict[str, str]]:
    """
    Load the visa requirements CSV into an in-memory lookup dict.
    Key: (passport_country_lower, destination_country_lower)
    """
    dataset: dict[tuple[str, str], dict[str, str]] = {}

    if not _DATA_FILE.exists():
        return dataset

    with _DATA_FILE.open("r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            key = (
                row["passport_country"].strip().lower(),
                row["destination_country"].strip().lower(),
            )
            dataset[key] = dict(row)

    return dataset


def _normalize(country: str) -> str:
    """Normalize country name for lookup (lowercase, strip whitespace)."""
    return country.strip().lower()


def _find_entry(
    passport: str,
    destination: str,
) -> dict[str, str] | None:
    """
    Look up an entry with fuzzy country-name matching.
    Tries exact lowercase match first, then partial substring match.
    """
    dataset = _load_dataset()
    p_key = _normalize(passport)
    d_key = _normalize(destination)

    # Exact match
    if (p_key, d_key) in dataset:
        return dataset[(p_key, d_key)]

    # Partial match — handle "United Arab Emirates" vs "Dubai (UAE)"
    for (pk, dk), entry in dataset.items():
        if (p_key in pk or pk in p_key) and (d_key in dk or dk in d_key):
            return entry

    return None


# ---------------------------------------------------------------------------
# Public function (called by MCP server)
# ---------------------------------------------------------------------------

def visa_requirement_tool(
    passport_country: str,
    destination_country: str,
) -> dict[str, Any]:
    """
    Look up visa requirements for a passport holder travelling to a destination.

    Args:
        passport_country:    Country that issued the passport (e.g. "India", "United States")
        destination_country: Country to be visited (e.g. "Japan", "France", "Thailand")

    Returns:
        dict with keys:
            passport_country, destination_country,
            requirement:      "visa_free" | "visa_on_arrival" | "e_visa" | "visa_required"
            visa_on_arrival:  bool
            e_visa:           bool
            notes:            Human-readable details (stay duration, fees, special rules)
            last_updated:     Data freshness marker (YYYY-MM)
            source:           Citation string
            queried_at:       ISO-8601 UTC timestamp
            warning:          Always present — reminder to verify with embassy

    IMPORTANT SAFETY NOTE:
        This data is for informational purposes only.
        Visa regulations change frequently without notice.
        Always verify current requirements with the official embassy
        or consulate of the destination country before booking.
    """
    queried_at = datetime.now(tz=timezone.utc).isoformat()

    base = {
        "passport_country":    passport_country.strip(),
        "destination_country": destination_country.strip(),
        "last_updated":        _LAST_UPDATED,
        "source":              "Passport Index Dataset 2024 (ilyankou/passport-index-dataset)",
        "queried_at":          queried_at,
        "warning": (
            "⚠️ Visa regulations change frequently. Always verify current "
            "requirements at the official embassy or consulate website before travel."
        ),
    }

    entry = _find_entry(passport_country, destination_country)

    if entry is None:
        return {
            **base,
            "requirement":   "unknown",
            "visa_on_arrival": False,
            "e_visa":          False,
            "notes": (
                f"No data found for {passport_country!r} → {destination_country!r}. "
                "Please check the destination country's official immigration website."
            ),
        }

    return {
        **base,
        "requirement":     entry.get("requirement", "unknown"),
        "visa_on_arrival": entry.get("visa_on_arrival", "false").lower() == "true",
        "e_visa":          entry.get("e_visa", "false").lower() == "true",
        "notes":           entry.get("notes", "No additional notes available."),
    }
