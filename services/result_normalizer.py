"""
services/result_normalizer.py
------------------------------
Result Normalization Pipeline for Vazhikaatti_AI.

Normalizes raw web search results (Tavily, SerpAPI, custom providers) into
canonical SearchResult objects with embedded Source metadata.

Key Capabilities:
  - Tracking Parameter Stripping: removes utm_*, gclid, fbclid, ref, mkt_tok, etc.
  - Canonical URL Generation: normalizes scheme, host, path, slashes, fragments, and queries.
  - Safe Deduplication: eliminates duplicate URLs while ensuring distinct pages on the same domain (e.g. /tokyo vs /kyoto) are NEVER merged.
  - Title & Snippet HTML Cleaning: strips HTML tags (<b>, <i>, <a>) and unescapes entities (&amp;, &quot;, &#39;, &lt;, &gt;).
  - Domain Extraction & Authority Scoring: auto-extracts publisher domain and evaluates SourceAuthority.
  - Ranking & Content Availability: assigns result rank and computes content_availability boolean flag.
"""

from __future__ import annotations

import html
import re
from datetime import datetime, timezone
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

from schemas.research_schema import Source, SearchResult, SourceAuthority
from services.source_authority import evaluate_source_authority

# Standard marketing / analytics tracking query parameters to strip
TRACKING_PARAMS = frozenset({
    "utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content", "utm_id",
    "gclid", "fbclid", "msclkid", "ref", "ref_src", "source", "subscriber",
    "mc_eid", "_hsenc", "_hsmi", "ncid", "mkt_tok", "icid", "ocid", "yclid",
})

# HTML tag removal regex pattern
HTML_TAG_REGEX = re.compile(r"<[^>]+>")
MULTIPLE_SPACES_REGEX = re.compile(r"\s+")


def clean_html_text(text: str | None) -> str:
    """Strips HTML tags, unescapes HTML entities, and normalizes whitespace."""
    if not text:
        return ""
    # 1. Unescape HTML entities
    unescaped = html.unescape(str(text))
    # 2. Strip HTML tags
    stripped = HTML_TAG_REGEX.sub(" ", unescaped)
    # 3. Collapse whitespace
    cleaned = MULTIPLE_SPACES_REGEX.sub(" ", stripped).strip()
    return cleaned


def strip_tracking_params(url: str) -> str:
    """Strips common tracking/marketing parameters from URL query string."""
    if not url:
        return ""
    try:
        parsed = urlparse(url)
        if not parsed.query:
            return url

        query_params = parse_qsl(parsed.query, keep_blank_values=True)
        filtered_params = [
            (k, v) for k, v in query_params
            if k.lower() not in TRACKING_PARAMS
        ]

        new_query = urlencode(filtered_params)
        cleaned_parts = parsed._replace(query=new_query)
        return urlunparse(cleaned_parts)
    except Exception:
        return url


def clean_url(url: str | None) -> str:
    """
    Normalizes URL string:
      - Strips whitespace
      - Enforces lowercased scheme and host
      - Strips tracking parameters
      - Strips fragment (#hash)
      - Strips trailing slash on non-root paths
    """
    if not url or not isinstance(url, str):
        return ""

    url_str = url.strip()
    if not url_str:
        return ""

    # Add default scheme if missing but looks like domain/path
    if not url_str.startswith(("http://", "https://")) and "." in url_str.split("/")[0]:
        url_str = "https://" + url_str

    try:
        parsed = urlparse(url_str)
        if not parsed.netloc:
            return url_str

        scheme = parsed.scheme.lower() if parsed.scheme else "https"
        netloc = parsed.netloc.lower()

        # Remove default ports if present
        if netloc.endswith(":80"):
            netloc = netloc[:-3]
        elif netloc.endswith(":443"):
            netloc = netloc[:-4]

        path = parsed.path.lower() if parsed.path else ""
        if path != "/" and path.endswith("/"):
            path = path.rstrip("/")

        # Strip fragment
        fragment = ""

        # Strip tracking parameters from query
        query = parsed.query
        if query:
            query_params = parse_qsl(query, keep_blank_values=True)
            filtered = [(k, v) for k, v in query_params if k.lower() not in TRACKING_PARAMS]
            query = urlencode(filtered)

        reconstructed = urlunparse((scheme, netloc, path, parsed.params, query, fragment))
        return reconstructed
    except Exception:
        return url_str


def generate_canonical_url(url: str | None) -> str:
    """
    Generates a normalized canonical key string for URL deduplication matching.
    Ensures http and https versions of the same URL map to the same key.
    """
    cleaned = clean_url(url)
    if not cleaned:
        return ""

    try:
        parsed = urlparse(cleaned)
        host = parsed.netloc.lower()
        if host.startswith("www."):
            host = host[4:]

        path = parsed.path.lower().rstrip("/")
        query = parsed.query

        canonical_key = f"{host}{path}"
        if query:
            canonical_key += f"?{query}"
        return canonical_key
    except Exception:
        return cleaned.lower()


def extract_publisher_domain(url: str | None) -> str:
    """Extracts clean publisher domain without www."""
    if not url:
        return ""
    try:
        parsed = urlparse(clean_url(url))
        netloc = parsed.netloc.lower()
        if netloc.startswith("www."):
            return netloc[4:]
        return netloc
    except Exception:
        return ""


def normalize_raw_result(
    raw_item: dict[str, Any] | Any,
    provider: str = "unknown",
    rank: int = 1,
) -> SearchResult:
    """
    Converts a raw provider result dictionary into a canonical SearchResult object.
    Supports Tavily, SerpAPI, and generic provider dict schemas.
    """
    if not isinstance(raw_item, dict):
        raw_item = {}

    # Extract raw fields based on common provider schemas
    raw_url = raw_item.get("url") or raw_item.get("link") or raw_item.get("target_url") or ""
    raw_title = raw_item.get("title") or raw_item.get("name") or raw_item.get("heading") or ""
    raw_snippet = (
        raw_item.get("snippet") or raw_item.get("content") or raw_item.get("summary") or
        raw_item.get("description") or ""
    )

    # 1. Clean URL and generate canonical URL
    cleaned_u = clean_url(str(raw_url))
    domain = extract_publisher_domain(cleaned_u)

    # 2. Clean Title & Snippet
    cleaned_t = clean_html_text(str(raw_title))
    cleaned_sn = clean_html_text(str(raw_snippet))

    # Fallbacks for missing title
    if not cleaned_t:
        if domain:
            cleaned_t = f"Search Result from {domain}"
        elif cleaned_u:
            cleaned_t = cleaned_u
        else:
            cleaned_t = f"Search Result #{rank}"

    # 3. Evaluate Source Authority
    eval_res = evaluate_source_authority(cleaned_u) if cleaned_u else {"authority": SourceAuthority.UNKNOWN}
    authority = eval_res.get("authority", SourceAuthority.UNKNOWN)

    # 4. Content availability check
    is_content_available = len(cleaned_sn.strip()) > 10

    # 5. Build Source object
    source = Source(
        title=cleaned_t,
        url=cleaned_u,
        content=cleaned_sn[:300],
        publisher_domain=domain,
        authority=authority,
        retrieval_timestamp=datetime.now(timezone.utc).isoformat(),
    )

    # Enrich raw_data metadata
    enriched_raw = dict(raw_item)
    enriched_raw["_provider"] = provider.lower()
    enriched_raw["_rank"] = rank
    enriched_raw["_canonical_url"] = generate_canonical_url(cleaned_u)
    enriched_raw["_is_content_available"] = is_content_available

    return SearchResult(
        source=source,
        snippet=cleaned_sn[:300],
        raw_data=enriched_raw,
    )


def normalize_and_deduplicate_results(
    items: list[SearchResult | dict[str, Any]],
    provider: str = "unknown",
) -> list[SearchResult]:
    """
    Normalizes batch results (raw dicts or SearchResults) and deduplicates
    based on canonical URLs.

    Guarantees:
      - Removes duplicate equivalent URLs (e.g. tracking params, trailing slashes, scheme differences).
      - Preserves distinct pages from the same domain (e.g., /tokyo vs /kyoto).
      - Preserves same title with different URLs.
      - Maintains ranking order based on first appearance.
    """
    seen_canonical: set[str] = set()
    normalized_list: list[SearchResult] = []

    for idx, item in enumerate(items, start=1):
        if isinstance(item, SearchResult):
            sr = item
            cleaned_u = clean_url(sr.source.url if sr.source else "")
            canonical_key = generate_canonical_url(cleaned_u)

            if sr.source:
                sr.source.url = cleaned_u
                sr.source.title = clean_html_text(sr.source.title)
                sr.source.content = clean_html_text(sr.source.content)[:300]
                if not sr.source.publisher_domain:
                    sr.source.publisher_domain = extract_publisher_domain(cleaned_u)
            sr.snippet = clean_html_text(sr.snippet)[:300]
        elif isinstance(item, dict):
            sr = normalize_raw_result(item, provider=provider, rank=idx)
            canonical_key = sr.raw_data.get("_canonical_url", generate_canonical_url(sr.source.url if sr.source else ""))
        else:
            continue

        if canonical_key and canonical_key in seen_canonical:
            continue

        if canonical_key:
            seen_canonical.add(canonical_key)

        normalized_list.append(sr)

    return normalized_list
