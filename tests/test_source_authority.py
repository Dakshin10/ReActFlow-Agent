"""
tests/test_source_authority.py
------------------------------
Unit test suite for Vazhikaatti_AI Source Authority Engine.
"""

import pytest

from schemas.research_schema import SourceAuthority, Source, FindingConfidence, ResearchFinding
from services.source_authority import (
    extract_domain,
    evaluate_source_authority,
    calculate_composite_confidence,
    register_custom_authority_rule,
    AUTHORITY_SCORES,
)
from agents.research_agent import compute_finding_confidence


def test_domain_extraction():
    """Tests URL domain extraction and normalization."""
    assert extract_domain("https://www.japan.travel/en/visa/") == "japan.travel"
    assert extract_domain("http://irctc.co.in/nget/train-search") == "irctc.co.in"
    assert extract_domain("maps.google.com/maps?q=tokyo") == "maps.google.com"
    assert extract_domain("") == ""


def test_official_domain_classification():
    """Tests classification of official government, railway, airline, and tourism board domains."""
    res1 = evaluate_source_authority("https://japan.travel/en/visa/")
    assert res1["authority"] == SourceAuthority.OFFICIAL
    assert res1["score"] == 0.95
    assert res1["domain"] == "japan.travel"

    res2 = evaluate_source_authority("https://www.indianrail.gov.in/enquiry.html")
    assert res2["authority"] == SourceAuthority.OFFICIAL
    assert res2["score"] == 0.95

    res3 = evaluate_source_authority("https://airindia.com/booking")
    assert res3["authority"] == SourceAuthority.OFFICIAL
    assert res3["score"] == 0.95


def test_structured_provider_classification():
    """Tests classification of structured travel booking engines and OTAs."""
    res1 = evaluate_source_authority("https://www.booking.com/hotel/jp/tokyo.html")
    assert res1["authority"] == SourceAuthority.STRUCTURED_PROVIDER
    assert res1["score"] == 0.85

    res2 = evaluate_source_authority("https://www.redbus.in/bus-tickets/chennai-to-bangalore")
    assert res2["authority"] == SourceAuthority.STRUCTURED_PROVIDER
    assert res2["score"] == 0.85


def test_editorial_domain_classification():
    """Tests classification of editorial travel publications and guidebooks."""
    res1 = evaluate_source_authority("https://www.lonelyplanet.com/japan/tokyo")
    assert res1["authority"] == SourceAuthority.EDITORIAL
    assert res1["score"] == 0.70

    res2 = evaluate_source_authority("https://www.cntraveler.com/story/best-hotels-in-paris")
    assert res2["authority"] == SourceAuthority.EDITORIAL
    assert res2["score"] == 0.70


def test_community_domain_classification():
    """Tests classification of community forums, blogs, and user Q&A."""
    res1 = evaluate_source_authority("https://www.reddit.com/r/JapanTravel/comments/12345/")
    assert res1["authority"] == SourceAuthority.COMMUNITY
    assert res1["score"] == 0.40

    res2 = evaluate_source_authority("https://www.tripadvisor.com/ShowTopic-g298184-i861-k14205-Tokyo.html")
    assert res2["authority"] == SourceAuthority.COMMUNITY
    assert res2["score"] == 0.40


def test_unknown_domain_classification():
    """Tests defaulting to UNKNOWN for unclassified generic domains."""
    res = evaluate_source_authority("https://some-random-unknown-travel-site-99.net/info")
    assert res["authority"] == SourceAuthority.UNKNOWN
    assert res["score"] == 0.50


def test_custom_rule_registration():
    """Tests dynamic custom rule registration."""
    register_custom_authority_rule(
        domain_pattern="mycustompartner.org",
        authority=SourceAuthority.OFFICIAL,
        score=0.98,
        reason="Custom partner rule",
    )
    res = evaluate_source_authority("https://info.mycustompartner.org/destinations")
    assert res["authority"] == SourceAuthority.OFFICIAL
    assert res["score"] == 0.98
    assert res["reason"] == "Custom partner rule"


def test_composite_confidence_calculator():
    """Tests multi-signal composite confidence calculation."""
    # High authority official source without contradictions
    c1 = calculate_composite_confidence(
        authority_score=0.95,
        relevance_score=1.0,
        freshness_score=1.0,
        agreement_score=1.0,
        completeness_score=0.9,
    )
    assert c1 >= 0.90

    # Low authority community source with contradiction penalty
    c2 = calculate_composite_confidence(
        authority_score=0.40,
        relevance_score=0.8,
        freshness_score=1.0,
        agreement_score=0.4,  # penalized for contradictions
        completeness_score=0.5,
    )
    assert c2 < 0.60
    assert c2 > 0.0


def test_source_auto_authority_population():
    """Tests auto-population of authority in Source model upon instantiation."""
    src = Source(url="https://japan.travel/en/visa/", title="Official Visa Guide")
    assert src.publisher_domain == "japan.travel"
    assert src.authority == SourceAuthority.OFFICIAL


def test_compute_finding_confidence_with_source_authority():
    """Tests research_agent.compute_finding_confidence incorporating Source Authority."""
    fc = FindingConfidence(finding="Visa guidelines", category="visa", source_count=2, has_contradictions=False)
    src_official = Source(url="https://japan.travel/visa")
    src_booking = Source(url="https://booking.com/info")

    result_fc = compute_finding_confidence(fc, sources=[src_official, src_booking])
    assert result_fc.confidence > 0.70
