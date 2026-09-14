"""
services/source_authority.py
----------------------------
Source Authority Engine for Vazhikaatti_AI.

Classifies travel information sources into authority levels:
  1. OFFICIAL            (score: 0.95) — Government, embassy, official tourism/railway/airline/hotel domains
  2. STRUCTURED_PROVIDER (score: 0.85) — Established OTAs, booking engines, map services, aggregators
  3. EDITORIAL           (score: 0.70) — Recognized travel magazines, guidebooks, major news publishers
  4. COMMUNITY           (score: 0.40) — User-generated content, forums, blogs, social Q&A
  5. UNKNOWN             (score: 0.50) — Unclassified domains

Also provides multi-signal composite confidence calculation combining:
  - Authority
  - Relevance
  - Freshness
  - Agreement (Contradictions)
  - Completeness
"""

from __future__ import annotations

import re
from typing import Any, NamedTuple, TypedDict
from urllib.parse import urlparse

from schemas.research_schema import SourceAuthority


# ============================================================================
# DATA TYPES
# ============================================================================

class AuthorityEvaluation(TypedDict):
    authority: SourceAuthority
    score: float
    reason: str
    domain: str


# ============================================================================
# CONFIGURABLE DOMAIN PATTERNS & REGEXES
# ============================================================================

# TLD and Subdomain Regex Patterns
_OFFICIAL_TLD_REGEX = re.compile(
    r"(^|\.)(gov|go|gov\.[a-z]{2,3}|go\.[a-z]{2,3}|mil|mil\.[a-z]{2,3})$", re.IGNORECASE
)

_OFFICIAL_KEYWORD_REGEX = re.compile(
    r"(^|\.)(embassy|consulate|immigration|customs|tourism|visit|official-|\.travel$)", re.IGNORECASE
)

_COMMUNITY_PATH_REGEX = re.compile(
    r"[/-](forum|forums|thread|threads|discussion|discussions|topic|showtopic|community|q-and-a)[/-]", re.IGNORECASE
)

# Known domain rule matrices
_OFFICIAL_DOMAINS = frozenset([
    "japan.travel", "incredibleindia.org", "irctc.co.in", "indianrail.gov.in",
    "airindia.com", "indigo.in", "emirates.com", "singaporeair.com",
    "qatarairways.com", "lufthansa.com", "jal.co.jp", "ana.co.jp",
    "sncf.com", "bahn.de", "renfe.com", "amtrak.com", "visainfoservices.com",
    "vfshelpline.com", "vfsglobal.com", "usps.com", "state.gov",
])

_STRUCTURED_PROVIDER_DOMAINS = frozenset([
    "booking.com", "agoda.com", "expedia.com", "makemytrip.com",
    "tripadvisor.com", "skyscanner.com", "kayak.com", "google.com",
    "maps.google.com", "redbus.in", "airbnb.com", "hotels.com",
    "viator.com", "getyourguide.com", "klook.com", "rome2rio.com",
    "uber.com", "flightradar24.com", "weather.com", "openweather.org",
    "weatherapi.com", "accuweather.com", "openmeteo.com",
])

_EDITORIAL_DOMAINS = frozenset([
    "lonelyplanet.com", "cntraveler.com", "nationalgeographic.com",
    "travelandleisure.com", "bbc.com", "nytimes.com", "theguardian.com",
    "cnn.com", "forbes.com", "roughguides.com", "frommers.com",
    "timeout.com", "culturetrip.com", "fodors.com", "tripsavvy.com",
])

_COMMUNITY_DOMAINS = frozenset([
    "reddit.com", "quora.com", "medium.com", "wordpress.com",
    "blogspot.com", "tumblr.com", "wikitravel.org", "wikivoyage.org",
    "wikipedia.org", "facebook.com", "instagram.com", "twitter.com",
    "x.com", "youtube.com", "tripadvisor.com/showtopic", "tripadvisor.in/showtopic",
])

# Default authority scores
AUTHORITY_SCORES: dict[SourceAuthority, float] = {
    SourceAuthority.OFFICIAL: 0.95,
    SourceAuthority.STRUCTURED_PROVIDER: 0.85,
    SourceAuthority.EDITORIAL: 0.70,
    SourceAuthority.COMMUNITY: 0.40,
    SourceAuthority.UNKNOWN: 0.50,
}

# Dynamic custom rules registry: list of (callable_matcher, SourceAuthority, score, reason)
_CUSTOM_RULES: list[tuple[Any, SourceAuthority, float, str]] = []


def register_custom_authority_rule(
    domain_pattern: str | re.Pattern,
    authority: SourceAuthority,
    score: float | None = None,
    reason: str = "Custom authority rule match",
) -> None:
    """
    Registers a dynamic custom domain pattern rule.
    Supports regex patterns or string domain matches.
    """
    assigned_score = score if score is not None else AUTHORITY_SCORES[authority]
    if isinstance(domain_pattern, str):
        pat_str = domain_pattern.lower().strip()
        matcher = lambda d, u: pat_str in d or pat_str in u
    else:
        matcher = lambda d, u: bool(domain_pattern.search(d) or domain_pattern.search(u))

    _CUSTOM_RULES.append((matcher, authority, assigned_score, reason))


# ============================================================================
# DOMAIN EXTRACTION
# ============================================================================

def extract_domain(url_or_domain: str) -> str:
    """Extracts clean lowercased root domain from URL or domain string."""
    if not url_or_domain:
        return ""
    text = url_or_domain.strip().lower()
    if not text.startswith("http://") and not text.startswith("https://"):
        text = "https://" + text
    try:
        parsed = urlparse(text)
        netloc = parsed.netloc.split(":")[0]  # remove port if present
        if netloc.startswith("www."):
            netloc = netloc[4:]
        return netloc
    except Exception:
        return url_or_domain.strip().lower()


# ============================================================================
# SOURCE AUTHORITY EVALUATION
# ============================================================================

def evaluate_source_authority(url_or_domain: str) -> AuthorityEvaluation:
    """
    Evaluates source authority level, authority score, reason, and clean domain.

    Returns:
        {
            "authority": SourceAuthority,
            "score": float,
            "reason": str,
            "domain": str
        }
    """
    domain = extract_domain(url_or_domain)
    raw_url = url_or_domain.strip().lower()

    if not domain:
        return {
            "authority": SourceAuthority.UNKNOWN,
            "score": AUTHORITY_SCORES[SourceAuthority.UNKNOWN],
            "reason": "Empty or unparseable URL/domain",
            "domain": "",
        }

    # 1. Custom registered rules check
    for matcher, authority, score, reason in _CUSTOM_RULES:
        if matcher(domain, raw_url):
            return {
                "authority": authority,
                "score": score,
                "reason": reason,
                "domain": domain,
            }

    # 2. Check path-based community forum indicators
    if _COMMUNITY_PATH_REGEX.search(raw_url):
        return {
            "authority": SourceAuthority.COMMUNITY,
            "score": AUTHORITY_SCORES[SourceAuthority.COMMUNITY],
            "reason": "URL contains community forum or user discussion path",
            "domain": domain,
        }

    # 3. Known exact domain checks
    if any(domain == d or domain.endswith("." + d) for d in _COMMUNITY_DOMAINS):
        return {
            "authority": SourceAuthority.COMMUNITY,
            "score": AUTHORITY_SCORES[SourceAuthority.COMMUNITY],
            "reason": "Known user-generated content or community platform domain",
            "domain": domain,
        }

    if any(domain == d or domain.endswith("." + d) for d in _OFFICIAL_DOMAINS):
        return {
            "authority": SourceAuthority.OFFICIAL,
            "score": AUTHORITY_SCORES[SourceAuthority.OFFICIAL],
            "reason": "Known official government, railway, airline, or tourism board domain",
            "domain": domain,
        }

    if any(domain == d or domain.endswith("." + d) for d in _STRUCTURED_PROVIDER_DOMAINS):
        return {
            "authority": SourceAuthority.STRUCTURED_PROVIDER,
            "score": AUTHORITY_SCORES[SourceAuthority.STRUCTURED_PROVIDER],
            "reason": "Established travel booking engine, OTA, or structured provider domain",
            "domain": domain,
        }

    if any(domain == d or domain.endswith("." + d) for d in _EDITORIAL_DOMAINS):
        return {
            "authority": SourceAuthority.EDITORIAL,
            "score": AUTHORITY_SCORES[SourceAuthority.EDITORIAL],
            "reason": "Recognized editorial travel publication or news organization domain",
            "domain": domain,
        }

    # 4. Pattern & Regex checks
    if _OFFICIAL_TLD_REGEX.search(domain):
        return {
            "authority": SourceAuthority.OFFICIAL,
            "score": AUTHORITY_SCORES[SourceAuthority.OFFICIAL],
            "reason": "Domain matches official government/state TLD pattern",
            "domain": domain,
        }

    if _OFFICIAL_KEYWORD_REGEX.search(domain):
        return {
            "authority": SourceAuthority.OFFICIAL,
            "score": AUTHORITY_SCORES[SourceAuthority.OFFICIAL],
            "reason": "Domain name contains official travel or embassy keyword pattern",
            "domain": domain,
        }

    # 5. Default fallback
    return {
        "authority": SourceAuthority.UNKNOWN,
        "score": AUTHORITY_SCORES[SourceAuthority.UNKNOWN],
        "reason": "Domain classification rule not matched; defaulting to UNKNOWN",
        "domain": domain,
    }


# ============================================================================
# MULTI-SIGNAL COMPOSITE CONFIDENCE CALCULATOR
# ============================================================================

def calculate_composite_confidence(
    authority_score: float = 0.5,
    relevance_score: float = 1.0,
    freshness_score: float = 1.0,
    agreement_score: float = 1.0,
    completeness_score: float = 1.0,
    weights: dict[str, float] | None = None,
) -> float:
    """
    Computes a balanced multi-signal confidence score.

    Source authority is ONE ranking signal among:
      - Authority      (default weight: 0.25)
      - Relevance      (default weight: 0.20)
      - Freshness      (default weight: 0.15)
      - Agreement      (default weight: 0.25 — penalizes contradictions)
      - Completeness   (default weight: 0.15)

    Returns:
        float score between 0.0 and 1.0.
    """
    w = weights or {
        "authority": 0.25,
        "relevance": 0.20,
        "freshness": 0.15,
        "agreement": 0.25,
        "completeness": 0.15,
    }

    # Normalize inputs to [0.0, 1.0]
    auth = max(0.0, min(1.0, float(authority_score)))
    rel = max(0.0, min(1.0, float(relevance_score)))
    fresh = max(0.0, min(1.0, float(freshness_score)))
    agree = max(0.0, min(1.0, float(agreement_score)))
    comp = max(0.0, min(1.0, float(completeness_score)))

    total_weight = sum(w.values()) or 1.0

    weighted_sum = (
        auth * w.get("authority", 0.25)
        + rel * w.get("relevance", 0.20)
        + fresh * w.get("freshness", 0.15)
        + agree * w.get("agreement", 0.25)
        + comp * w.get("completeness", 0.15)
    )

    composite = round(weighted_sum / total_weight, 3)
    return max(0.0, min(1.0, composite))
