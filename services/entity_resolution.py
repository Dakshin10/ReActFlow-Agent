"""
services/entity_resolution.py
------------------------------
Entity Resolution Service for Vazhikaatti_AI.

Determines when different search results / findings refer to the same real-world entity.

Supported Entity Categories:
  - hotels
  - airports
  - railway_stations
  - attractions
  - restaurants
  - destinations
  - transport_services

5 Deterministic Matching Signals (evaluated in order):
  1. Normalized Name & Aliases (Token set similarity, stop-word stripping, edit distance)
  2. Geographic Proximity (Haversine distance in km; penalizes distance > 25km to prevent merging same-named chains across cities)
  3. Address Similarity (Jaccard token overlap of street/city/location)
  4. Domain / Official URL (Canonical URL matching via services.result_normalizer)
  5. External IDs (Exact match on google_place_id, wikidata_id, tripadvisor_id, etc.)

Targeted LLM Fallback:
  - Invoked ONLY when deterministic similarity is ambiguous (0.55 <= score <= 0.80).
  - Bypassed for high-confidence matches (>= 0.80) or clear non-matches (< 0.55).
"""

from __future__ import annotations

import math
import re
import logging
from typing import Any

from schemas.research_schema import Entity, EntityType
from services.result_normalizer import clean_url, generate_canonical_url

logger = logging.getLogger("entity_resolution")

STOP_WORDS = frozenset({
    "hotel", "resort", "palace", "international", "airport", "railway", "station",
    "stn", "the", "and", "restaurant", "cafe", "inn", "suites", "villas", "spa",
    "beach", "fort", "park", "museum", "temple", "terminal",
})

PUNCT_REGEX = re.compile(r"[^\w\s]")
SPACES_REGEX = re.compile(r"\s+")


def haversine_distance(coord1: tuple[float, float] | None, coord2: tuple[float, float] | None) -> float | None:
    """Calculates Haversine distance in kilometers between two (lat, lng) tuples."""
    if not coord1 or not coord2:
        return None
    lat1, lon1 = coord1
    lat2, lon2 = coord2

    R = 6371.0  # Earth radius in kilometers
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)

    a = (math.sin(dlat / 2.0) ** 2 +
         math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) *
         math.sin(dlon / 2.0) ** 2)
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return R * c


def normalize_entity_name(name: str) -> str:
    """Normalizes name string by lowercasing, stripping punctuation, and removing common stop-words."""
    if not name:
        return ""
    text = name.strip().lower()
    text = PUNCT_REGEX.sub(" ", text)
    tokens = [w for w in SPACES_REGEX.split(text) if w and w not in STOP_WORDS]
    if not tokens:
        tokens = [w for w in SPACES_REGEX.split(text) if w]
    return " ".join(sorted(tokens))


def _jaccard_token_similarity(text1: str, text2: str) -> float:
    """Calculates Jaccard token set similarity between two text strings."""
    if not text1 or not text2:
        return 0.0
    set1 = set(SPACES_REGEX.split(text1.lower().strip()))
    set2 = set(SPACES_REGEX.split(text2.lower().strip()))
    if not set1 or not set2:
        return 0.0
    intersection = set1.intersection(set2)
    union = set1.union(set2)
    return len(intersection) / len(union)


def calculate_deterministic_similarity(e1: Entity, e2: Entity) -> dict[str, Any]:
    """
    Evaluates 5-signal deterministic similarity between two Entity objects.
    Returns dictionary with composite score [0.0, 1.0], signal breakdown, and reason.
    """
    # 0. Category mismatch penalty
    if e1.category and e2.category and e1.category.lower().strip() != e2.category.lower().strip():
        c1, c2 = e1.category.lower(), e2.category.lower()
        if not (("station" in c1 or "airport" in c1 or "transport" in c1) and ("station" in c2 or "airport" in c2 or "transport" in c2)):
            return {
                "score": 0.0,
                "reason": f"Category mismatch ('{e1.category}' vs '{e2.category}')",
                "signals": {},
            }

    # 1. External IDs match (Highest priority exact signal)
    if e1.external_ids and e2.external_ids:
        shared_keys = set(e1.external_ids.keys()).intersection(set(e2.external_ids.keys()))
        for key in shared_keys:
            if e1.external_ids[key] and e1.external_ids[key] == e2.external_ids[key]:
                return {
                    "score": 1.0,
                    "reason": f"Exact external ID match on key '{key}': {e1.external_ids[key]}",
                    "signals": {"external_id": 1.0},
                }

    # 2. Official URL / Domain match
    url_score = 0.5  # Neutral default when URLs absent on either entity
    if e1.official_url and e2.official_url:
        c_url1 = generate_canonical_url(e1.official_url)
        c_url2 = generate_canonical_url(e2.official_url)
        if c_url1 and c_url1 == c_url2:
            url_score = 1.0
        else:
            url_score = 0.0

    # 3. Name & Alias similarity
    e1_names = [e1.canonical_name or e1.name] + e1.aliases
    e2_names = [e2.canonical_name or e2.name] + e2.aliases

    max_name_score = 0.0
    for n1 in e1_names:
        norm1 = normalize_entity_name(n1)
        raw1 = PUNCT_REGEX.sub("", n1.lower().strip())
        for n2 in e2_names:
            norm2 = normalize_entity_name(n2)
            raw2 = PUNCT_REGEX.sub("", n2.lower().strip())

            if raw1 == raw2 or norm1 == norm2:
                max_name_score = max(max_name_score, 1.0)
            else:
                score = _jaccard_token_similarity(norm1, norm2)
                max_name_score = max(max_name_score, score)

    # 4. Geographic Proximity & Distance Disambiguation
    geo_score = 0.5
    distance_km = haversine_distance(e1.coordinates, e2.coordinates)
    if distance_km is not None:
        if distance_km <= 0.5:
            geo_score = 1.0
        elif distance_km <= 2.0:
            geo_score = 0.8
        elif distance_km <= 10.0:
            geo_score = 0.5
        elif distance_km > 25.0:
            return {
                "score": 0.0,
                "reason": f"Geographic distance conflict ({distance_km:.1f} km apart)",
                "signals": {"distance_km": distance_km},
            }

    # 5. Address Similarity
    addr_score = 0.0
    if e1.address and e2.address:
        addr_score = _jaccard_token_similarity(e1.address, e2.address)

    # Check city/location mismatch in name or address
    cities = ["mumbai", "delhi", "tokyo", "kyoto", "goa", "kerala", "bangalore", "chennai", "london", "paris"]
    e1_full = (f"{e1.canonical_name} {e1.address}").lower()
    e2_full = (f"{e2.canonical_name} {e2.address}").lower()
    e1_cities = {c for c in cities if c in e1_full}
    e2_cities = {c for c in cities if c in e2_full}
    if e1_cities and e2_cities and e1_cities.isdisjoint(e2_cities):
        return {
            "score": 0.0,
            "reason": f"Distinct city mismatch ({e1_cities} vs {e2_cities})",
            "signals": {"city_mismatch": True},
        }

    weights = {"name": 0.50, "url": 0.20, "geo": 0.15, "address": 0.15}
    composite = (
        max_name_score * weights["name"] +
        url_score * weights["url"] +
        geo_score * weights["geo"] +
        addr_score * weights["address"]
    )

    reason = f"Deterministic match score {composite:.2f} (name={max_name_score:.2f}, url={url_score:.1f}, geo={geo_score:.1f}, addr={addr_score:.2f})"
    return {
        "score": round(composite, 2),
        "reason": reason,
        "signals": {
            "name": max_name_score,
            "url": url_score,
            "geo": geo_score,
            "address": addr_score,
            "distance_km": distance_km,
        },
    }


def resolve_entity(
    candidate: Entity | dict[str, Any] | str,
    existing_entities: list[Entity],
    high_threshold: float = 0.80,
    ambiguous_threshold: float = 0.55,
) -> tuple[Entity, bool]:
    """
    Resolves candidate entity against existing_entities list.
    Returns (resolved_entity, is_new_entity).
    """
    if isinstance(candidate, str):
        cand_entity = Entity(name=candidate, canonical_name=candidate)
    elif isinstance(candidate, dict):
        cand_entity = Entity(**candidate)
    else:
        cand_entity = candidate

    if not cand_entity.canonical_name and cand_entity.name:
        cand_entity.canonical_name = cand_entity.name

    best_match: Entity | None = None
    best_score = 0.0
    best_eval: dict[str, Any] = {}

    for existing in existing_entities:
        eval_res = calculate_deterministic_similarity(cand_entity, existing)
        score = eval_res["score"]
        if score > best_score:
            best_score = score
            best_match = existing
            best_eval = eval_res

    # 1. High confidence deterministic match
    if best_score >= high_threshold and best_match is not None:
        _merge_entity_metadata(best_match, cand_entity)
        return best_match, False

    # 2. Ambiguous band: optional targeted LLM match
    if best_score >= ambiguous_threshold and best_match is not None:
        llm_matched = _llm_ambiguous_resolution(cand_entity, best_match)
        if llm_matched:
            _merge_entity_metadata(best_match, cand_entity)
            return best_match, False

    # 3. No match: add candidate as new entity
    return cand_entity, True


def _merge_entity_metadata(target: Entity, source: Entity) -> None:
    """Merges new aliases, external_ids, address, and coordinates into target entity."""
    for name in [source.name, source.canonical_name] + source.aliases:
        if name and name != target.canonical_name and name not in target.aliases:
            target.aliases.append(name)

    for k, v in source.external_ids.items():
        if k not in target.external_ids:
            target.external_ids[k] = v

    if not target.address and source.address:
        target.address = source.address

    if not target.coordinates and source.coordinates:
        target.coordinates = source.coordinates

    if not target.official_url and source.official_url:
        target.official_url = source.official_url


def resolve_and_deduplicate_entities(entities: list[Entity | dict[str, Any]]) -> list[Entity]:
    """Resolves and merges an array of candidate entity dicts or Entity models."""
    resolved_list: list[Entity] = []

    for item in entities:
        if isinstance(item, dict):
            cand = Entity(**item)
        elif isinstance(item, Entity):
            cand = item
        else:
            continue

        resolved, is_new = resolve_entity(cand, resolved_list)
        if is_new:
            resolved_list.append(resolved)

    return resolved_list


def _llm_ambiguous_resolution(e1: Entity, e2: Entity) -> bool:
    """Uses LLM structured output to decide if two ambiguous entities refer to the same real-world place."""
    try:
        from config.model_provider import get_llm
        from langchain_core.prompts import ChatPromptTemplate
        from pydantic import BaseModel, Field

        class AmbiguousMatchDecision(BaseModel):
            is_same_entity: bool = Field(description="True if both descriptions refer to the exact same real-world entity/place")
            reasoning: str = Field(description="Brief explanation of decision")

        llm = get_llm(model_name="llama-3.1-8b-instant", temperature=0)
        prompt = ChatPromptTemplate.from_messages([
            ("system", "You are an expert GIS and travel entity resolution assistant. Determine if Entity A and Entity B refer to the exact same real-world place."),
            ("human", "Entity A:\nName: {name1}\nAddress: {addr1}\nURL: {url1}\n\nEntity B:\nName: {name2}\nAddress: {addr2}\nURL: {url2}"),
        ])
        chain = prompt | llm.with_structured_output(AmbiguousMatchDecision)
        res: AmbiguousMatchDecision = chain.invoke({
            "name1": e1.canonical_name,
            "addr1": e1.address,
            "url1": e1.official_url,
            "name2": e2.canonical_name,
            "addr2": e2.address,
            "url2": e2.official_url,
        })
        return bool(res and res.is_same_entity)
    except Exception as exc:
        logger.warning("[Entity Resolution] LLM resolution failed (%s); defaulting to False.", exc)
        return False
