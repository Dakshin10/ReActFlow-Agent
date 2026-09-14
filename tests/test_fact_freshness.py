"""
tests/test_fact_freshness.py
-----------------------------
Unit tests for Vazhikaatti_AI Travel Fact Freshness Engine.
"""

from datetime import datetime, timedelta, timezone
import pytest

from schemas.research_schema import EvidenceClaim, FreshnessStatus, ResearchCategory, Source
from services.fact_freshness import (
    FactFreshnessEngine,
    FreshnessConfig,
    TTLThresholds,
    can_reuse_cached_fact,
    evaluate_claim_freshness,
    evaluate_freshness,
)


@pytest.fixture
def mock_now():
    """Fixed reference datetime for mocked timestamp evaluations: 2026-09-10T12:00:00Z."""
    return datetime(2026, 9, 10, 12, 0, 0, tzinfo=timezone.utc)


def test_flight_prices_freshness_statuses(mock_now):
    """
    Tests flight_prices freshness evaluation (fresh <= 1h, aging <= 6h, stale > 6h).
    """
    # 30 mins ago -> FRESH
    ts_fresh = (mock_now - timedelta(minutes=30)).isoformat()
    assert evaluate_freshness("flight_prices", retrieved_at=ts_fresh, current_dt=mock_now) == FreshnessStatus.FRESH

    # 3 hours ago -> AGING
    ts_aging = (mock_now - timedelta(hours=3)).isoformat()
    assert evaluate_freshness("flight_prices", retrieved_at=ts_aging, current_dt=mock_now) == FreshnessStatus.AGING

    # 10 hours ago -> STALE
    ts_stale = (mock_now - timedelta(hours=10)).isoformat()
    assert evaluate_freshness("flight_prices", retrieved_at=ts_stale, current_dt=mock_now) == FreshnessStatus.STALE


def test_all_8_fact_types(mock_now):
    """Tests freshness evaluation across all 8 travel fact categories."""
    fact_types = [
        "flight_prices",
        "hotel_prices",
        "weather",
        "opening_hours",
        "visa_rules",
        "transport_schedules",
        "attractions",
        "destination_descriptions",
    ]

    # Recent timestamp (5 mins ago) should be FRESH for all fact types
    recent_ts = (mock_now - timedelta(minutes=5)).isoformat()
    for ft in fact_types:
        status = evaluate_freshness(ft, retrieved_at=recent_ts, current_dt=mock_now)
        assert status == FreshnessStatus.FRESH, f"Expected FRESH for {ft}, got {status}"

    # Very old timestamp (5 years ago) should be STALE for all fact types
    old_ts = (mock_now - timedelta(days=5 * 365)).isoformat()
    for ft in fact_types:
        status = evaluate_freshness(ft, retrieved_at=old_ts, current_dt=mock_now)
        assert status == FreshnessStatus.STALE, f"Expected STALE for {ft}, got {status}"


def test_unknown_freshness(mock_now):
    """Tests that missing or invalid timestamps yield UNKNOWN status."""
    assert evaluate_freshness("weather", retrieved_at="", current_dt=mock_now) == FreshnessStatus.UNKNOWN
    assert evaluate_freshness("hotel_prices", retrieved_at=None, published_at=None, current_dt=mock_now) == FreshnessStatus.UNKNOWN
    assert evaluate_freshness("visa_rules", retrieved_at="not_a_timestamp", current_dt=mock_now) == FreshnessStatus.UNKNOWN


def test_cache_reuse_determination(mock_now):
    """Tests that can_reuse_cached_fact correctly determines reusability."""
    # 2 hours ago for weather (fresh=3h, aging=12h) -> FRESH
    weather_fresh_ts = (mock_now - timedelta(hours=2)).isoformat()
    assert can_reuse_cached_fact("weather", retrieved_at=weather_fresh_ts, current_dt=mock_now) is True

    # 6 hours ago for weather -> AGING
    weather_aging_ts = (mock_now - timedelta(hours=6)).isoformat()
    # Reusable when max_allowed_status is AGING (default)
    assert can_reuse_cached_fact("weather", retrieved_at=weather_aging_ts, max_allowed_status=FreshnessStatus.AGING, current_dt=mock_now) is True
    # NOT reusable when max_allowed_status is FRESH
    assert can_reuse_cached_fact("weather", retrieved_at=weather_aging_ts, max_allowed_status=FreshnessStatus.FRESH, current_dt=mock_now) is False

    # 24 hours ago for weather -> STALE -> Cannot reuse
    weather_stale_ts = (mock_now - timedelta(hours=24)).isoformat()
    assert can_reuse_cached_fact("weather", retrieved_at=weather_stale_ts, current_dt=mock_now) is False

    # Missing timestamp -> UNKNOWN -> Cannot reuse
    assert can_reuse_cached_fact("weather", retrieved_at="", current_dt=mock_now) is False


def test_custom_ttl_configuration(mock_now):
    """Tests custom TTL policy overrides in FreshnessConfig."""
    custom_config = FreshnessConfig(
        policies={
            "flight_prices": TTLThresholds(
                fresh_ttl_seconds=300.0,   # 5 minutes
                aging_ttl_seconds=1800.0,  # 30 minutes
            )
        }
    )

    engine = FactFreshnessEngine(config=custom_config)

    # 10 minutes ago with custom config -> AGING (since fresh threshold is 5 mins)
    ts_10m = (mock_now - timedelta(minutes=10)).isoformat()
    assert engine.evaluate_freshness("flight_prices", retrieved_at=ts_10m, current_dt=mock_now) == FreshnessStatus.AGING

    # 45 minutes ago with custom config -> STALE (since aging threshold is 30 mins)
    ts_45m = (mock_now - timedelta(minutes=45)).isoformat()
    assert engine.evaluate_freshness("flight_prices", retrieved_at=ts_45m, current_dt=mock_now) == FreshnessStatus.STALE


def test_evidence_claim_freshness_enrichment(mock_now):
    """Tests that evaluate_claim_freshness populates freshness_status on EvidenceClaim."""
    retrieved_ts = (mock_now - timedelta(hours=2)).isoformat()
    claim = EvidenceClaim(
        claim_text="Hotel Taj Exotica costs ₹4,500/night",
        structured_values={"prices": [{"amount": 4500.0, "currency": "INR"}]},
        category=ResearchCategory.BUDGET_CRITICAL,
        retrieved_at=retrieved_ts,
        published_at=None,
    )

    assert claim.freshness_status == FreshnessStatus.UNKNOWN

    enriched_claim = evaluate_claim_freshness(claim, fact_type_override="hotel_prices", current_dt=mock_now)

    assert enriched_claim.retrieved_at == retrieved_ts
    assert enriched_claim.published_at is None
    assert enriched_claim.freshness_status == FreshnessStatus.FRESH
