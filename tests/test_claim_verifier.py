"""
tests/test_claim_verifier.py
-----------------------------
Unit test suite for Vazhikaatti_AI Cross-Source Claim Verification Engine.
"""

from datetime import datetime, timezone
import pytest

from schemas.research_schema import (
    ConfidenceLevel,
    Evidence,
    EvidenceClaim,
    ResearchCategory,
    Source,
    SourceAuthority,
    VerifiedClaim,
)
from services.claim_verifier import (
    ClaimVerifier,
    VerificationConfig,
    calculate_source_freshness,
    verify_claims,
)


def test_agreement_multi_source():
    """Tests that multiple independent sources agreeing on a value increases confidence."""
    src1 = Source(
        url="https://japan.travel/en/museum",
        title="Japan Tourism Official",
        authority=SourceAuthority.OFFICIAL,
        retrieval_timestamp="2026-09-01T00:00:00Z",
    )
    src2 = Source(
        url="https://booking.com/museum-tokyo",
        title="Booking.com Tokyo",
        authority=SourceAuthority.STRUCTURED_PROVIDER,
        retrieval_timestamp="2026-09-01T00:00:00Z",
    )

    claim1 = EvidenceClaim(
        claim_text="Museum open 09:00–17:00",
        structured_values={"opening_hours": [{"opens": "09:00 AM", "closes": "05:00 PM"}]},
        category=ResearchCategory.ATTRACTION,
        confidence=ConfidenceLevel.HIGH,
        supporting_evidence=[Evidence(source=src1, snippet="Museum open 09:00–17:00")],
        entity_id="entity_museum_tokyo",
    )

    claim2 = EvidenceClaim(
        claim_text="Museum open 09:00 to 17:00 daily",
        structured_values={"opening_hours": [{"opens": "09:00 AM", "closes": "05:00 PM"}]},
        category=ResearchCategory.ATTRACTION,
        confidence=ConfidenceLevel.HIGH,
        supporting_evidence=[Evidence(source=src2, snippet="Museum open 09:00 to 17:00 daily")],
        entity_id="entity_museum_tokyo",
    )

    verified_list = verify_claims([claim1, claim2])
    assert len(verified_list) == 1

    vc = verified_list[0]
    assert vc.has_conflict is False
    assert vc.conflict_status == "AGREEMENT"
    assert vc.confidence in (ConfidenceLevel.HIGH, ConfidenceLevel.MEDIUM)
    assert vc.confidence_score >= 0.75
    assert len(vc.sources) == 2
    assert "Verified with high confidence across 2 independent sources" in vc.reason


def test_disagreement_creates_conflict():
    """
    Tests conflicting claims:
      Source A: Museum open 09:00–17:00
      Source B: Museum open 10:00–18:00
    Must return Conflict object, conflict status, sources, values, authority comparison, recommended value, and reason.
    Must NOT silently select one.
    """
    src_a = Source(
        url="https://official-museum.jp",
        title="Official Museum Site",
        authority=SourceAuthority.OFFICIAL,
        retrieval_timestamp="2026-09-01T00:00:00Z",
    )
    src_b = Source(
        url="https://tokyo-travel-guide.com",
        title="Tokyo Travel Blog",
        authority=SourceAuthority.EDITORIAL,
        retrieval_timestamp="2026-09-01T00:00:00Z",
    )

    claim_a = EvidenceClaim(
        claim_text="Museum open 09:00–17:00",
        structured_values={"opening_hours": [{"raw": "09:00–17:00", "opens": "09:00 AM", "closes": "05:00 PM"}]},
        category=ResearchCategory.ATTRACTION,
        confidence=ConfidenceLevel.HIGH,
        supporting_evidence=[Evidence(source=src_a, snippet="Museum open 09:00–17:00")],
        entity_id="entity_museum_tokyo",
    )

    claim_b = EvidenceClaim(
        claim_text="Museum open 10:00–18:00",
        structured_values={"opening_hours": [{"raw": "10:00–18:00", "opens": "10:00 AM", "closes": "06:00 PM"}]},
        category=ResearchCategory.ATTRACTION,
        confidence=ConfidenceLevel.HIGH,
        supporting_evidence=[Evidence(source=src_b, snippet="Museum open 10:00–18:00")],
        entity_id="entity_museum_tokyo",
    )

    verified_list = verify_claims([claim_a, claim_b])
    assert len(verified_list) == 1

    vc = verified_list[0]
    assert vc.has_conflict is True
    assert vc.conflict_status == "CONFLICT"
    assert vc.conflict is not None
    assert len(vc.sources) == 2
    assert len(vc.values) == 2

    # Check required return attributes
    assert "official_sources_count" in vc.authority_comparison
    assert "unofficial_sources_count" in vc.authority_comparison
    assert "discrepancy" in vc.authority_comparison
    assert vc.recommended_value is not None
    assert "Conflict detected" in vc.reason


def test_stale_source_freshness_weighting():
    """
    Tests that a stale official source (2 years old) does NOT automatically override
    a recent editorial source (updated 3 days ago).
    Freshness weighting adjusts recommendation.
    """
    now = datetime(2026, 9, 10, 12, 0, tzinfo=timezone.utc)

    # Official source published 2 years ago (2024-01-01)
    src_stale_official = Source(
        url="https://govt-museum.gov.in",
        title="Govt Museum Portal",
        authority=SourceAuthority.OFFICIAL,
        publication_timestamp="2024-01-01T00:00:00Z",
    )
    # Recent editorial guide published 3 days ago (2026-09-07)
    src_fresh_editorial = Source(
        url="https://lonelyplanet.com/museum-updates-2026",
        title="Lonely Planet 2026 Guide",
        authority=SourceAuthority.EDITORIAL,
        publication_timestamp="2026-09-07T00:00:00Z",
    )

    claim_stale = EvidenceClaim(
        claim_text="Ticket costs ₹100",
        structured_values={"prices": [{"amount": 100.0, "currency": "INR"}]},
        category=ResearchCategory.BUDGET_CRITICAL,
        supporting_evidence=[Evidence(source=src_stale_official, snippet="Ticket costs ₹100")],
        entity_id="entity_museum_123",
    )

    claim_fresh = EvidenceClaim(
        claim_text="Ticket costs ₹250",
        structured_values={"prices": [{"amount": 250.0, "currency": "INR"}]},
        category=ResearchCategory.BUDGET_CRITICAL,
        supporting_evidence=[Evidence(source=src_fresh_editorial, snippet="Ticket costs ₹250")],
        entity_id="entity_museum_123",
    )

    freshness_stale = calculate_source_freshness(publication_timestamp="2024-01-01T00:00:00Z", current_dt=now)
    freshness_fresh = calculate_source_freshness(publication_timestamp="2026-09-07T00:00:00Z", current_dt=now)

    assert freshness_fresh > freshness_stale
    assert freshness_stale <= 0.50
    assert freshness_fresh >= 0.95

    # Run verifier with current_dt
    verifier = ClaimVerifier()
    verified_list = verifier.verify_claims([claim_stale, claim_fresh], current_dt=now)
    assert len(verified_list) == 1

    vc = verified_list[0]
    assert vc.has_conflict is True
    # Recommended value should favor the fresh information due to freshness weighting
    assert vc.recommended_value == claim_fresh.structured_values


def test_official_vs_unofficial():
    """Tests authority comparison between official and community sources."""
    src_official = Source(
        url="https://japan.travel/visa",
        title="Official Visa Portal",
        authority=SourceAuthority.OFFICIAL,
        retrieval_timestamp="2026-09-01T00:00:00Z",
    )
    src_community = Source(
        url="https://reddit.com/r/travel/visa_discussion",
        title="Reddit Travel Thread",
        authority=SourceAuthority.COMMUNITY,
        retrieval_timestamp="2026-09-01T00:00:00Z",
    )

    claim_off = EvidenceClaim(
        claim_text="e-Visa required for stay up to 14 days",
        structured_values={"visa_status": [{"status": "e_visa"}]},
        category=ResearchCategory.VISA,
        supporting_evidence=[Evidence(source=src_official, snippet="e-Visa required for stay up to 14 days")],
        entity_id="entity_japan_visa",
    )

    claim_comm = EvidenceClaim(
        claim_text="Visa on arrival available",
        structured_values={"visa_status": [{"status": "visa_on_arrival"}]},
        category=ResearchCategory.VISA,
        supporting_evidence=[Evidence(source=src_community, snippet="Visa on arrival available")],
        entity_id="entity_japan_visa",
    )

    verified_list = verify_claims([claim_off, claim_comm])
    vc = verified_list[0]

    assert vc.has_conflict is True
    assert vc.authority_comparison["official_sources_count"] == 1
    assert vc.authority_comparison["unofficial_sources_count"] == 1
    # Official source authority score (0.95) higher than community (0.40)
    assert vc.recommended_value == claim_off.structured_values


def test_single_source_claim():
    """Tests that claims supported by only a single source have reduced confidence penalty applied."""
    src = Source(
        url="https://someblog.com/hotel-review",
        title="Random Travel Blog",
        authority=SourceAuthority.COMMUNITY,
        retrieval_timestamp="2026-09-01T00:00:00Z",
    )

    claim = EvidenceClaim(
        claim_text="Hotel costs ₹3,000/night",
        structured_values={"prices": [{"amount": 3000.0, "currency": "INR"}]},
        category=ResearchCategory.BUDGET_CRITICAL,
        supporting_evidence=[Evidence(source=src, snippet="Hotel costs ₹3,000/night")],
        entity_id="entity_hotel_single",
    )

    config = VerificationConfig(single_source_penalty=0.20)
    verifier = ClaimVerifier(config=config)

    verified_list = verifier.verify_claims([claim])
    vc = verified_list[0]

    assert vc.has_conflict is False
    assert vc.conflict_status == "SINGLE_SOURCE"
    assert vc.confidence_score <= 0.65
    assert "Single source claim" in vc.reason


def test_missing_evidence():
    """Tests that claims lacking evidence snippet or marked UNVERIFIED return UNVERIFIED confidence."""
    claim_unverified = EvidenceClaim(
        claim_text="Flight ticket costs ₹2,000",
        structured_values={"prices": [{"amount": 2000.0, "currency": "INR"}]},
        category=ResearchCategory.TRANSPORT,
        confidence=ConfidenceLevel.UNVERIFIED,
        supporting_evidence=[],
        entity_id="entity_flight_missing",
    )

    verified_list = verify_claims([claim_unverified])
    vc = verified_list[0]

    assert vc.has_conflict is False
    assert vc.conflict_status == "UNVERIFIED"
    assert vc.confidence == ConfidenceLevel.UNVERIFIED
    assert vc.confidence_score == 0.0
    assert vc.recommended_value is None
    assert "lacks verifiable source snippet evidence" in vc.reason
