"""
agents/adaptive_retriever.py
----------------------------
Adaptive Retrieval & Evidence Evaluator Agent for Vazhikaatti_AI.
Evaluates evidence sufficiency and triggers query expansion / adaptive re-retrieval loops.
"""

from __future__ import annotations

import logging
from typing import Any

from schemas.state import EvidenceItem, SourceProvenance
from agents.query_transformer import transform_query
from agents.retrieval_router import route_and_execute_retrieval

logger = logging.getLogger("adaptive_retriever")


def evaluate_evidence_sufficiency(
    query: str,
    evidence_items: list[dict[str, Any]],
    attempt: int = 1,
    max_attempts: int = 2,
) -> tuple[bool, list[dict[str, Any]]]:
    """
    Evaluates whether accumulated evidence is sufficient to satisfy query.
    If evidence is insufficient and attempt < max_attempts, performs query expansion and re-retrieval.

    Returns:
        (is_sufficient: bool, updated_evidence_items: list[dict])
    """
    if not evidence_items and attempt < max_attempts:
        logger.info("[Adaptive Retriever] 0 evidence items found for '%s'. Expanding query (attempt %d/%d)...", query, attempt, max_attempts)
        expansions = transform_query(query)

        # Re-retrieve with web query variant
        re_res = route_and_execute_retrieval(
            task_id=f"adaptive-retry-{attempt}",
            question=expansions.web_query,
            target_sources=["web", "semantic"],
        )
        new_items = re_res.get("results", [])
        return (len(new_items) > 0, evidence_items + new_items)

    # Basic completeness threshold check
    total_len = sum(len(str(item.get("content", ""))) for item in evidence_items)
    is_sufficient = total_len >= 100 or attempt >= max_attempts

    if not is_sufficient and attempt < max_attempts:
        logger.info("[Adaptive Retriever] Evidence length (%d chars) insufficient for '%s'. Re-retrieving...", total_len, query)
        expansions = transform_query(query)
        re_res = route_and_execute_retrieval(
            task_id=f"adaptive-retry-{attempt}",
            question=expansions.semantic_query,
            target_sources=["web"],
        )
        new_items = re_res.get("results", [])
        return (True, evidence_items + new_items)

    return (is_sufficient, evidence_items)
