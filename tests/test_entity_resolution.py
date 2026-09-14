"""
tests/test_entity_resolution.py
--------------------------------
Unit test suite for Vazhikaatti_AI Entity Resolution Service.
"""

import pytest

from schemas.research_schema import Entity, EntityType, EvidenceClaim, ResearchFinding
from services.entity_resolution import (
    haversine_distance,
    normalize_entity_name,
    calculate_deterministic_similarity,
    resolve_entity,
    resolve_and_deduplicate_entities,
)


def test_alias_resolution():
    """Tests that brand name variations and aliases resolve to the same canonical entity."""
    e1 = Entity(
        canonical_name="Taj Mahal Palace, Mumbai",
        aliases=["The Taj Mahal Palace", "Taj Hotel Mumbai"],
        category="hotels",
        coordinates=(18.9217, 72.8332),
        address="Apollo Bunder, Colaba, Mumbai, Maharashtra 400018",
    )
    e2 = Entity(
        canonical_name="Taj Hotel Mumbai",
        category="hotels",
        coordinates=(18.9220, 72.8335),
        address="Mumbai, Maharashtra",
    )

    similarity = calculate_deterministic_similarity(e1, e2)
    assert similarity["score"] >= 0.80

    resolved, is_new = resolve_entity(e2, [e1])
    assert is_new is False
    assert resolved.entity_id == e1.entity_id
    assert "Taj Hotel Mumbai" in e1.aliases or e1.canonical_name == "Taj Mahal Palace, Mumbai"


def test_spelling_variations_and_abbreviations():
    """Tests resolution across spelling variations and abbreviations."""
    e1 = Entity(
        canonical_name="Chhatrapati Shivaji Maharaj Terminus",
        aliases=["CST Station"],
        category="railway_stations",
        coordinates=(18.9400, 72.8353),
        address="Fort, Mumbai",
    )
    e2 = Entity(
        canonical_name="CST Railway Station",
        category="railway_stations",
        coordinates=(18.9398, 72.8350),
        address="Mumbai",
    )

    similarity = calculate_deterministic_similarity(e1, e2)
    assert similarity["score"] >= 0.70

    resolved_list = resolve_and_deduplicate_entities([e1, e2])
    assert len(resolved_list) == 1
    assert "CST Railway Station" in resolved_list[0].aliases or resolved_list[0].canonical_name == "Chhatrapati Shivaji Maharaj Terminus"


def test_same_name_different_locations():
    """Tests that same-named hotel/brand chains in different cities are NOT merged."""
    hyatt_mumbai = Entity(
        canonical_name="Hyatt Regency Mumbai",
        category="hotels",
        coordinates=(19.1022, 72.8681),  # Mumbai coords
        address="Sahar Airport Road, Mumbai",
    )
    hyatt_delhi = Entity(
        canonical_name="Hyatt Regency Delhi",
        category="hotels",
        coordinates=(28.5694, 77.1856),  # Delhi coords (~1150 km away)
        address="Bhikaiji Cama Place, New Delhi",
    )

    similarity = calculate_deterministic_similarity(hyatt_mumbai, hyatt_delhi)
    assert similarity["score"] == 0.0
    assert "city mismatch" in similarity["reason"].lower() or "distance" in similarity["reason"].lower()

    resolved_list = resolve_and_deduplicate_entities([hyatt_mumbai, hyatt_delhi])
    assert len(resolved_list) == 2


def test_multi_provider_entity_merging():
    """Tests merging entity findings from multiple providers (Tavily + SerpAPI)."""
    tavily_hotel = Entity(
        canonical_name="Grand Hyatt Goa",
        category="hotels",
        official_url="https://hyatt.com/en-US/hotel/india/grand-hyatt-goa/goagh",
        external_ids={"tripadvisor_id": "ta_12345"},
        address="Bambolim, Goa",
    )
    serpapi_hotel = Entity(
        canonical_name="Grand Hyatt Resort Goa",
        category="hotels",
        official_url="https://hyatt.com/en-US/hotel/india/grand-hyatt-goa/goagh",
        external_ids={"google_place_id": "g_place_67890"},
        address="Goa",
    )

    resolved, is_new = resolve_entity(serpapi_hotel, [tavily_hotel])

    assert is_new is False
    assert resolved.entity_id == tavily_hotel.entity_id
    assert resolved.external_ids.get("tripadvisor_id") == "ta_12345"
    assert resolved.external_ids.get("google_place_id") == "g_place_67890"


def test_haversine_distance_calculation():
    """Tests Haversine geographic distance calculation."""
    # Mumbai to Delhi distance (~1150 km)
    mumbai = (19.0760, 72.8777)
    delhi = (28.6139, 77.2090)
    dist = haversine_distance(mumbai, delhi)

    assert dist is not None
    assert 1100.0 <= dist <= 1200.0


def test_entity_ids_integration_in_claims_and_findings():
    """Tests integration of entity IDs into EvidenceClaim and ResearchFinding models."""
    entity = Entity(canonical_name="Kerala Backwaters", category="attractions")
    claim = EvidenceClaim(claim_text="Houseboat tours operate daily", entity_ids=[entity.entity_id])
    finding = ResearchFinding(finding_text="Houseboat tours operate daily", entity_ids=[entity.entity_id])

    assert claim.entity_ids[0] == entity.entity_id
    assert finding.entity_ids[0] == entity.entity_id
