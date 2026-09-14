"""
tests/test_research_cache.py
-----------------------------
Unit tests for Vazhikaatti_AI Research Cache Engine.
"""

from datetime import datetime, timedelta, timezone
import pytest

from schemas.research_schema import FreshnessStatus, SearchResult, Source, VerifiedClaim
from services.research_cache import ResearchCache, build_cache_key


@pytest.fixture
def mock_now():
    """Fixed reference datetime for mocked timestamp evaluations."""
    return datetime(2026, 9, 10, 12, 0, 0, tzinfo=timezone.utc)


@pytest.fixture
def tmp_cache(tmp_path):
    """Temporary ResearchCache backed by a temporary SQLite file."""
    db_file = tmp_path / "test_research_cache.db"
    return ResearchCache(db_path=db_file)


def test_cache_hit(tmp_cache, mock_now):
    """Tests successful cache hit for stored search results."""
    key = build_cache_key(
        destination="Tokyo",
        category="hotels",
        query="Tokyo luxury hotel rates",
        dates="2026-10-15..2026-10-20",
        travelers=2,
    )

    payload = [
        {"title": "Hotel Taj Tokyo", "url": "https://taj.com/tokyo", "price": 4500.0}
    ]

    tmp_cache.set(
        cache_key=key,
        cache_type="search_results",
        destination="Tokyo",
        category="hotels",
        query="Tokyo luxury hotel rates",
        payload=payload,
        fact_type="hotel_prices",
        created_at=mock_now.isoformat(),
    )

    entry = tmp_cache.get(key, current_dt=mock_now)
    assert entry is not None
    assert entry.cache_key == key
    assert entry.destination == "tokyo"
    assert entry.category == "hotels"
    assert entry.payload == payload
    assert entry.freshness_status == FreshnessStatus.FRESH
    assert entry.is_stale is False
    assert entry.is_reusable is True


def test_cache_miss(tmp_cache):
    """Tests cache miss returns None."""
    key = build_cache_key(destination="NonExistent", category="general", query="missing query")
    entry = tmp_cache.get(key)
    assert entry is None


def test_stale_cache_and_safety_critical_flagging(tmp_cache, mock_now):
    """
    Tests that stale cache entries return STALE freshness status and is_reusable = False.
    Safety-critical categories (e.g. visa_rules) are explicitly flagged as is_stale = True.
    """
    # Created 200 days ago (stale for visa rules)
    stale_ts = (mock_now - timedelta(days=200)).isoformat()
    key = build_cache_key(destination="Japan", category="visa", query="Japan visa requirement")

    payload = [{"claim": "Visa required for passport X"}]
    tmp_cache.set(
        cache_key=key,
        cache_type="verified_claims",
        destination="Japan",
        category="visa",
        query="Japan visa requirement",
        payload=payload,
        fact_type="visa_rules",
        created_at=stale_ts,
    )

    entry = tmp_cache.get(key, current_dt=mock_now)
    assert entry is not None
    assert entry.freshness_status == FreshnessStatus.STALE
    assert entry.is_stale is True
    assert entry.is_reusable is False
    assert entry.is_safety_critical is True


def test_cache_invalidation(tmp_cache, mock_now):
    """Tests cache invalidation by key and by destination."""
    key1 = build_cache_key(destination="Goa", category="hotels", query="Beach resorts")
    key2 = build_cache_key(destination="Goa", category="weather", query="Goa climate")
    key3 = build_cache_key(destination="Paris", category="attractions", query="Eiffel Tower")

    tmp_cache.set(key1, "search_results", "Goa", "hotels", "Beach resorts", [{"resort": "A"}], created_at=mock_now.isoformat())
    tmp_cache.set(key2, "search_results", "Goa", "weather", "Goa climate", [{"temp": 28}], created_at=mock_now.isoformat())
    tmp_cache.set(key3, "search_results", "Paris", "attractions", "Eiffel Tower", [{"place": "Tower"}], created_at=mock_now.isoformat())

    # Invalidate key1
    deleted = tmp_cache.invalidate(cache_key=key1)
    assert deleted == 1
    assert tmp_cache.get(key1) is None
    assert tmp_cache.get(key2) is not None

    # Invalidate by destination Goa
    deleted_goa = tmp_cache.invalidate(destination="Goa")
    assert deleted_goa == 1
    assert tmp_cache.get(key2) is None
    assert tmp_cache.get(key3) is not None


def test_different_dates_produce_different_keys():
    """Tests that different travel dates produce distinct cache keys."""
    key1 = build_cache_key(destination="Tokyo", category="hotels", dates="2026-10-01..2026-10-05")
    key2 = build_cache_key(destination="Tokyo", category="hotels", dates="2026-12-01..2026-12-05")

    assert key1 != key2


def test_different_travelers_produce_different_keys():
    """Tests that different traveler counts/configs produce distinct cache keys."""
    key1 = build_cache_key(destination="Tokyo", category="hotels", travelers=1)
    key2 = build_cache_key(destination="Tokyo", category="hotels", travelers=4)
    key3 = build_cache_key(destination="Tokyo", category="hotels", travelers={"adults": 2, "children": 1})

    assert key1 != key2
    assert key1 != key3
    assert key2 != key3


def test_different_budget_constraints_produce_different_keys():
    """Tests that different budget constraints produce distinct cache keys."""
    key1 = build_cache_key(destination="Goa", category="hotels", constraints={"budget_max": 2000, "style": "backpacker"})
    key2 = build_cache_key(destination="Goa", category="hotels", constraints={"budget_max": 20000, "style": "luxury"})

    assert key1 != key2
