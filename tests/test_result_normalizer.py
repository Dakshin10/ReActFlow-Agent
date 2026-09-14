"""
tests/test_result_normalizer.py
--------------------------------
Unit test suite for Vazhikaatti_AI Result Normalization Pipeline.
"""

import pytest

from schemas.research_schema import Source, SearchResult, SourceAuthority
from services.result_normalizer import (
    clean_url,
    generate_canonical_url,
    strip_tracking_params,
    clean_html_text,
    extract_publisher_domain,
    normalize_raw_result,
    normalize_and_deduplicate_results,
)


def test_url_tracking_parameter_removal():
    """Tests that marketing/analytics tracking parameters are stripped while content query params remain."""
    url_with_tracking = "https://Japan.Travel/en/visas/?utm_source=google&utm_medium=cpc&gclid=12345&dest=tokyo&ref=newsletter"
    cleaned = clean_url(url_with_tracking)

    assert "utm_source" not in cleaned
    assert "gclid" not in cleaned
    assert "ref=" not in cleaned
    assert "dest=tokyo" in cleaned
    assert cleaned.startswith("https://japan.travel/en/visas")


def test_canonical_url_generation():
    """Tests canonical URL generation for matching equivalent URLs regardless of scheme/case/slashes."""
    u1 = "http://www.Japan.Travel/tokyo/"
    u2 = "HTTPS://JAPAN.TRAVEL/TOKYO?utm_campaign=summer"

    c1 = generate_canonical_url(u1)
    c2 = generate_canonical_url(u2)

    assert c1 == "japan.travel/tokyo"
    assert c2 == "japan.travel/tokyo"
    assert c1 == c2


def test_duplicate_url_deduplication():
    """Tests deduplication of equivalent URLs while preserving first occurrence."""
    items = [
        {"url": "https://japan.travel/tokyo/", "title": "Tokyo Guide 1", "snippet": "Snippet 1"},
        {"url": "http://JAPAN.TRAVEL/TOKYO?utm_source=fb", "title": "Tokyo Guide 2", "snippet": "Snippet 2"},
        {"url": "https://japan.travel/kyoto", "title": "Kyoto Guide", "snippet": "Snippet 3"},
    ]

    deduped = normalize_and_deduplicate_results(items, provider="tavily")

    assert len(deduped) == 2
    assert deduped[0].source.url == "https://japan.travel/tokyo"
    assert deduped[0].source.title == "Tokyo Guide 1"
    assert deduped[1].source.url == "https://japan.travel/kyoto"


def test_same_title_different_urls():
    """Tests that results with identical titles but distinct URLs are both preserved."""
    items = [
        {"url": "https://japan.travel/tokyo", "title": "Travel Guide", "snippet": "Tokyo sights"},
        {"url": "https://japan.travel/kyoto", "title": "Travel Guide", "snippet": "Kyoto temples"},
    ]

    deduped = normalize_and_deduplicate_results(items, provider="google")

    assert len(deduped) == 2
    assert deduped[0].source.url == "https://japan.travel/tokyo"
    assert deduped[1].source.url == "https://japan.travel/kyoto"


def test_distinct_pages_same_domain_not_merged():
    """Tests that distinct pages on the same domain are NEVER accidentally merged."""
    items = [
        {"url": "https://booking.com/hotel-a", "title": "Hotel A", "snippet": "Luxury stay"},
        {"url": "https://booking.com/hotel-b", "title": "Hotel B", "snippet": "Budget stay"},
        {"url": "https://booking.com/hotel-c", "title": "Hotel C", "snippet": "Resort stay"},
    ]

    deduped = normalize_and_deduplicate_results(items, provider="tavily")

    assert len(deduped) == 3
    domains = [r.source.publisher_domain for r in deduped]
    assert all(d == "booking.com" for d in domains)


def test_malformed_urls_handling():
    """Tests that malformed or empty URLs do not crash the pipeline."""
    bad_items = [
        {"url": "not_a_valid_url", "title": "Bad 1", "snippet": "Text 1"},
        {"url": "", "title": "Bad 2", "snippet": "Text 2"},
        {"url": None, "title": "Bad 3", "snippet": "Text 3"},
    ]

    for item in bad_items:
        res = normalize_raw_result(item, provider="test")
        assert isinstance(res, SearchResult)
        assert res.source.title.startswith("Bad")


def test_missing_metadata_fallbacks():
    """Tests metadata fallback handling when title, snippet, or domain are missing."""
    item = {
        "url": "https://gov.in/visa-rules",
        "title": None,
        "snippet": None,
    }

    res = normalize_raw_result(item, provider="serpapi", rank=1)

    assert res.source.publisher_domain == "gov.in"
    assert res.source.authority == SourceAuthority.OFFICIAL
    assert res.source.title == "Search Result from gov.in"
    assert res.raw_data["_is_content_available"] is False
    assert res.raw_data["_rank"] == 1


def test_html_tag_and_entity_cleaning():
    """Tests stripping of HTML tags and unescaping of HTML entities in titles and snippets."""
    raw_text = "<b>Tokyo &amp; Kyoto</b> Guide &#39;2026&#39; <script>alert(1)</script>"
    cleaned = clean_html_text(raw_text)

    assert "<b>" not in cleaned
    assert "<script>" not in cleaned
    assert "&amp;" not in cleaned
    assert cleaned == "Tokyo & Kyoto Guide '2026' alert(1)"
