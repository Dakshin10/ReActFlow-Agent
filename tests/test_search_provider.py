"""
tests/test_search_provider.py
------------------------------
Unit test suite for Vazhikaatti_AI SearchProvider interface.
"""

import pytest
from unittest.mock import patch, MagicMock

from schemas.research_schema import Source, SearchResult, SourceAuthority
from services.search_provider import (
    BaseSearchProvider,
    TavilySearchProvider,
    SerpAPISearchProvider,
    CompositeSearchEngine,
    SearchResponse,
    normalize_url,
    deduplicate_search_results,
)


class MockSuccessProvider(BaseSearchProvider):
    def __init__(self):
        super().__init__(name="MockSuccess")

    def _execute_search(self, query: str, topic: str = "general", max_results: int = 5):
        return {
            "results": [
                {"title": "Tokyo Guide", "url": "https://japan.travel/tokyo/", "content": "Explore Tokyo sights."},
                {"title": "Tokyo Hotels", "url": "https://booking.com/tokyo", "content": "Find Tokyo hotels."},
            ]
        }

    def _normalize_results(self, raw_data, query: str):
        results = []
        for r in raw_data.get("results", []):
            src = Source(title=r["title"], url=r["url"], content=r["content"])
            results.append(SearchResult(source=src, snippet=r["content"], raw_data=r))
        return results


class MockFailureProvider(BaseSearchProvider):
    def __init__(self):
        super().__init__(name="MockFailure")

    def _execute_search(self, query: str, topic: str = "general", max_results: int = 5):
        raise RuntimeError("API Connection Refused")

    def _normalize_results(self, raw_data, query: str):
        return []


class MockMalformedProvider(BaseSearchProvider):
    def __init__(self):
        super().__init__(name="MockMalformed")

    def _execute_search(self, query: str, topic: str = "general", max_results: int = 5):
        return "Not a valid dictionary or JSON structure"

    def _normalize_results(self, raw_data, query: str):
        if not isinstance(raw_data, dict):
            return []
        return []


class MockTimeoutProvider(BaseSearchProvider):
    def __init__(self):
        super().__init__(name="MockTimeout")

    def _execute_search(self, query: str, topic: str = "general", max_results: int = 5):
        import time
        raise TimeoutError("Search request timed out after 15s")

    def _normalize_results(self, raw_data, query: str):
        return []


def test_url_normalization_and_deduplication():
    """Tests URL normalization and duplicate result filtering."""
    assert normalize_url("https://Japan.Travel/en/visa/ ") == "https://japan.travel/en/visa"

    src1 = Source(title="Site 1", url="https://japan.travel/tokyo/")
    src2 = Source(title="Site 2", url="HTTPS://JAPAN.TRAVEL/TOKYO")  # duplicate normalized URL
    src3 = Source(title="Site 3", url="https://japan.travel/kyoto")

    r1 = SearchResult(source=src1, snippet="s1")
    r2 = SearchResult(source=src2, snippet="s2")
    r3 = SearchResult(source=src3, snippet="s3")

    deduped = deduplicate_search_results([r1, r2, r3])
    assert len(deduped) == 2
    assert deduped[0].source.url == "https://japan.travel/tokyo"
    assert deduped[1].source.url == "https://japan.travel/kyoto"


def test_successful_search():
    """Tests successful search execution and SearchResponse construction."""
    provider = MockSuccessProvider()
    response = provider.search("Tokyo travel", max_results=5)

    assert response.status == "success"
    assert response.provider_name == "MockSuccess"
    assert response.latency_ms >= 0
    assert len(response.results) == 2
    assert response.results[0].source.publisher_domain == "japan.travel"
    assert response.results[0].source.authority == SourceAuthority.OFFICIAL


def test_provider_failure():
    """Tests that provider exceptions do not crash the run and return an error response."""
    provider = MockFailureProvider()
    response = provider.search("Tokyo travel")

    assert response.status == "error"
    assert response.provider_name == "MockFailure"
    assert response.latency_ms >= 0
    assert len(response.results) == 0
    assert "API Connection Refused" in str(response.error_message)


def test_malformed_result():
    """Tests handling of malformed non-dict raw provider responses."""
    provider = MockMalformedProvider()
    response = provider.search("Tokyo travel")

    assert response.status == "success"  # Empty results list returned cleanly
    assert len(response.results) == 0


def test_timeout():
    """Tests timeout handling during provider execution."""
    provider = MockTimeoutProvider()
    response = provider.search("Tokyo travel")

    assert response.status == "error"
    assert "timed out" in str(response.error_message)
    assert len(response.results) == 0


def test_empty_result():
    """Tests empty search response returned when provider returns no items."""
    class EmptyProvider(BaseSearchProvider):
        def _execute_search(self, query: str, topic: str = "general", max_results: int = 5):
            return {"results": []}

        def _normalize_results(self, raw_data, query: str):
            return []

    provider = EmptyProvider(name="Empty")
    response = provider.search("Unusual search query")

    assert response.status == "success"
    assert len(response.results) == 0


def test_composite_search_engine():
    """Tests CompositeSearchEngine aggregating multiple search providers."""
    engine = CompositeSearchEngine(
        providers=[MockSuccessProvider(), MockFailureProvider()]
    )
    response = engine.search("Kyoto travel")

    assert response.status == "partial"  # 1 provider succeeded, 1 failed
    assert len(response.results) == 2
    assert response.latency_ms > 0
    assert "MockFailure" in str(response.error_message)


def test_tavily_search_provider_adapter():
    """Tests TavilySearchProvider adapter with mock Tavily call."""
    provider = TavilySearchProvider()
    mock_data = {
        "results": [
            {"title": "Kyoto Official", "url": "https://kyoto.travel/en/", "content": "Official Kyoto guide"}
        ]
    }
    with patch.object(provider, "_execute_search", return_value=mock_data):
        res = provider.search("Kyoto travel")
        assert res.status == "success"
        assert len(res.results) == 1
        assert res.results[0].source.publisher_domain == "kyoto.travel"
