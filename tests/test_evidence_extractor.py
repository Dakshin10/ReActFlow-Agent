"""
tests/test_evidence_extractor.py
---------------------------------
Unit tests for Vazhikaatti_AI Evidence Extraction Engine.
"""

import pytest
from datetime import datetime, timezone

from schemas.research_schema import (
    ConfidenceLevel,
    Entity,
    EntityType,
    EvidenceClaim,
    ResearchCategory,
    SearchResult,
    Source,
    SourceAuthority,
)
from services.evidence_extractor import (
    EvidenceExtractor,
    extract_all_structured_values,
    extract_distances,
    extract_evidence_claims,
    extract_opening_hours,
    extract_prices,
    extract_ratings,
    extract_times,
    extract_transport_duration,
    extract_visa_status,
    verify_claim_against_snippet,
)


def test_extract_prices():
    """Tests structured price extraction."""
    text = "Hotel Taj Exotica costs ₹4,500/night for a deluxe sea view room."
    prices = extract_prices(text)
    assert len(prices) == 1
    assert prices[0]["amount"] == 4500.0
    assert prices[0]["currency"] == "INR"
    assert prices[0]["unit"] == "night"

    usd_text = "Standard room is $120 per day."
    usd_prices = extract_prices(usd_text)
    assert len(usd_prices) == 1
    assert usd_prices[0]["amount"] == 120.0
    assert usd_prices[0]["currency"] == "USD"
    assert usd_prices[0]["unit"] == "day"


def test_extract_dates_times():
    """Tests date and time extractions."""
    text = "Flight 6E-204 departs at 07:30 on 2026-10-15."
    structured = extract_all_structured_values(text)

    assert len(structured["times"]) == 1
    assert structured["times"][0]["time_str"] == "07:30"

    assert len(structured["dates"]) == 1
    assert structured["dates"][0]["date_str"] == "2026-10-15"


def test_extract_ratings_distances():
    """Tests rating and distance extractions."""
    text = "The resort is 12 km from the airport and has a 4.5/5 rating."
    ratings = extract_ratings(text)
    assert len(ratings) == 1
    assert ratings[0]["score"] == 4.5

    distances = extract_distances(text)
    assert len(distances) == 1
    assert distances[0]["value"] == 12.0
    assert distances[0]["unit"] == "km"


def test_extract_opening_hours_duration():
    """Tests opening hours and transport duration extractions."""
    text = "Aguada Fort opens at 9:00 AM. Travel duration by taxi is 2.5 hours."

    opening = extract_opening_hours(text)
    assert len(opening) == 1
    assert opening[0]["opens_at"] == "9:00 AM"

    duration = extract_transport_duration(text)
    assert len(duration) == 1
    assert duration[0]["duration_minutes"] == 150.0


def test_extract_visa_status():
    """Tests visa status extraction."""
    text = "Visa required for Indian passport holders traveling to Japan."
    visa = extract_visa_status(text)
    assert len(visa) == 1
    assert visa[0]["status"] == "required"


def test_numerical_hallucination_detection():
    """Tests that claims containing unsupported numerical values are flagged UNVERIFIED."""
    snippet = "Hotel Grand is located in North Goa near Calangute beach."

    # Claim asserts price ₹4,500/night which is NOT in snippet
    fake_claim_text = "Hotel Grand costs ₹4,500/night."
    fake_structured = {"prices": [{"type": "price", "amount": 4500.0, "currency": "INR"}]}

    is_verified, reason = verify_claim_against_snippet(fake_claim_text, fake_structured, snippet)
    assert is_verified is False
    assert "Numerical values" in reason or "unsupported" in reason

    # Extractor output should mark this UNVERIFIED
    source = Source(url="https://example.com/hotel", title="Hotel Review")
    sr = SearchResult(source=source, snippet=snippet)

    extractor = EvidenceExtractor(strict_numerical_check=True)
    claims = extractor.extract_claims_from_result(sr)

    for claim in claims:
        if "4500" in claim.claim_text:
            assert claim.confidence == ConfidenceLevel.UNVERIFIED


def test_provenance_and_authority_preservation():
    """Tests that evidence claim captures all 12 requested attributes."""
    source = Source(
        url="https://goa.gov.in/attractions",
        title="Official Goa Tourism Portal",
        authority=SourceAuthority.OFFICIAL,
        retrieval_timestamp="2026-09-10T12:00:00Z",
        publication_timestamp="2026-01-01T00:00:00Z",
    )
    snippet = "Aguada Fort opens at 9:00 AM daily. Entry fee is ₹50 per person."
    sr = SearchResult(query_id="query_123", source=source, snippet=snippet)

    claims = extract_evidence_claims([sr], provenance="planner_task_attractions")
    assert len(claims) >= 1

    claim = claims[0]
    # Check all 12 attributes:
    assert claim.claim_id is not None
    assert claim.category in (ResearchCategory.ATTRACTION, ResearchCategory.BUDGET_CRITICAL, ResearchCategory.GENERAL)
    assert claim.claim_text is not None
    assert isinstance(claim.structured_values, dict)
    assert claim.source_url == "https://goa.gov.in/attractions"
    assert claim.source_authority == SourceAuthority.OFFICIAL
    assert claim.retrieved_at == "2026-09-10T12:00:00Z"
    assert claim.published_at == "2026-01-01T00:00:00Z"
    assert claim.confidence == ConfidenceLevel.HIGH
    assert claim.evidence_excerpt is not None
    assert claim.provenance == "planner_task_attractions"


def test_entity_linking():
    """Tests linking of extracted claims to entity IDs."""
    entity = Entity(
        entity_id="entity_hotel_x",
        name="Hotel Taj Exotica",
        canonical_name="Hotel Taj Exotica",
        entity_type=EntityType.HOTEL,
    )

    source = Source(url="https://booking.com/taj", authority=SourceAuthority.STRUCTURED_PROVIDER)
    snippet = "Hotel Taj Exotica costs ₹4,500/night with sea view."
    sr = SearchResult(source=source, snippet=snippet)

    claims = extract_evidence_claims([sr], entity_map=[entity])
    assert len(claims) >= 1
    assert claims[0].entity_id == "entity_hotel_x"
    assert "entity_hotel_x" in claims[0].entity_ids


def test_user_prompt_examples():
    """Tests exact examples provided in the specification prompt."""
    # Example 1: "Hotel X costs ₹4,500/night."
    t1 = "Hotel X costs ₹4,500/night."
    s1 = extract_all_structured_values(t1)
    assert len(s1["prices"]) == 1
    assert s1["prices"][0]["amount"] == 4500.0
    assert s1["prices"][0]["currency"] == "INR"
    assert s1["prices"][0]["unit"] == "night"

    # Example 2: "Fort opens at 9:00 AM."
    t2 = "Fort opens at 9:00 AM."
    s2 = extract_all_structured_values(t2)
    assert len(s2["opening_hours"]) == 1 or len(s2["times"]) == 1

    # Example 3: "Flight departs at 07:30."
    t3 = "Flight departs at 07:30."
    s3 = extract_all_structured_values(t3)
    assert len(s3["times"]) == 1
    assert s3["times"][0]["time_str"] == "07:30"

    # Example 4: "Visa required for passport X."
    t4 = "Visa required for passport X."
    s4 = extract_all_structured_values(t4)
    assert len(s4["visa_status"]) == 1
    assert s4["visa_status"][0]["status"] == "required"


def test_extract_addresses():
    """Tests address extraction parser."""
    text = "The gallery is located at 123 Heritage Lane, Fontainhas, Goa."
    vals = extract_all_structured_values(text)
    assert len(vals["addresses"]) == 1
    assert "123 Heritage Lane" in vals["addresses"][0]["address"]


def test_numerical_mismatch_flagged_unverified():
    """Tests that mismatched numbers in candidate claim lead to UNVERIFIED confidence."""
    snippet = "Flight 101 ticket costs $150 per seat."
    # Claim asserts $200 instead of $150
    claim_text = "Flight 101 ticket costs $200 per seat."
    structured = {"prices": [{"type": "price", "amount": 200.0, "currency": "USD"}]}

    is_verified, reason = verify_claim_against_snippet(claim_text, structured, snippet)
    assert is_verified is False
    assert "Numerical values [200.0]" in reason or "unsupported" in reason


def test_empty_or_unverifiable_snippet():
    """Tests handling when snippet is empty or contains no verifiable claims."""
    source = Source(url="https://empty.example.com", title="Empty Page")
    sr = SearchResult(source=source, snippet="")

    extractor = EvidenceExtractor()
    claims = extractor.extract_claims_from_result(sr)
    assert claims == []

    # Claim against empty snippet should fail verification
    is_verified, reason = verify_claim_against_snippet("Hotel costs ₹4500", {}, "")
    assert is_verified is False
    assert "empty" in reason.lower()

