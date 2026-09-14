"""
services/evidence_extractor.py
-------------------------------
Evidence Extraction Engine for Vazhikaatti_AI.

Extracts factual claims from normalized search results with strict numerical
anti-hallucination validation, structured value extraction, and source provenance preservation.
"""

from __future__ import annotations

import re
import uuid
from datetime import datetime, timezone
from typing import Any

from schemas.research_schema import (
    ConfidenceLevel,
    Entity,
    Evidence,
    EvidenceClaim,
    ResearchCategory,
    SearchResult,
    SourceAuthority,
)
from services.source_authority import evaluate_source_authority


# ============================================================================
# 1. STRUCTURED VALUE EXTRACTION REGEXES & PARSERS
# ============================================================================

# Price regex: ₹4,500 / $120 / EUR 85 / 4500 INR / Rs. 4,500 / 4,500 rupees per night
PRICE_REGEX = re.compile(
    r"(?:(?:₹|\$|€|£|INR|USD|EUR|GBP|Rs\.?)\s?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d{1,2})?|"
    r"(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d{1,2})?\s?(?:INR|USD|EUR|GBP|Rs\.?|rupees|dollars|euros|pounds))"
    r"(?:\s*(?:/|per\s+)?(?:night|day|person|guest|room|ticket|way|trip|one-way|round-trip))?",
    re.IGNORECASE,
)

CURRENCY_SYMBOL_MAP = {
    "₹": "INR",
    "inr": "INR",
    "rs": "INR",
    "rs.": "INR",
    "rupees": "INR",
    "$": "USD",
    "usd": "USD",
    "dollars": "USD",
    "€": "EUR",
    "eur": "EUR",
    "euros": "EUR",
    "£": "GBP",
    "gbp": "GBP",
    "pounds": "GBP",
}

# Date regex: 2026-10-15 / 15 Oct 2026 / October 15, 2026 / Oct 15 / 15/10/2026
DATE_REGEX = re.compile(
    r"\b(?:\d{4}[-/]\d{2}[-/]\d{2}|\d{1,2}[-/]\d{1,2}[-/]\d{4}|"
    r"\d{1,2}(?:st|nd|rd|th)?\s+(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+\d{4}|"
    r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+\d{1,2}(?:st|nd|rd|th)?,?\s+\d{4}|"
    r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+\d{1,2}(?:st|nd|rd|th)?)\b",
    re.IGNORECASE,
)

# Time regex: 9:00 AM / 07:30 / 14:00 / 9:00am / 9 AM
TIME_REGEX = re.compile(
    r"\b(?:(?:1[0-2]|0?[1-9]):[0-5][0-9]\s*(?:AM|PM|am|pm)?|(?:[01]?[0-9]|2[0-3]):[0-5][0-9]|(?:1[0-2]|0?[1-9])\s*(?:AM|PM|am|pm))\b",
    re.IGNORECASE,
)

# Rating regex: 4.5/5 / 4.8 stars / 4.2 out of 5 / rating of 4.5
RATING_REGEX = re.compile(
    r"\b(?:([0-5]\.\d|[1-5])\s*/\s*5|([0-5]\.\d|[1-5])\s*(?:out\s+of\s+5|stars?|rating)|rating\s+of\s+([0-5]\.\d|[1-5]))\b",
    re.IGNORECASE,
)

# Distance regex: 12 km / 5.5 miles / 500 meters / 15.2 kms
DISTANCE_REGEX = re.compile(
    r"\b(\d+(?:\.\d+)?)\s*(kms?|kilometers?|m|meters?|mi|miles?)\b",
    re.IGNORECASE,
)

# Opening Hours regex: opens at 9:00 AM / open 9:00 AM - 6:00 PM / operating hours 10:00 to 18:00
OPENING_HOURS_REGEX = re.compile(
    r"\b(?:opens?\s+(?:daily\s+)?at\s+([0-9:]+\s*(?:AM|PM|am|pm)?)|"
    r"open\s+(?:daily\s+)?(?:from\s+)?([0-9:]+\s*(?:AM|PM|am|pm)?\s*(?:to|-)\s*[0-9:]+\s*(?:AM|PM|am|pm)?)|"
    r"operating\s+hours:?\s*([0-9:]+\s*(?:AM|PM|am|pm)?\s*(?:to|-)\s*[0-9:]+\s*[0-9:]*\s*(?:AM|PM|am|pm)?))\b",
    re.IGNORECASE,
)

# Transport Duration regex: 2.5 hours / 45 mins / 2 hrs 30 mins / 1h 15m
DURATION_REGEX = re.compile(
    r"\b(?:(\d+(?:\.\d+)?)\s*(hours?|hrs?|mins?|minutes?)|(\d+)\s*h(?:rs?)?\s*(\d+)\s*m(?:ins?)?)\b",
    re.IGNORECASE,
)

# Visa Status regex: visa required / e-visa / visa on arrival / visa free / no visa required
VISA_REGEX = re.compile(
    r"\b(visa\s+required(?:\s+for\s+[a-zA-Z0-9\s]+)?|e-visa(?:\s+required|\s+available)?|"
    r"visa\s+on\s+arrival|visa\s+free|no\s+visa\s+required)\b",
    re.IGNORECASE,
)

# Address regex: located at / address:
ADDRESS_REGEX = re.compile(
    r"\b(?:located\s+at|address:?)\s+([A-Z0-9\s,.-]{8,100})(?:\.|\n|$)",
    re.IGNORECASE,
)


def extract_prices(text: str) -> list[dict[str, Any]]:
    """Extract structured prices (currency, numerical amount, unit)."""
    results = []
    for match in PRICE_REGEX.finditer(text):
        raw_str = match.group(0).strip()
        # Find numerical digits
        num_match = re.search(r"(\d{1,3}(?:,\d{3})+|\d+)(?:\.\d{1,2})?", raw_str)
        if not num_match:
            continue
        num_str = num_match.group(0).replace(",", "")
        try:
            amount = float(num_str)
        except ValueError:
            continue

        currency = "INR"
        for key, code in CURRENCY_SYMBOL_MAP.items():
            if key.lower() in raw_str.lower():
                currency = code
                break

        unit = None
        lowered = raw_str.lower()
        if "night" in lowered:
            unit = "night"
        elif "day" in lowered:
            unit = "day"
        elif "person" in lowered or "guest" in lowered:
            unit = "person"
        elif "ticket" in lowered:
            unit = "ticket"
        elif "one-way" in lowered or "way" in lowered:
            unit = "one-way"
        elif "round-trip" in lowered or "trip" in lowered:
            unit = "round-trip"

        results.append({
            "type": "price",
            "amount": amount,
            "currency": currency,
            "unit": unit,
            "raw": raw_str,
        })
    return results


def extract_dates(text: str) -> list[dict[str, Any]]:
    """Extract structured dates."""
    results = []
    for match in DATE_REGEX.finditer(text):
        raw_str = match.group(0).strip()
        results.append({
            "type": "date",
            "date_str": raw_str,
            "raw": raw_str,
        })
    return results


def extract_times(text: str) -> list[dict[str, Any]]:
    """Extract structured clock times."""
    results = []
    for match in TIME_REGEX.finditer(text):
        raw_str = match.group(0).strip()
        results.append({
            "type": "time",
            "time_str": raw_str,
            "raw": raw_str,
        })
    return results


def extract_ratings(text: str) -> list[dict[str, Any]]:
    """Extract ratings."""
    results = []
    for match in RATING_REGEX.finditer(text):
        raw_str = match.group(0).strip()
        val_str = match.group(1) or match.group(2) or match.group(3)
        if val_str:
            try:
                score = float(val_str)
                results.append({
                    "type": "rating",
                    "score": score,
                    "max_scale": 5.0,
                    "raw": raw_str,
                })
            except ValueError:
                pass
    return results


def extract_distances(text: str) -> list[dict[str, Any]]:
    """Extract distances."""
    results = []
    for match in DISTANCE_REGEX.finditer(text):
        raw_str = match.group(0).strip()
        val_str = match.group(1)
        unit = match.group(2).lower()
        try:
            val = float(val_str)
            if unit in ("km", "kms", "kilometers", "kilometer"):
                std_unit = "km"
            elif unit in ("m", "meters", "meter"):
                std_unit = "m"
            else:
                std_unit = "miles"
            results.append({
                "type": "distance",
                "value": val,
                "unit": std_unit,
                "raw": raw_str,
            })
        except ValueError:
            pass
    return results


def extract_opening_hours(text: str) -> list[dict[str, Any]]:
    """Extract opening hours."""
    results = []
    for match in OPENING_HOURS_REGEX.finditer(text):
        raw_str = match.group(0).strip()
        opens_at = match.group(1)
        time_range = match.group(2) or match.group(3)
        results.append({
            "type": "opening_hours",
            "opens_at": opens_at,
            "time_range": time_range,
            "raw": raw_str,
        })
    return results


def extract_transport_duration(text: str) -> list[dict[str, Any]]:
    """Extract transport duration."""
    results = []
    for match in DURATION_REGEX.finditer(text):
        raw_str = match.group(0).strip()
        g1, g2, g3, g4 = match.groups()
        minutes = 0.0
        if g1 and g2:
            try:
                val = float(g1)
                if "h" in g2.lower():
                    minutes = val * 60.0
                else:
                    minutes = val
            except ValueError:
                continue
        elif g3 and g4:
            try:
                minutes = float(g3) * 60.0 + float(g4)
            except ValueError:
                continue
        else:
            continue

        results.append({
            "type": "transport_duration",
            "duration_minutes": minutes,
            "formatted": f"{minutes / 60.0:.1f} hours" if minutes >= 60 else f"{int(minutes)} mins",
            "raw": raw_str,
        })
    return results


def extract_visa_status(text: str) -> list[dict[str, Any]]:
    """Extract visa status claims."""
    results = []
    for match in VISA_REGEX.finditer(text):
        raw_str = match.group(0).strip()
        lowered = raw_str.lower()
        if "on arrival" in lowered:
            status = "visa_on_arrival"
        elif "e-visa" in lowered:
            status = "e_visa"
        elif "free" in lowered or "no visa" in lowered:
            status = "visa_free"
        else:
            status = "required"
        results.append({
            "type": "visa_status",
            "status": status,
            "raw": raw_str,
        })
    return results


def extract_addresses(text: str) -> list[dict[str, Any]]:
    """Extract addresses."""
    results = []
    for match in ADDRESS_REGEX.finditer(text):
        raw_str = match.group(0).strip()
        addr_text = match.group(1).strip()
        results.append({
            "type": "address",
            "address": addr_text,
            "raw": raw_str,
        })
    return results


def extract_all_structured_values(text: str) -> dict[str, list[dict[str, Any]]]:
    """Aggregate all extracted structured values from text."""
    return {
        "prices": extract_prices(text),
        "dates": extract_dates(text),
        "times": extract_times(text),
        "ratings": extract_ratings(text),
        "distances": extract_distances(text),
        "opening_hours": extract_opening_hours(text),
        "transport_duration": extract_transport_duration(text),
        "visa_status": extract_visa_status(text),
        "addresses": extract_addresses(text),
    }


# ============================================================================
# 2. NUMERICAL ANTI-HALLUCINATION VERIFIER
# ============================================================================

def _normalize_numbers_in_string(s: str) -> set[float]:
    """Extract all numerical values (floats/ints) from a string for grounding check."""
    # Matches numbers like 4,500, 4500, 4.5, 07:30 -> [7.0, 30.0]
    numbers = set()
    cleaned = re.sub(r"(\d{1,3}),(\d{3})", r"\1\2", s)
    tokens = re.findall(r"\d+(?:\.\d+)?", cleaned)
    for token in tokens:
        try:
            val = float(token)
            numbers.add(val)
        except ValueError:
            pass
    return numbers


def verify_claim_against_snippet(
    claim_text: str,
    structured_values: dict[str, Any],
    snippet: str,
) -> tuple[bool, str]:
    """
    Verifies that all numerical values in claim_text and structured_values exist in snippet.

    Returns:
        (is_verified: bool, reason: str)
    """
    if not snippet or not snippet.strip():
        return False, "Source snippet is empty"

    snippet_nums = _normalize_numbers_in_string(snippet)

    # Gather numbers from structured values
    structured_nums = set()
    for cat, items in structured_values.items():
        if isinstance(items, list):
            for item in items:
                if isinstance(item, dict):
                    for k, v in item.items():
                        if isinstance(v, (int, float)):
                            structured_nums.add(float(v))
                        elif isinstance(v, str):
                            structured_nums.update(_normalize_numbers_in_string(v))

    # Also check numbers directly in claim text if structured values empty
    claim_nums = _normalize_numbers_in_string(claim_text)
    all_required_nums = structured_nums.union(claim_nums)

    if not all_required_nums:
        # Textual claim without numbers: check basic keyword presence
        claim_words = [w.lower() for w in re.findall(r"\w+", claim_text) if len(w) > 3]
        if not claim_words:
            return True, "No numerical figures to verify"
        matches = sum(1 for w in claim_words if w in snippet.lower())
        if matches > 0:
            return True, "Textual claim verified in snippet"
        return False, "Textual claim not found in snippet"

    missing_nums = []
    for num in all_required_nums:
        # Check if num or close float representation exists in snippet
        found = False
        for s_num in snippet_nums:
            if abs(num - s_num) < 0.001:
                found = True
                break
        if not found:
            missing_nums.append(num)

    if missing_nums:
        return False, f"Numerical values {missing_nums} in claim unsupported by snippet"

    return True, "All numerical values verified against snippet"


# ============================================================================
# 3. EVIDENCE EXTRACTION ENGINE CLASS
# ============================================================================

class EvidenceExtractor:
    """
    Engine to extract strongly-typed EvidenceClaim objects from normalized search results.
    """

    def __init__(self, strict_numerical_check: bool = True):
        self.strict_numerical_check = strict_numerical_check

    def extract_claims_from_result(
        self,
        search_result: SearchResult,
        entity_map: dict[str, Entity] | list[Entity] | None = None,
        category_hint: ResearchCategory | str | None = None,
        provenance: str = "",
    ) -> list[EvidenceClaim]:
        """Extract EvidenceClaim instances from a single SearchResult."""
        snippet = search_result.snippet or ""
        if not snippet:
            return []

        source = search_result.source
        source_url = source.url
        authority = source.authority if source.authority != SourceAuthority.UNKNOWN else SourceAuthority.COMMUNITY
        retrieved_at = source.retrieval_timestamp
        published_at = source.publication_timestamp

        # Determine category
        cat = ResearchCategory.GENERAL
        if category_hint:
            if isinstance(category_hint, ResearchCategory):
                cat = category_hint
            elif isinstance(category_hint, str):
                try:
                    cat = ResearchCategory(category_hint.lower())
                except ValueError:
                    pass

        # Split snippet into sentences for candidate claim extraction
        sentences = [s.strip() for s in re.split(r"[.\n;]+", snippet) if len(s.strip()) > 10]
        if not sentences:
            sentences = [snippet]

        claims: list[EvidenceClaim] = []

        # Find matching entity_id if entities provided
        matched_entity_id = None
        if entity_map:
            entities = list(entity_map.values()) if isinstance(entity_map, dict) else entity_map
            for ent in entities:
                ent_name = ent.canonical_name or ent.name
                if ent_name and ent_name.lower() in (source.title + " " + snippet).lower():
                    matched_entity_id = ent.entity_id
                    break

        for sentence in sentences:
            structured = extract_all_structured_values(sentence)

            # Check if sentence has any structured value or strong assertion
            has_structured = any(len(v) > 0 for v in structured.values())
            if not has_structured and len(sentence) < 20:
                continue

            # Verify against snippet
            is_verified, reason = verify_claim_against_snippet(sentence, structured, snippet)

            if not is_verified and self.strict_numerical_check:
                confidence = ConfidenceLevel.UNVERIFIED
            else:
                if authority == SourceAuthority.OFFICIAL:
                    confidence = ConfidenceLevel.HIGH
                elif authority in (SourceAuthority.STRUCTURED_PROVIDER, SourceAuthority.EDITORIAL):
                    confidence = ConfidenceLevel.MEDIUM
                elif authority == SourceAuthority.COMMUNITY:
                    confidence = ConfidenceLevel.LOW
                else:
                    confidence = ConfidenceLevel.MEDIUM

            # Construct supporting Evidence
            ev = Evidence(
                source=source,
                snippet=sentence,
                relevance_score=0.9 if is_verified else 0.4,
                confidence_level=confidence,
            )

            # Active category detection if default general
            final_cat = cat
            if final_cat == ResearchCategory.GENERAL:
                if structured.get("prices") or structured.get("transport_duration"):
                    final_cat = ResearchCategory.BUDGET_CRITICAL
                elif structured.get("visa_status"):
                    final_cat = ResearchCategory.VISA
                elif structured.get("opening_hours"):
                    final_cat = ResearchCategory.ATTRACTION

            claim = EvidenceClaim(
                claim_id=str(uuid.uuid4()),
                claim_text=sentence,
                structured_values=structured,
                category=final_cat,
                confidence=confidence,
                authority_score=0.9 if authority == SourceAuthority.OFFICIAL else 0.6,
                composite_confidence=0.9 if confidence == ConfidenceLevel.HIGH else (0.6 if confidence == ConfidenceLevel.MEDIUM else 0.3),
                entity_id=matched_entity_id,
                entity_ids=[matched_entity_id] if matched_entity_id else [],
                source_url=source_url,
                source_authority=authority,
                retrieved_at=retrieved_at,
                published_at=published_at,
                evidence_excerpt=sentence,
                provenance=provenance or search_result.query_id or "search_result",
                supporting_evidence=[ev],
            )
            claims.append(claim)

        return claims

    def extract_evidence_claims(
        self,
        search_results: list[SearchResult],
        entity_map: dict[str, Entity] | list[Entity] | None = None,
        category_hint: ResearchCategory | str | None = None,
        provenance: str = "",
    ) -> list[EvidenceClaim]:
        """Extract claims across multiple search results."""
        all_claims = []
        for res in search_results:
            claims = self.extract_claims_from_result(
                search_result=res,
                entity_map=entity_map,
                category_hint=category_hint,
                provenance=provenance,
            )
            all_claims.extend(claims)
        return all_claims


# Module convenience interface
def extract_evidence_claims(
    search_results: list[SearchResult],
    entity_map: dict[str, Entity] | list[Entity] | None = None,
    category_hint: ResearchCategory | str | None = None,
    provenance: str = "",
) -> list[EvidenceClaim]:
    """Convenience function for evidence claim extraction."""
    extractor = EvidenceExtractor()
    return extractor.extract_evidence_claims(
        search_results=search_results,
        entity_map=entity_map,
        category_hint=category_hint,
        provenance=provenance,
    )
